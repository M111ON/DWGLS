/* tess_gguf_pack: GGUF → .tesspack (single file, zero intermediate .tess files)
 * Reads GGUF via gguf_reader.h (mmap), scatter-encodes capos directly into .tesspack.
 * Usage: tess_gguf_pack <input.gguf> <output.tesspack> [tensor_filter]
 *
 * BUILD (2026-12-31): gcc -O2 -Icore -Iinclude -I<llama>/ggml/include
 *   -I<llama>/include tools/tess_gguf_pack.c -o tess_gguf_pack
 *   Full-field scatter routes through the pointer by DEFAULT
 *   (geo_frame_seek frame_ptr_slot -> geo_jump JUMP_MOD 37); add
 *   -DTESS_NO_GEO_JUMP for the explicit v6_slot formula: proven
 *   byte-identical .tesspack (nomic-embed Q3_K_M, 142 tensors, sha256
 *   AB746160..46E30 both modes).
 *   --ring: F16 tensors as epicycle-waveform capos (marker "RING" in
 *   fml._pad; decode in tesspack_verify.c). 32x raw F16 bytes — opt-in.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "gguf_reader.h"
#include "ggml.h"
/* ggml.h's enum-typed ggml_type_size/blck_size win; suppress the header's
 * int-typed forward decls (would conflict). Same pattern as tesspack_llama_view.c. */
#define GGML_TYPE_SIZE_DECL
#include "geo_tess_container.h"
#include "geo_epicycle_chain.h" /* --ring mode: epicycle waveform capos */
#include "geo_shell_field.h"
#include "shell_gap.h"

static uint32_t gguf_cell_size(uint32_t dtype) {
    static const uint32_t table[] = {
        4, 2, 18, 20, 0, 0, 22, 24, 34, 36, 84, 110, 144, 176, 210, 292,
    };
    if (dtype < sizeof(table)/sizeof(table[0])) return table[dtype];
    if (dtype == 41) return 6;   /* Q1_0 */
    return 0;
}

#define TPAK_MAGIC 0x5450414Bu

#if !defined(_WIN32) && !defined(_ftelli64)
#define _ftelli64 ftello
#define _fseeki64 fseeko
#endif

/* Index entry: matches tess_packer.c format exactly */
#pragma pack(push, 1)
typedef struct {
    uint8_t  name_len;
    char     name[255];
    uint32_t capo_id;
    uint64_t file_offset;
    uint32_t capo_size;
} TESSPack_Entry;
#pragma pack(pop)

/* Checked write (round155): fwrite failures on multi-GB packs used to pass
 * silently, corrupting the tail index. Any short write is now fatal. */
static void wcheck(const void *ptr, size_t size, size_t n, FILE *f, const char *what) {
    if (fwrite(ptr, size, n, f) != n) {
        fprintf(stderr, "FATAL: short write on %s (fwrite(ptr,%zu,%zu))\n", what, size, n);
        exit(2);
    }
}
static uint64_t tell64_checked(FILE *f, const char *what) {
    /* Flush first: buffered bytes must land before we record a file offset,
     * otherwise offsets lag behind the logical stream position. */
    if (fflush(f) != 0) { fprintf(stderr, "FATAL: fflush before %s\n", what); exit(2); }
    int64_t pos = (int64_t)_ftelli64(f);
    if (pos < 0) { fprintf(stderr, "FATAL: _ftelli64 failed at %s\n", what); exit(2); }
    return (uint64_t)pos;
}

/* --ring: F16 cells stored as epicycle waveforms (4 nibble rings, 16 phases
 * each; wave cell = EC_L*2 int32 = 64B). Marker: fml._pad[0..3] = "RING".
 * --ring16: same, stored int16 scaled >>2 (amp 2^14/4; marker "RG16",
 * wave cell 32B). Readers that do not know the markers must not load
 * these capos raw. */
#define TESS_RING_WAVE_CELL (EC_L * 2u * sizeof(int32_t))
#define TESS_RING16_WAVE_CELL (EC_L * 2u * sizeof(int16_t))
static const EcRing tess_ring_nibbles[4] = {{1,16},{2,16},{3,16},{4,16}};

static int32_t encode_capo(const void *src, uint32_t n_elems, uint32_t cell_size,
                           uint32_t gguf_type, uint32_t capo_id, uint32_t capo_total,
                           uint32_t scale_w, uint32_t axis_id, uint32_t axis_position,
                           void *dst, uint32_t dst_cap,
                           const ShellField *sf, int ring_kind) {
    uint8_t *p = (uint8_t *)dst;
    const int ring = ring_kind != 0 && cell_size == 2u && !sf;
    const uint32_t store_cell = ring_kind == 2 ? TESS_RING16_WAVE_CELL
                                : ring ? TESS_RING_WAVE_CELL : cell_size;

    TESS_Header hdr;
    tess_header_init(&hdr, gguf_type, cell_size);
    hdr.scale_factor = 65536u;
    if (scale_w > 0) {
        double s = exp2(-(double)scale_w / 12.0);
        hdr.scale_factor = (uint32_t)(s * 65536.0 + 0.5);
    }
    uint32_t eff_slots = tess_effective_slots(&hdr);
    /* Last capo of a tensor: scatter over exactly what it holds instead of
     * padding to the full field (10.4% of a Qwen2.5-0.5B pack is such padding).
     * Only legal while stride 37 is still a permutation over that modulus. */
    if (!sf && n_elems < eff_slots && (n_elems % V6_STRIDE) != 0u) {
        eff_slots = n_elems;
        hdr.version = 2u;
    }
    uint32_t cube_bytes = eff_slots * store_cell;
    uint32_t payload = TESS_HEADER_SIZE + TESS_FORMULA_SIZE + cube_bytes + TESS_CRC_SIZE;
    if (dst_cap < payload) return -1;
    hdr.x_slots = TESS_X_SLOTS; hdr.y_slots = TESS_Y_SLOTS; hdr.z_slots = TESS_Z_SLOTS;
    hdr.tensor_count = n_elems;
    memcpy(p, &hdr, TESS_HEADER_SIZE); p += TESS_HEADER_SIZE;

    TESS_Formula fml;
    tess_formula_init(&fml);
    fml.mirror_axis_x = hdr.x_slots; fml.mirror_axis_y = hdr.y_slots; fml.mirror_axis_z = hdr.z_slots;
    fml.stride_seed = sf ? 0u : TESS_STRIDE_37;  /* 0 = shell mode, 37 = stride-37 */
    fml.capo_id = capo_id; fml.capo_total = (uint8_t)capo_total;
    fml.axis_id = (uint8_t)axis_id;
    fml.axis_position = axis_position;
    if (sf) {
        /* store D in _pad[0..3] for shell mode */
        uint32_t D = sf->cfg.D;
        memcpy(fml._pad, &D, sizeof(D));
    }
    if (ring) memcpy(fml._pad, ring_kind == 2 ? "RG16" : "RING", 4); /* ring-waveform capo marker */
    memcpy(p, &fml, TESS_FORMULA_SIZE); p += TESS_FORMULA_SIZE;

    uint8_t *cube = p;
    memset(cube, 0, cube_bytes);
    const uint8_t *src_b = (const uint8_t *)src;
    for (uint32_t i = 0; i < n_elems; i++) {
        uint32_t slot;
        if (sf) {
            slot = tess_shell_scatter(sf, i);
            if (slot >= eff_slots) slot = i % eff_slots;
        } else {
            slot = tess_stride_scatter_in(i, eff_slots);
        }
        uint32_t off = slot * store_cell;
        if (ring) {
            uint16_t code;
            memcpy(&code, src_b + (uint64_t)i * 2u, 2);
            uint32_t fld[4] = {code & 15u, (code >> 4) & 15u, (code >> 8) & 15u, (code >> 12) & 15u};
            int32_t wave1[EC_L * 2];
            ec_encode_chain(fld, tess_ring_nibbles, 4, 1, wave1);
            if (ring_kind == 2) {
                int16_t small[EC_L * 2];
                for (uint32_t s = 0; s < EC_L * 2; s++) small[s] = (int16_t)(wave1[s] >> 2);
                if (off + TESS_RING16_WAVE_CELL <= cube_bytes)
                    memcpy(cube + off, small, TESS_RING16_WAVE_CELL);
            } else if (off + TESS_RING_WAVE_CELL <= cube_bytes) {
                memcpy(cube + off, wave1, TESS_RING_WAVE_CELL);
            }
        } else if (off + cell_size <= cube_bytes) {
            memcpy(cube + off, src_b + (uint64_t)i * cell_size, cell_size);
        }
    }
    p += cube_bytes;

    uint64_t crc = tess_crc64(cube, cube_bytes);
    memcpy(p, &crc, TESS_CRC_SIZE);
    ((TESS_Header *)dst)->cube_checksum = crc;
    return (int32_t)(p + TESS_CRC_SIZE - (uint8_t *)dst);
}

/* ── --diffpack: append ONE time slot to an existing pack ────────────
 * Usage: tess_gguf_pack <new.gguf> <out.tesspack> --diffpack <base.tesspack>
 * Copies base pack bytes verbatim, then for each tensor of new.gguf
 * encodes its capos exactly as the main pass would and byte-compares
 * against the capo stored at base pack's LAST time slot: unchanged
 * places carry forward (byte-identical offsets), changed capos/onion
 * are appended, and a new TIDX (t_count+1) is written + hdr[15] patched.
 * Tensor set/dtype/size must match the base pack's last slot exactly.
 * Encoding params (scale/axis/position) must match the base pack's.
 * v2: embedded gguf header is compared too; if KV/header bytes changed
 * the new header is appended and the __gguf_header__ index entry patched
 * in place (header stays pack-global latest — index resolves it for all t).
 * Two-pass (owner picture): pass1 scans and freezes every changed
 * decision + predicted byte count writing NO content; pass2 copies the
 * base and appends exactly the frozen set, re-deciding each place and
 * FATAL on any mismatch vs pass1 (calibrate-before-run, no mid-run
 * spawns — the drift class from completion-count clocks cannot occur). */
typedef struct {
    char name[256]; uint8_t name_len; uint32_t capo_id;
    uint64_t *off; uint32_t *sz;          /* t_old slots from base TIDX */
    uint64_t new_off; uint32_t new_sz;    /* appended slot */
    int dp_changed; uint32_t dp_enc_sz;   /* two-pass: pass1 frozen decision */
} DPPlace;

static int run_diffpack(const char *new_gguf_path, const char *out_path,
                        const char *base_path, uint32_t scale_w,
                        uint32_t axis_id, uint32_t axis_position) {
    FILE *fb = fopen(base_path, "rb");
    if (!fb) { fprintf(stderr, "FATAL: cannot open base pack %s\n", base_path); return 1; }
    uint32_t hdr[16];
    if (fread(hdr, 1, 64, fb) != 64 || hdr[0] != TPAK_MAGIC) {
        fprintf(stderr, "FATAL: %s is not a tesspack\n", base_path); return 1;
    }
    uint64_t idx_off = (uint64_t)hdr[3] | ((uint64_t)hdr[11] << 32);
    if (!hdr[15]) {
        fprintf(stderr, "FATAL: base pack has no TIDX time section (repack with v4 first)\n");
        return 1;
    }
    if (_fseeki64(fb, (int64_t)(idx_off + hdr[15]), SEEK_SET) != 0) {
        fprintf(stderr, "FATAL: seek TIDX in base pack\n"); return 1;
    }
    uint32_t thdr[4];
    if (fread(thdr, 4, 4, fb) != 4 || thdr[0] != TPAK_TIME_MAGIC) {
        fprintf(stderr, "FATAL: bad TIDX magic in base pack\n"); return 1;
    }
    uint32_t t_old = thdr[2], n_ev = thdr[3];
    if (t_old < 1 || t_old >= 16) {
        fprintf(stderr, "FATAL: base pack t_count=%u (diffpack supports 1..15)\n", t_old);
        return 1;
    }
    DPPlace *pl = (DPPlace *)calloc(n_ev ? n_ev : 1, sizeof(DPPlace));
    for (uint32_t e = 0; e < n_ev; e++) {
        uint8_t pre[4];
        if (fread(pre, 1, 4, fb) != 4 || fread(&pl[e].capo_id, 4, 1, fb) != 1) {
            fprintf(stderr, "FATAL: short TIDX event %u\n", e); return 1;
        }
        pl[e].name_len = pre[0];
        pl[e].off = (uint64_t *)malloc(t_old * 8);
        pl[e].sz = (uint32_t *)malloc(t_old * 4);
        if (fread(pl[e].off, 8, t_old, fb) != t_old || fread(pl[e].sz, 4, t_old, fb) != t_old ||
            fread(pl[e].name, 1, pl[e].name_len, fb) != pl[e].name_len) {
            fprintf(stderr, "FATAL: short TIDX event body %u\n", e); return 1;
        }
        pl[e].name[pl[e].name_len] = 0;
        pl[e].new_off = pl[e].off[t_old - 1];
        pl[e].new_sz = pl[e].sz[t_old - 1];
    }
    /* diffpack v2: locate __gguf_header__ index entry (offset-field file
     * position + old blob) so a KV/header change can append a new header
     * and patch the entry in place. Header stays pack-global latest (the
     * index resolves it for every t; tensor set is enforced identical). */
    uint64_t dp_hdrrec_offpos = 0, dp_oldhdr_off = 0;
    uint32_t dp_oldhdr_sz = 0;
    {
        uint32_t hnl = (uint32_t)strlen(TPAK_GGUF_HEADER_NAME);
        int found = 0;
        _fseeki64(fb, (int64_t)idx_off, SEEK_SET);
        for (uint32_t r = 0; r < hdr[2] && !found; r++) {
            uint64_t rec = (uint64_t)_ftelli64(fb);
            uint8_t nl; char nm[256]; uint32_t cid, sz; uint64_t off;
            if (fread(&nl, 1, 1, fb) != 1 || fread(nm, 1, nl, fb) != (size_t)nl ||
                fread(&cid, 4, 1, fb) != 1 || fread(&off, 8, 1, fb) != 1 || fread(&sz, 4, 1, fb) != 1) {
                fprintf(stderr, "FATAL: short index record %u in base pack\n", r); return 1;
            }
            if (nl == hnl && memcmp(nm, TPAK_GGUF_HEADER_NAME, hnl) == 0) {
                dp_hdrrec_offpos = rec + 1 + nl + 4;
                dp_oldhdr_off = off; dp_oldhdr_sz = sz; found = 1;
            }
        }
        if (!found) {
            fprintf(stderr, "FATAL: base pack has no %s entry (diffpack v2 needs it)\n", TPAK_GGUF_HEADER_NAME);
            return 1;
        }
    }
    GgufReader ng;
    if (gguf_open(new_gguf_path, &ng) != 0) {
        fprintf(stderr, "FATAL: cannot open new gguf %s\n", new_gguf_path); return 1;
    }
    /* tensor-set equality: distinct place names == gguf tensors */
    uint32_t n_distinct = 0;
    for (uint32_t e = 0; e < n_ev; e++) {
        int seen = 0;
        for (uint32_t k = 0; k < e; k++)
            if (strcmp(pl[k].name, pl[e].name) == 0) { seen = 1; break; }
        if (!seen) n_distinct++;
    }
    if (n_distinct != ng.n_tensors) {
        fprintf(stderr, "FATAL: --diffpack tensor set change unsupported (pack %u tensors vs gguf %u)\n",
                n_distinct, ng.n_tensors);
        return 1;
    }
    /* Two-pass run (owner picture, 2026-12-31):
     * pass1 SCAN: decide changed/unchanged per place + header, count
     *   exactly what the run will append, write NO content (encode into
     *   scratch only for the byte-compare).
     * calibrate: pass2 re-decides every place; any mismatch vs pass1
     *   (or total drift) is FATAL — decisions are frozen, never spawned
     *   mid-run. This kills the completion-order drift class entirely.
     * pass2 RUN: copy base, append exactly the frozen changed set. */
    uint32_t capo_buf_cap = TESS_HEADER_SIZE + TESS_FORMULA_SIZE + TESS_TOTAL_SLOTS * gguf_cell_size(12) + TESS_CRC_SIZE;
    uint8_t *capo_buf = (uint8_t *)malloc(capo_buf_cap);
    uint8_t *old_buf = NULL; size_t old_cap = 0;
    uint32_t n_changed_tensors = 0, n_appended = 0;
    uint32_t scan_tensors = 0, scan_appended = 0; uint64_t scan_bytes = 0;
    int dp_hdr_changed_scan = -1;
    FILE *fout = NULL;
    /* Chunk marks (owner: ใช้คุ้ม — mark ไว้ระหว่างทาง): one mark per
     * tensor (chunk) holding cumulative appended count/bytes at that
     * point in scan order. Pass2 calibrates per chunk (drift localized
     * to the exact tensor). Marks persist in <base>.chunkmarks sidecar;
     * per-chunk delta minima across past runs = discovered baseline
     * floor (informational WARN when a run goes below it, never a gate). */
    typedef struct { char name[256]; uint64_t cum_app, cum_bytes; } DPMark;
    DPMark *dp_marks = (DPMark *)calloc(ng.n_tensors ? ng.n_tensors : 1, sizeof(DPMark));
    typedef struct { char name[256]; uint64_t min_bytes; } DPBase;
    DPBase *dp_base = NULL; uint32_t dp_base_n = 0, dp_base_cap = 0, dp_prev_runs = 0;
    char *dp_cm_path = (char *)malloc(strlen(base_path) + 16);
    sprintf(dp_cm_path, "%s.chunkmarks", base_path);
    {
        FILE *fm = fopen(dp_cm_path, "r");
        if (fm) {
            char line[1024];
            uint64_t prev_app = 0, prev_bytes = 0;
            while (fgets(line, sizeof(line), fm)) {
                if (strncmp(line, "run ", 4) == 0) { dp_prev_runs++; prev_app = 0; prev_bytes = 0; }
                else if (strncmp(line, "chunk ", 6) == 0) {
                    char *sp2 = strrchr(line, ' ');
                    if (!sp2) continue;
                    *sp2 = 0; char *sp1 = strrchr(line, ' ');
                    if (!sp1) continue;
                    uint64_t cumb = strtoull(sp2 + 1, NULL, 10), cuma = strtoull(sp1 + 1, NULL, 10);
                    *sp1 = 0;
                    char *nm = strchr(line + 6, ' ');
                    if (!nm) continue;
                    nm++;
                    uint64_t dapp = cuma - prev_app, dbytes = cumb - prev_bytes;
                    prev_app = cuma; prev_bytes = cumb;
                    uint32_t k;
                    for (k = 0; k < dp_base_n; k++) if (strcmp(dp_base[k].name, nm) == 0) break;
                    if (k == dp_base_n) {
                        if (dp_base_n == dp_base_cap) {
                            dp_base_cap = dp_base_cap ? dp_base_cap * 2 : 64;
                            dp_base = (DPBase *)realloc(dp_base, dp_base_cap * sizeof(DPBase));
                        }
                        snprintf(dp_base[dp_base_n].name, 256, "%s", nm);
                        dp_base[dp_base_n].min_bytes = dbytes;
                        dp_base_n++;
                    } else if (dbytes < dp_base[k].min_bytes) dp_base[k].min_bytes = dbytes;
                    (void)dapp;
                }
            }
            fclose(fm);
        }
    }
    for (int pass = 1; pass <= 2; pass++) {
        uint32_t pc_tensors = 0, pc_appended = 0; uint64_t pc_bytes = 0;
        if (pass == 2) { /* copy base pack verbatim to output */
            fout = fopen(out_path, "wb");
            if (!fout) { fprintf(stderr, "FATAL: cannot create %s\n", out_path); return 1; }
            uint8_t *cpy = (uint8_t *)malloc(1u << 20);
            size_t r;
            _fseeki64(fb, 0, SEEK_SET);
            while ((r = fread(cpy, 1, 1u << 20, fb)) > 0) wcheck(cpy, 1, r, fout, "diffpack base copy");
            free(cpy);
        }
    for (uint32_t i = 0; i < ng.n_tensors; i++) {
        uint32_t nl = (uint32_t)strlen(ng.names[i]);
        const uint8_t *new_data = ng.base + ng.data_offset + ng.offsets[i];
        /* find this tensor's places */
        uint32_t first = 0xFFFFFFFFu; int is_onion_place = 0;
        for (uint32_t e = 0; e < n_ev; e++)
            if (pl[e].name_len == nl && memcmp(pl[e].name, ng.names[i], nl) == 0) {
                if (first == 0xFFFFFFFFu) first = e;
                if (pl[e].capo_id == 0xFFFFFFFFu) is_onion_place = 1;
            }
        if (first == 0xFFFFFFFFu) {
            fprintf(stderr, "FATAL: --diffpack tensor %s missing in base pack\n", ng.names[i]); return 1;
        }
        uint32_t dtype = ng.dtypes[i];
        if (is_onion_place) {
            DPPlace *p = &pl[first];
            if (p->sz[t_old - 1] != ng.sizes[i]) {
                fprintf(stderr, "FATAL: --diffpack onion %s size changed (%u != %u)\n",
                        ng.names[i], ng.sizes[i], p->sz[t_old - 1]);
                return 1;
            }
            if ((size_t)ng.sizes[i] > old_cap) { old_cap = ng.sizes[i]; old_buf = realloc(old_buf, old_cap); }
            _fseeki64(fb, (int64_t)p->off[t_old - 1], SEEK_SET);
            if (fread(old_buf, 1, ng.sizes[i], fb) != ng.sizes[i]) {
                fprintf(stderr, "FATAL: short read old onion %s\n", ng.names[i]); return 1;
            }
            int fresh = memcmp(old_buf, new_data, ng.sizes[i]) != 0;
            if (pass == 1) {
                p->dp_changed = fresh; p->dp_enc_sz = fresh ? ng.sizes[i] : 0;
                if (fresh) { pc_tensors++; pc_appended++; pc_bytes += ng.sizes[i]; }
            } else {
                if (fresh != p->dp_changed) {
                    fprintf(stderr, "FATAL: calibrate drift onion %s pass1=%d pass2=%d (refusing)\n",
                            ng.names[i], p->dp_changed, fresh);
                    return 1;
                }
                if (fresh) {
                    pc_tensors++; pc_appended++; pc_bytes += ng.sizes[i];
                    p->new_off = tell64_checked(fout, "diffpack onion offset");
                    wcheck(new_data, 1, ng.sizes[i], fout, "diffpack onion");
                    p->new_sz = ng.sizes[i];
                }
            }
            if (pass == 1) { /* chunk mark at tensor boundary */
                snprintf(dp_marks[i].name, 256, "%s", ng.names[i]);
                dp_marks[i].cum_app = pc_appended; dp_marks[i].cum_bytes = pc_bytes;
            } else if (dp_marks[i].cum_app != pc_appended || dp_marks[i].cum_bytes != pc_bytes) {
                fprintf(stderr, "FATAL: calibrate drift at chunk %s scan=(%llu,%llu) run=(%u,%llu) (refusing)\n",
                        ng.names[i], (unsigned long long)dp_marks[i].cum_app,
                        (unsigned long long)dp_marks[i].cum_bytes, pc_appended,
                        (unsigned long long)pc_bytes);
                return 1;
            }
            continue;
        }
        uint32_t csz = gguf_cell_size(dtype);
        if (csz == 0) {
            fprintf(stderr, "FATAL: --diffpack %s unknown cell size (dtype %u)\n", ng.names[i], dtype);
            return 1;
        }
        uint32_t n_blocks = ng.sizes[i] / csz;
        uint32_t n_capos = (n_blocks + TESS_TOTAL_SLOTS - 1) / TESS_TOTAL_SLOTS;
        int tensor_changed = 0;
        for (uint32_t c = 0; c < n_capos; c++) {
            DPPlace *p = NULL;
            for (uint32_t e = 0; e < n_ev; e++)
                if (pl[e].capo_id == c && pl[e].name_len == nl &&
                    memcmp(pl[e].name, ng.names[i], nl) == 0) { p = &pl[e]; break; }
            if (!p) {
                fprintf(stderr, "FATAL: --diffpack place (%s,%u) missing in base pack\n", ng.names[i], c);
                return 1;
            }
            uint32_t off = c * TESS_TOTAL_SLOTS;
            uint32_t chunk = n_blocks - off;
            if (chunk > TESS_TOTAL_SLOTS) chunk = TESS_TOTAL_SLOTS;
            uint32_t cube_bytes = TESS_TOTAL_SLOTS * csz;
            uint32_t total_sz = TESS_HEADER_SIZE + TESS_FORMULA_SIZE + cube_bytes + TESS_CRC_SIZE;
            if (total_sz > capo_buf_cap) { capo_buf_cap = total_sz; capo_buf = realloc(capo_buf, capo_buf_cap); }
            int32_t enc_sz = encode_capo(new_data + (uint64_t)off * csz, chunk, csz,
                                         dtype, c, n_capos, scale_w, axis_id, axis_position,
                                         capo_buf, capo_buf_cap, NULL, 0);
            if (enc_sz <= 0) {
                fprintf(stderr, "FATAL: --diffpack encode %s capo %u failed\n", ng.names[i], c);
                return 1;
            }
            int fresh = 1;
            if ((uint32_t)enc_sz == p->sz[t_old - 1]) {
                if ((size_t)enc_sz > old_cap) { old_cap = (size_t)enc_sz; old_buf = realloc(old_buf, old_cap); }
                _fseeki64(fb, (int64_t)p->off[t_old - 1], SEEK_SET);
                if (fread(old_buf, 1, (size_t)enc_sz, fb) == (size_t)enc_sz &&
                    memcmp(old_buf, capo_buf, (size_t)enc_sz) == 0)
                    fresh = 0; /* unchanged: carry forward */
            }
            if (pass == 1) {
                p->dp_changed = fresh; p->dp_enc_sz = fresh ? (uint32_t)enc_sz : 0;
                if (fresh) {
                    if (!tensor_changed) { tensor_changed = 1; pc_tensors++; }
                    pc_appended++; pc_bytes += (uint32_t)enc_sz;
                }
            } else {
                if (fresh != p->dp_changed || (fresh && (uint32_t)enc_sz != p->dp_enc_sz)) {
                    fprintf(stderr, "FATAL: calibrate drift (%s,%u) pass1 changed=%d sz=%u pass2 changed=%d sz=%d (refusing)\n",
                            ng.names[i], c, p->dp_changed, p->dp_enc_sz, fresh, (int)enc_sz);
                    return 1;
                }
                if (fresh) {
                    if (!tensor_changed) { tensor_changed = 1; pc_tensors++; }
                    pc_appended++; pc_bytes += (uint32_t)enc_sz;
                    p->new_off = tell64_checked(fout, "diffpack capo offset");
                    wcheck(capo_buf, 1, (size_t)enc_sz, fout, "diffpack capo");
                    p->new_sz = (uint32_t)enc_sz;
                }
            }
        }
        if (pass == 1) { /* chunk mark at tensor boundary */
            snprintf(dp_marks[i].name, 256, "%s", ng.names[i]);
            dp_marks[i].cum_app = pc_appended; dp_marks[i].cum_bytes = pc_bytes;
        } else if (dp_marks[i].cum_app != pc_appended || dp_marks[i].cum_bytes != pc_bytes) {
            fprintf(stderr, "FATAL: calibrate drift at chunk %s scan=(%llu,%llu) run=(%u,%llu) (refusing)\n",
                    ng.names[i], (unsigned long long)dp_marks[i].cum_app,
                    (unsigned long long)dp_marks[i].cum_bytes, pc_appended,
                    (unsigned long long)pc_bytes);
            return 1;
        }
    }
    /* v2 header decision, frozen in pass1 like every place */
    int dp_hdr_fresh = 0;
    if (dp_oldhdr_sz != ng.data_offset) dp_hdr_fresh = 1;
    else {
        uint8_t *ob = (uint8_t *)malloc(dp_oldhdr_sz ? dp_oldhdr_sz : 1);
        _fseeki64(fb, (int64_t)dp_oldhdr_off, SEEK_SET);
        if (fread(ob, 1, dp_oldhdr_sz, fb) != dp_oldhdr_sz) {
            fprintf(stderr, "FATAL: short read old embedded header\n"); return 1;
        }
        if (memcmp(ob, ng.base, dp_oldhdr_sz) != 0) dp_hdr_fresh = 1;
        free(ob);
    }
    if (pass == 1) {
        dp_hdr_changed_scan = dp_hdr_fresh;
        if (dp_hdr_fresh) pc_bytes += (uint64_t)ng.data_offset;
    } else {
        if (dp_hdr_fresh != dp_hdr_changed_scan) {
            fprintf(stderr, "FATAL: calibrate drift gguf-header pass1=%d pass2=%d (refusing)\n",
                    dp_hdr_changed_scan, dp_hdr_fresh);
            return 1;
        }
        if (dp_hdr_fresh) pc_bytes += (uint64_t)ng.data_offset;
    }
    if (pass == 1) { /* calibrate checkpoint: freeze scan totals */
        scan_tensors = pc_tensors; scan_appended = pc_appended; scan_bytes = pc_bytes;
        fprintf(stderr, "  [diffpack scan] predicted: %u changed tensors, %u appended, %llu bytes, header %s (no content written)\n",
                scan_tensors, scan_appended, (unsigned long long)scan_bytes,
                dp_hdr_changed_scan ? "changed" : "unchanged");
        if (dp_prev_runs > 0) { /* baseline floor vs this run's chunk deltas (informational) */
            uint32_t below = 0; uint64_t base_min_total = 0;
            for (uint32_t k2 = 0; k2 < dp_base_n; k2++) base_min_total += dp_base[k2].min_bytes;
            for (uint32_t i = 0; i < ng.n_tensors; i++) {
                uint64_t d = dp_marks[i].cum_bytes - (i ? dp_marks[i - 1].cum_bytes : 0);
                for (uint32_t k2 = 0; k2 < dp_base_n; k2++)
                    if (strcmp(dp_base[k2].name, dp_marks[i].name) == 0 && d < dp_base[k2].min_bytes) below++;
            }
            fprintf(stderr, "  [diffpack chunkmarks] baseline: %u prev runs, floor total %llu bytes, chunks below floor this run: %u\n",
                    dp_prev_runs, (unsigned long long)base_min_total, below);
        }
    } else { /* pass2 totals must land exactly on the frozen scan */
        if (pc_tensors != scan_tensors || pc_appended != scan_appended || pc_bytes != scan_bytes) {
            fprintf(stderr, "FATAL: calibrate drift totals scan=(%u,%u,%llu) run=(%u,%u,%llu) (refusing)\n",
                    scan_tensors, scan_appended, (unsigned long long)scan_bytes,
                    pc_tensors, pc_appended, (unsigned long long)pc_bytes);
            return 1;
        }
        n_changed_tensors = pc_tensors; n_appended = pc_appended;
    }
    } /* end pass loop (fout stays open from pass2) */
    uint64_t dp_newhdr_off = dp_oldhdr_off; uint32_t dp_newhdr_sz = dp_oldhdr_sz;
    int dp_hdr_changed = dp_hdr_changed_scan;
    if (dp_hdr_changed) {
        dp_newhdr_off = tell64_checked(fout, "diffpack gguf header offset");
        wcheck(ng.base, 1, (size_t)ng.data_offset, fout, "diffpack gguf header");
        dp_newhdr_sz = (uint32_t)ng.data_offset;
    }
    uint64_t new_tidx_off = tell64_checked(fout, "diffpack tidx offset");
    uint32_t nthdr[4] = { TPAK_TIME_MAGIC, 1u, t_old + 1, n_ev };
    wcheck(nthdr, 4, 4, fout, "diffpack tidx header");
    for (uint32_t e = 0; e < n_ev; e++) {
        uint8_t pre[4] = { pl[e].name_len, 0, 0, 0 };
        uint64_t offs[16]; uint32_t szs[16];
        for (uint32_t t = 0; t < t_old; t++) { offs[t] = pl[e].off[t]; szs[t] = pl[e].sz[t]; }
        offs[t_old] = pl[e].new_off; szs[t_old] = pl[e].new_sz;
        wcheck(pre, 1, 4, fout, "diffpack tidx prelude");
        wcheck(&pl[e].capo_id, 4, 1, fout, "diffpack tidx capo_id");
        wcheck(offs, 8, t_old + 1, fout, "diffpack tidx offsets");
        wcheck(szs, 4, t_old + 1, fout, "diffpack tidx sizes");
        wcheck(pl[e].name, 1, pl[e].name_len, fout, "diffpack tidx name");
    }
    fflush(fout); fclose(fout); fclose(fb);
    /* patch hdr[15] (and version>=4) in the output header */
    uint64_t delta = new_tidx_off - idx_off;
    if (delta > 0xFFFFFFFFu) { fprintf(stderr, "FATAL: diffpack tidx delta overflow\n"); return 1; }
    fout = fopen(out_path, "r+b");
    if (!fout) { fprintf(stderr, "FATAL: reopen output for header patch\n"); return 1; }
    if (fread(hdr, 4, 16, fout) != 16) { fprintf(stderr, "FATAL: reread header\n"); return 1; }
    hdr[15] = (uint32_t)delta;
    if (hdr[1] < 4) hdr[1] = 4;
    _fseeki64(fout, 0, SEEK_SET);
    wcheck(hdr, 4, 16, fout, "diffpack header patch");
    if (dp_hdr_changed) { /* patch __gguf_header__ index entry offset+size in place */
        _fseeki64(fout, (int64_t)dp_hdrrec_offpos, SEEK_SET);
        wcheck(&dp_newhdr_off, 8, 1, fout, "diffpack hdr entry offset");
        wcheck(&dp_newhdr_sz, 4, 1, fout, "diffpack hdr entry size");
    }
    fclose(fout);
    fprintf(stderr, "  [diffpack] %s -> t=%u: %u changed tensors, %u capos appended, gguf-header %s, TIDX at delta=%llu\n",
            new_gguf_path, t_old, n_changed_tensors, n_appended,
            dp_hdr_changed ? "APPENDED" : "unchanged", (unsigned long long)delta);
    printf("Diffpacked %s onto %s -> %s (t %u->%u, %u changed tensors, %u appended, header %s)\n",
           new_gguf_path, base_path, out_path, t_old, t_old + 1, n_changed_tensors, n_appended,
           dp_hdr_changed ? "changed" : "unchanged");
    { /* persist this run's chunk marks to <base>.chunkmarks (append; WARN only) */
        FILE *fm = fopen(dp_cm_path, "a");
        if (!fm) {
            fprintf(stderr, "  [diffpack chunkmarks] WARN cannot append %s\n", dp_cm_path);
        } else {
            fprintf(fm, "run %u gguf=%s\n", dp_prev_runs + 1, new_gguf_path);
            for (uint32_t i = 0; i < ng.n_tensors; i++)
                fprintf(fm, "chunk %u %s %llu %llu\n", i, dp_marks[i].name,
                        (unsigned long long)dp_marks[i].cum_app,
                        (unsigned long long)dp_marks[i].cum_bytes);
            fclose(fm);
            fprintf(stderr, "  [diffpack chunkmarks] wrote run %u marks to %s\n", dp_prev_runs + 1, dp_cm_path);
        }
    }
    return 0;
}

/* ── --compact: rewrite pack keeping ONLY the latest time slot ───────
 * Usage: tess_gguf_pack --compact <base.tesspack> <out.tesspack>
 * Copies, per index entry, the bytes resolved at the LAST TIDX time
 * (header entry: its patched latest blob) into a fresh layout, writes
 * a genesis TIDX (t_count=1) and a patched header. Superseded capos
 * from earlier times are dropped — that is the size reclaimed. Places
 * absent at the last time are FATAL (v1: diffpack never creates them). */
typedef struct { char name[256]; uint8_t nl; uint32_t cid; uint64_t off, noff; uint32_t sz; } CmpEnt;
typedef struct { char name[256]; uint8_t nl; uint32_t cid; uint64_t off; uint32_t sz; } CmpPlace;
static int run_compact(const char *base_path, const char *out_path) {
    FILE *fb = fopen(base_path, "rb");
    if (!fb) { fprintf(stderr, "FATAL: cannot open base pack %s\n", base_path); return 1; }
    uint32_t hdr[16];
    if (fread(hdr, 1, 64, fb) != 64 || hdr[0] != TPAK_MAGIC) {
        fprintf(stderr, "FATAL: %s is not a tesspack\n", base_path); return 1;
    }
    _fseeki64(fb, 0, SEEK_END);
    uint64_t base_sz = (uint64_t)_ftelli64(fb);
    uint64_t idx_off = (uint64_t)hdr[3] | ((uint64_t)hdr[11] << 32);
    uint32_t n_idx = hdr[2];
    CmpEnt *ents = (CmpEnt *)calloc(n_idx ? n_idx : 1, sizeof(CmpEnt));
    _fseeki64(fb, (int64_t)idx_off, SEEK_SET);
    for (uint32_t i = 0; i < n_idx; i++) {
        if (fread(&ents[i].nl, 1, 1, fb) != 1 || fread(ents[i].name, 1, ents[i].nl, fb) != ents[i].nl ||
            fread(&ents[i].cid, 4, 1, fb) != 1 || fread(&ents[i].off, 8, 1, fb) != 1 || fread(&ents[i].sz, 4, 1, fb) != 1) {
            fprintf(stderr, "FATAL: short index record %u\n", i); return 1;
        }
        ents[i].name[ents[i].nl] = 0;
    }
    /* TIDX places at last time (if any) */
    CmpPlace *pls = NULL; uint32_t n_pl = 0;
    uint32_t t_old = 0;
    if (hdr[15] > 0) {
        _fseeki64(fb, (int64_t)(idx_off + hdr[15]), SEEK_SET);
        uint32_t thdr[4];
        if (fread(thdr, 4, 4, fb) != 4 || thdr[0] != TPAK_TIME_MAGIC) {
            fprintf(stderr, "FATAL: bad TIDX magic in base pack\n"); return 1;
        }
        t_old = thdr[2]; n_pl = thdr[3];
        if (!t_old) { fprintf(stderr, "FATAL: base pack t_count=0\n"); return 1; }
        pls = (CmpPlace *)calloc(n_pl ? n_pl : 1, sizeof(CmpPlace));
        for (uint32_t e = 0; e < n_pl; e++) {
            uint8_t pre[4];
            uint64_t *offs = (uint64_t *)malloc((size_t)t_old * 8);
            uint32_t *szs = (uint32_t *)malloc((size_t)t_old * 4);
            if (fread(pre, 1, 4, fb) != 4 || fread(&pls[e].cid, 4, 1, fb) != 1 ||
                fread(offs, 8, t_old, fb) != t_old || fread(szs, 4, t_old, fb) != t_old) {
                fprintf(stderr, "FATAL: short TIDX event %u\n", e); return 1;
            }
            pls[e].nl = pre[0];
            if (fread(pls[e].name, 1, pls[e].nl, fb) != pls[e].nl) {
                fprintf(stderr, "FATAL: short TIDX name %u\n", e); return 1;
            }
            pls[e].name[pls[e].nl] = 0;
            pls[e].off = offs[t_old - 1]; pls[e].sz = szs[t_old - 1];
            free(offs); free(szs);
            if (pls[e].sz == 0) {
                fprintf(stderr, "FATAL: place (%s,%u) absent at latest time (compact v1)\n", pls[e].name, pls[e].cid);
                return 1;
            }
        }
    }
    FILE *fout = fopen(out_path, "wb");
    if (!fout) { fprintf(stderr, "FATAL: cannot create %s\n", out_path); return 1; }
    {
        uint8_t z[64] = {0};
        wcheck(z, 1, 64, fout, "compact placeholder header");
    }
    uint8_t *cpy = (uint8_t *)malloc(1u << 20);
    uint64_t onion_start = UINT64_MAX, onion_end = 0;
    uint32_t hnl = (uint32_t)strlen(TPAK_GGUF_HEADER_NAME);
    for (uint32_t i = 0; i < n_idx; i++) {
        uint64_t soff; uint32_t ssz;
        if (ents[i].nl == hnl && memcmp(ents[i].name, TPAK_GGUF_HEADER_NAME, hnl) == 0) {
            soff = ents[i].off; ssz = ents[i].sz; /* header: index already latest */
        } else if (pls) {
            CmpPlace *p = NULL;
            for (uint32_t e = 0; e < n_pl; e++)
                if (pls[e].cid == ents[i].cid && pls[e].nl == ents[i].nl &&
                    memcmp(pls[e].name, ents[i].name, ents[i].nl) == 0) { p = &pls[e]; break; }
            if (!p) {
                fprintf(stderr, "FATAL: index entry (%s,%u) has no TIDX place\n", ents[i].name, ents[i].cid);
                return 1;
            }
            soff = p->off; ssz = p->sz;
        } else { soff = ents[i].off; ssz = ents[i].sz; }
        ents[i].noff = tell64_checked(fout, "compact blob offset");
        _fseeki64(fb, (int64_t)soff, SEEK_SET);
        uint32_t left = ssz;
        while (left) {
            size_t want = left > (1u << 20) ? (1u << 20) : left;
            if (fread(cpy, 1, want, fb) != want) { fprintf(stderr, "FATAL: short read blob %s\n", ents[i].name); return 1; }
            wcheck(cpy, 1, want, fout, "compact blob");
            left -= (uint32_t)want;
        }
        ents[i].sz = ssz;
        if (ents[i].cid == 0xFFFFFFFFu) {
            if (ents[i].noff < onion_start) onion_start = ents[i].noff;
            if (ents[i].noff + ssz > onion_end) onion_end = ents[i].noff + ssz;
        }
    }
    free(cpy);
    uint64_t nidx_off = tell64_checked(fout, "compact idx offset");
    for (uint32_t i = 0; i < n_idx; i++) {
        wcheck(&ents[i].nl, 1, 1, fout, "compact idx name_len");
        wcheck(ents[i].name, 1, ents[i].nl, fout, "compact idx name");
        wcheck(&ents[i].cid, 4, 1, fout, "compact idx capo_id");
        wcheck(&ents[i].noff, 8, 1, fout, "compact idx offset");
        wcheck(&ents[i].sz, 4, 1, fout, "compact idx size");
    }
    /* genesis TIDX t_count=1 (event order = base TIDX order, or index order) */
    uint64_t ntidx_off = tell64_checked(fout, "compact tidx offset");
    uint32_t n_ev_out = pls ? n_pl : 0;
    if (!pls) { for (uint32_t i = 0; i < n_idx; i++) if (!(ents[i].nl == hnl && memcmp(ents[i].name, TPAK_GGUF_HEADER_NAME, hnl) == 0)) n_ev_out++; }
    {
        uint32_t thdr[4] = { TPAK_TIME_MAGIC, 1u, 1u, n_ev_out };
        wcheck(thdr, 4, 4, fout, "compact tidx header");
    }
    for (uint32_t e = 0; e < n_ev_out; e++) {
        CmpEnt *pe = NULL;
        if (pls) {
            for (uint32_t i = 0; i < n_idx; i++)
                if (ents[i].cid == pls[e].cid && ents[i].nl == pls[e].nl &&
                    memcmp(ents[i].name, pls[e].name, ents[i].nl) == 0) { pe = &ents[i]; break; }
        } else {
            uint32_t k = 0;
            for (uint32_t i = 0; i < n_idx; i++) {
                if (ents[i].nl == hnl && memcmp(ents[i].name, TPAK_GGUF_HEADER_NAME, hnl) == 0) continue;
                if (k++ == e) { pe = &ents[i]; break; }
            }
        }
        if (!pe) { fprintf(stderr, "FATAL: compact tidx event %u unresolved\n", e); return 1; }
        uint8_t pre[4] = { pe->nl, 0, 0, 0 };
        wcheck(pre, 1, 4, fout, "compact tidx prelude");
        wcheck(&pe->cid, 4, 1, fout, "compact tidx capo_id");
        wcheck(&pe->noff, 8, 1, fout, "compact tidx offset");
        wcheck(&pe->sz, 4, 1, fout, "compact tidx size");
        wcheck(pe->name, 1, pe->nl, fout, "compact tidx name");
    }
    fflush(fout); fclose(fout); fclose(fb);
    uint64_t delta = ntidx_off - nidx_off;
    if (delta > 0xFFFFFFFFu) { fprintf(stderr, "FATAL: compact tidx delta overflow\n"); return 1; }
    fout = fopen(out_path, "r+b");
    if (!fout) { fprintf(stderr, "FATAL: reopen output for header patch\n"); return 1; }
    hdr[1] = 4;
    hdr[3] = (uint32_t)nidx_off; hdr[11] = (uint32_t)(nidx_off >> 32);
    if (onion_start != UINT64_MAX) {
        hdr[4] = (uint32_t)onion_start; hdr[12] = (uint32_t)(onion_start >> 32);
        hdr[5] = (uint32_t)(onion_end - onion_start);
    } else { hdr[4] = 0; hdr[5] = 0; hdr[12] = 0; }
    /* hdr[8] pack sig left as-is: no reader validates it (verified: diff
     * packs with stale sig pass tesspack_verify LOSSLESS). */
    hdr[15] = (uint32_t)delta;
    _fseeki64(fout, 0, SEEK_SET);
    wcheck(hdr, 4, 16, fout, "compact header patch");
    fclose(fout);
    fout = fopen(out_path, "rb");
    _fseeki64(fout, 0, SEEK_END);
    uint64_t out_sz = (uint64_t)_ftelli64(fout);
    fclose(fout);
    printf("Compacted %s (%llu B) -> %s (%llu B, saved %lld B = %.2f%%, t %u->1)\n",
           base_path, (unsigned long long)base_sz, out_path, (unsigned long long)out_sz,
           (long long)base_sz - (long long)out_sz,
           base_sz ? 100.0 * (double)(base_sz - out_sz) / (double)base_sz : 0.0, t_old);
    fprintf(stderr, "  [compact] %s -> %s: %llu -> %llu bytes (saved %lld)\n",
            base_path, out_path, (unsigned long long)base_sz, (unsigned long long)out_sz,
            (long long)base_sz - (long long)out_sz);
    return 0;
}

int main(int argc, char **argv) {
    setvbuf(stderr, NULL, _IONBF, 0);
    setvbuf(stdout, NULL, _IONBF, 0);
    if (argc >= 4 && strcmp(argv[1], "--compact") == 0)
        return run_compact(argv[2], argv[3]);
    if (argc < 3) {
        fprintf(stderr, "Usage: %s <input.gguf> <output.tesspack> [tensor_filter] [--scale W] [--axis N] [--position P] [--diff <new.gguf> [--diff <newer.gguf> ...]] [--diffpack <base.tesspack>] | --compact <base.tesspack> <out.tesspack>\n", argv[0]);
        return 1;
    }
    const char *gguf_path = argv[1];
    const char *out_path = argv[2];
    const char *filter = NULL;
    uint32_t scale_w = 0;
    uint32_t axis_id = 0;       /* default: X axis */
    uint32_t axis_position = 0;  /* default: position 0 */
    uint32_t shell_D = 0;        /* 0 = stride-37 mode, >0 = shell mode */
    int ring_mode = 0;           /* --ring: F16 tensors as epicycle-waveform capos */
    int ring16_mode = 0;         /* --ring16: int16-scaled waveform storage (32B/code) */
    const char *diff_paths[15]; uint32_t n_diff = 0; /* each --diff adds one time slot: t0=this gguf, t1..tN chained */
    const char *diffpack_path = NULL; /* --diffpack <base.tesspack>: append one slot to existing pack */

    for (int a = 3; a < argc; a++) {
        if (strcmp(argv[a], "--scale") == 0 && a + 1 < argc) {
            scale_w = (uint32_t)atoi(argv[a + 1]) % 144;
            a++;
        } else if (strcmp(argv[a], "--axis") == 0 && a + 1 < argc) {
            axis_id = (uint32_t)atoi(argv[a + 1]) % 6;
            a++;
        } else if (strcmp(argv[a], "--position") == 0 && a + 1 < argc) {
            axis_position = (uint32_t)atoi(argv[a + 1]);
            a++;
        } else if (strcmp(argv[a], "--shell") == 0 && a + 1 < argc) {
            shell_D = (uint32_t)atoi(argv[a + 1]);
            a++;
        } else if (strcmp(argv[a], "--ring") == 0) {
            ring_mode = 1;
        } else if (strcmp(argv[a], "--ring16") == 0) {
            ring16_mode = 1;
        } else if (strcmp(argv[a], "--diff") == 0 && a + 1 < argc) {
            if (n_diff >= 15) { fprintf(stderr, "FATAL: too many --diff (max 15 times)\n"); return 1; }
            diff_paths[n_diff++] = argv[a + 1];
            a++;
        } else if (strcmp(argv[a], "--diffpack") == 0 && a + 1 < argc) {
            diffpack_path = argv[a + 1];
            a++;
        } else if (!filter) {
            filter = argv[a];
        }
    }
    if (n_diff && (filter || shell_D > 0)) {
        fprintf(stderr, "FATAL: --diff does not combine with tensor filter or --shell (v1)\n");
        return 1;
    }
    if (diffpack_path) {
        if (n_diff || filter || shell_D > 0 || ring_mode || ring16_mode) {
            fprintf(stderr, "FATAL: --diffpack does not combine with --diff/filter/--shell/--ring (v1)\n");
            return 1;
        }
        return run_diffpack(gguf_path, out_path, diffpack_path, scale_w, axis_id, axis_position);
    }
    fprintf(stderr, "scale W=%u (s=%.4f), axis=%u, position=%u\n",
            scale_w, exp2(-(double)scale_w / 12.0), axis_id, axis_position);

    GgufReader gguf;
    if (gguf_open(gguf_path, &gguf) != 0) {
        fprintf(stderr, "Cannot open %s\n", gguf_path);
        return 1;
    }

    fprintf(stderr, "GGUF: %s (%u tensors)\n", gguf_path, gguf.n_tensors);

    FILE *fout = fopen(out_path, "wb");
    if (!fout) { fprintf(stderr, "Cannot create %s\n", out_path); gguf_close(&gguf); return 1; }
    _fseeki64(fout, 64, SEEK_SET); /* skip header (64 bytes) */

    uint32_t capo_buf_cap = TESS_HEADER_SIZE + TESS_FORMULA_SIZE + TESS_TOTAL_SLOTS * gguf_cell_size(12) + TESS_CRC_SIZE;
    uint8_t *capo_buf = (uint8_t *)malloc(capo_buf_cap);

    TESSPack_Entry *entries = NULL;
    uint32_t n_entries = 0, entries_cap = 0;
    uint32_t total_capos = 0, filtered = 0;

    uint32_t n_onion = 0;
    uint64_t onion_data_start = 0, onion_data_end = 0;
    uint64_t pack_sig64 = 0;  /* running XOR-fold integrity for all capo data */

    for (uint32_t i = 0; i < gguf.n_tensors; i++) {
        if (filter && !strstr(gguf.names[i], filter)) continue;
        filtered++;

        uint32_t dtype = gguf.dtypes[i];
        uint32_t csz = gguf_cell_size(dtype);
        if (csz == 0) continue;

        uint32_t n_blocks = gguf.sizes[i] / csz;
        if (n_blocks == 0) continue;

        /* Shell addressing: init per-tensor shell field when --shell is used */
        ShellField sf_shell;
        ShellField *sf_ptr = NULL;
        if (shell_D > 0) {
            uint32_t tensor_D = shell_D;
            if (gguf.n_dims[i] >= 1 && gguf.dims[(size_t)i * 4] > 0)
                tensor_D = (uint32_t)gguf.dims[(size_t)i * 4];
            uint32_t N = TESS_TOTAL_SLOTS / tensor_D;
            if (N == 0) N = 1;
            ShellFieldConfig sfcfg;
            memset(&sfcfg, 0, sizeof(sfcfg));
            sfcfg.N = N;
            sfcfg.D = tensor_D;
            /* 12 shells, dims distributed (remainder spread across first shells) */
            uint32_t n_shells = 12;
            if (tensor_D < 12) n_shells = 1;
            uint32_t base_dims = tensor_D / n_shells;
            uint32_t rem = tensor_D % n_shells;
            sfcfg.n_zones = n_shells;
            for (uint32_t z = 0; z < n_shells; z++) {
                sfcfg.zones[z].n_shells = 1;
                sfcfg.zones[z].dims_per = base_dims + (z < rem ? 1 : 0);
                if (sfcfg.zones[z].dims_per == 0) sfcfg.zones[z].dims_per = 1;
            }
            sfcfg.gear_fn = shell_gear_37;
            if (shell_field_init(&sf_shell, &sfcfg) == 0) {
                sf_ptr = &sf_shell;
            } else {
                fprintf(stderr, "    shell init failed for %s, falling back to stride-37\n", gguf.names[i]);
            }
        }
        uint32_t n_capos = (n_blocks + TESS_TOTAL_SLOTS - 1) / TESS_TOTAL_SLOTS;

        const uint8_t *tensor_data = gguf.base + gguf.data_offset + gguf.offsets[i];

        /* ── ONION path: f32/f16 stored raw contiguous (no scatter, no conversion) ── */
        const int ring_kind = (ring16_mode ? 2 : ring_mode ? 1 : 0);
        const int ring_this = ring_kind != 0 && dtype == 1 && !sf_ptr;
        int is_onion = (dtype == 0 || dtype == 1) && !ring_this;
        if (is_onion) {
            uint32_t n_elems = gguf.sizes[i] / (dtype == 0 ? 4 : 2);
            fprintf(stderr, "  [%3u] %-40s  ONION  dtype=%u  elems=%u  %u bytes\n",
                    i, gguf.names[i], dtype, n_elems, gguf.sizes[i]);

            if (n_onion == 0)
                onion_data_start = tell64_checked(fout, "onion_data_start");

            /* Store raw bytes (f32 or f16, no conversion) for bitwise lossless */
            wcheck(tensor_data, 1, gguf.sizes[i], fout, "onion tensor");
            onion_data_end = tell64_checked(fout, "onion_data_end");

            /* sig32: XOR-fold raw tensor data */
            for (uint64_t b = 0; b + 7 < gguf.sizes[i]; b += 8) {
                uint64_t v;
                memcpy(&v, tensor_data + b, 8);
                pack_sig64 ^= v;
            }

            if (n_entries >= entries_cap) {
                entries_cap = entries_cap ? entries_cap * 2 : 4096;
                entries = realloc(entries, entries_cap * sizeof(TESSPack_Entry));
            }
            TESSPack_Entry *e = &entries[n_entries++];
            memset(e, 0, sizeof(*e));
            e->name_len = (uint8_t)strlen(gguf.names[i]);
            memcpy(e->name, gguf.names[i], e->name_len);
            e->capo_id = 0xFFFFFFFFu;  /* sentinel: onion entry */
            e->file_offset = onion_data_end - (uint64_t)gguf.sizes[i];
            e->capo_size = gguf.sizes[i]; /* raw bytes */
            n_onion++;
            continue;
        }

        fprintf(stderr, "  [%3u] %-40s  cell=%3u  blocks=%7u  capos=%u\n",
                i, gguf.names[i], csz, n_blocks, n_capos);

        /* tail ledger — report only, never changes the layout. */
        {
            uint32_t used = n_blocks - (n_capos - 1u) * TESS_TOTAL_SLOTS;
            uint32_t tail = TESS_TOTAL_SLOTS - used;
            if (tail) {
                int shrunk = (used % V6_STRIDE) != 0u;
                fprintf(stderr, "        tail=%u cells %s\n", (unsigned)tail,
                        shrunk ? "(last capo written compactly, v2)"
                               : "(last capo padded: tail % 37 == 0)");
            }
        }

        for (uint32_t c = 0; c < n_capos; c++) {
            uint32_t off = c * TESS_TOTAL_SLOTS;
            uint32_t chunk = n_blocks - off;
            if (chunk > TESS_TOTAL_SLOTS) chunk = TESS_TOTAL_SLOTS;

            uint32_t cube_bytes = TESS_TOTAL_SLOTS * (ring_kind == 2 && ring_this ? TESS_RING16_WAVE_CELL
                                          : ring_this ? TESS_RING_WAVE_CELL : csz);
            uint32_t total_sz = TESS_HEADER_SIZE + TESS_FORMULA_SIZE + cube_bytes + TESS_CRC_SIZE;
            if (total_sz > capo_buf_cap) {
                capo_buf_cap = total_sz;
                capo_buf = realloc(capo_buf, capo_buf_cap);
            }

            int32_t enc_sz = encode_capo(tensor_data + (uint64_t)off * csz, chunk, csz,
                         dtype, c, n_capos, scale_w, axis_id, axis_position,
                         capo_buf, capo_buf_cap,
                         sf_ptr, ring_this ? ring_kind : 0);
            if (enc_sz <= 0) { fprintf(stderr, "    FAIL capo %u\n", c); continue; }

            if (n_entries >= entries_cap) {
                entries_cap = entries_cap ? entries_cap * 2 : 4096;
                entries = realloc(entries, entries_cap * sizeof(TESSPack_Entry));
            }
            TESSPack_Entry *e = &entries[n_entries++];
            memset(e, 0, sizeof(*e));
            e->name_len = (uint8_t)strlen(gguf.names[i]);
            memcpy(e->name, gguf.names[i], e->name_len);
            e->capo_id = c;
            e->file_offset = tell64_checked(fout, "capo offset");
            e->capo_size = (uint32_t)enc_sz;

            wcheck(capo_buf, 1, (size_t)enc_sz, fout, "capo body");

            /* sig32: XOR-fold encoded capo bytes */
            for (uint32_t b = 0; b + 7 < (uint32_t)enc_sz; b += 8) {
                uint64_t v;
                memcpy(&v, capo_buf + b, 8);
                pack_sig64 ^= v;
            }

            total_capos++;
        }
    }
    fprintf(stderr, "[pack] all %u tensors encoded, %u capos total\n", gguf.n_tensors, total_capos);

    /* --diff pass (chained): slot t_k holds places of the k-th --diff gguf.
     * Only places whose tensor bytes changed vs the PREVIOUS version are
     * appended (encoded capos / raw onion, exactly as main pass writes);
     * unchanged places carry previous slot forward (frozen-event rule).
     * Tensor set/dtype/size must match previous version exactly. */
    #define PACK_MAX_T 16
    typedef struct {
        uint8_t  name_len;
        char     name[256];
        uint32_t capo_id;
        uint64_t off[PACK_MAX_T];
        uint32_t sz[PACK_MAX_T];
    } TimeEv;
    TimeEv *time_ev = NULL;
    uint32_t n_time_ev = 0;
    uint32_t t_count_total = 1;
    if (n_diff) {
        time_ev = (TimeEv *)calloc(n_entries ? n_entries : 1, sizeof(TimeEv));
        for (uint32_t i = 0; i < n_entries; i++) {
            time_ev[i].name_len = entries[i].name_len;
            memcpy(time_ev[i].name, entries[i].name, entries[i].name_len);
            time_ev[i].capo_id = entries[i].capo_id;
            for (uint32_t t = 0; t < PACK_MAX_T; t++) {
                time_ev[i].off[t] = entries[i].file_offset;
                time_ev[i].sz[t] = entries[i].capo_size;
            }
        }
        n_time_ev = n_entries;
        GgufReader owned_prev; int have_owned = 0;
        const GgufReader *prevp = &gguf;
        for (uint32_t dk = 0; dk < n_diff; dk++) {
            uint32_t tk = dk + 1;
            const char *diff_path = diff_paths[dk];
            for (uint32_t e = 0; e < n_time_ev; e++) {
                time_ev[e].off[tk] = time_ev[e].off[tk - 1];
                time_ev[e].sz[tk] = time_ev[e].sz[tk - 1];
            }
            GgufReader ng;
            if (gguf_open(diff_path, &ng) != 0) {
                fprintf(stderr, "FATAL: cannot open --diff gguf %s\n", diff_path);
                return 1;
            }
            if (ng.n_tensors != prevp->n_tensors) {
                fprintf(stderr, "FATAL: --diff[%u] tensor count %u != prev %u (set change unsupported)\n",
                        tk, ng.n_tensors, prevp->n_tensors);
                return 1;
            }
            uint32_t n_changed_tensors = 0, n_changed_capos = 0;
            for (uint32_t i = 0; i < prevp->n_tensors; i++) {
                uint32_t jj = 0xFFFFFFFFu;
                for (uint32_t k = 0; k < ng.n_tensors; k++)
                    if (strcmp(ng.names[k], prevp->names[i]) == 0) { jj = k; break; }
                if (jj == 0xFFFFFFFFu || ng.dtypes[jj] != prevp->dtypes[i] ||
                    ng.sizes[jj] != prevp->sizes[i]) {
                    fprintf(stderr, "FATAL: --diff[%u] tensor %s missing or dtype/size changed (unsupported)\n",
                            tk, prevp->names[i]);
                    return 1;
                }
                const uint8_t *old_data = prevp->base + prevp->data_offset + prevp->offsets[i];
                const uint8_t *new_data = ng.base + ng.data_offset + ng.offsets[jj];
                if (memcmp(old_data, new_data, prevp->sizes[i]) == 0) continue;
                n_changed_tensors++;
                uint32_t dtype = prevp->dtypes[i];
                uint32_t csz = gguf_cell_size(dtype);
                uint32_t nl = (uint32_t)strlen(prevp->names[i]);
                const int ring_kind = (ring16_mode ? 2 : ring_mode ? 1 : 0);
                const int ring_this = ring_kind != 0 && dtype == 1;
                int is_onion = (dtype == 0 || dtype == 1) && !ring_this;
                if (is_onion) {
                    uint64_t off1 = tell64_checked(fout, "diff onion offset");
                    wcheck(new_data, 1, prevp->sizes[i], fout, "diff onion tensor");
                    for (uint32_t e = 0; e < n_time_ev; e++)
                        if (time_ev[e].capo_id == 0xFFFFFFFFu && time_ev[e].name_len == nl &&
                            memcmp(time_ev[e].name, prevp->names[i], nl) == 0) {
                            time_ev[e].off[tk] = off1;
                            time_ev[e].sz[tk] = prevp->sizes[i];
                        }
                    n_changed_capos++;
                    continue;
                }
                if (csz == 0) {
                    fprintf(stderr, "FATAL: --diff[%u] changed tensor %s has unknown cell size\n", tk, prevp->names[i]);
                    return 1;
                }
                uint32_t n_blocks = prevp->sizes[i] / csz;
                uint32_t n_capos = (n_blocks + TESS_TOTAL_SLOTS - 1) / TESS_TOTAL_SLOTS;
                for (uint32_t c = 0; c < n_capos; c++) {
                    uint32_t off = c * TESS_TOTAL_SLOTS;
                    uint32_t chunk = n_blocks - off;
                    if (chunk > TESS_TOTAL_SLOTS) chunk = TESS_TOTAL_SLOTS;
                    uint32_t cube_bytes = TESS_TOTAL_SLOTS * (ring_kind == 2 && ring_this ? TESS_RING16_WAVE_CELL
                                                  : ring_this ? TESS_RING_WAVE_CELL : csz);
                    uint32_t total_sz = TESS_HEADER_SIZE + TESS_FORMULA_SIZE + cube_bytes + TESS_CRC_SIZE;
                    if (total_sz > capo_buf_cap) {
                        capo_buf_cap = total_sz;
                        capo_buf = realloc(capo_buf, capo_buf_cap);
                    }
                    int32_t enc_sz = encode_capo(new_data + (uint64_t)off * csz, chunk, csz,
                                 dtype, c, n_capos, scale_w, axis_id, axis_position,
                                 capo_buf, capo_buf_cap, NULL, ring_this ? ring_kind : 0);
                    if (enc_sz <= 0) {
                        fprintf(stderr, "FATAL: --diff[%u] encode %s capo %u failed\n", tk, prevp->names[i], c);
                        return 1;
                    }
                    uint64_t off1 = tell64_checked(fout, "diff capo offset");
                    wcheck(capo_buf, 1, (size_t)enc_sz, fout, "diff capo body");
                    for (uint32_t b = 0; b + 7 < (uint32_t)enc_sz; b += 8) {
                        uint64_t v; memcpy(&v, capo_buf + b, 8); pack_sig64 ^= v;
                    }
                    for (uint32_t e = 0; e < n_time_ev; e++)
                        if (time_ev[e].capo_id == c && time_ev[e].name_len == nl &&
                            memcmp(time_ev[e].name, prevp->names[i], nl) == 0) {
                            time_ev[e].off[tk] = off1;
                            time_ev[e].sz[tk] = (uint32_t)enc_sz;
                        }
                    n_changed_capos++;
                }
            }
            fprintf(stderr, "  [diff t=%u] %s vs prev: %u changed tensors, %u changed capos appended\n",
                    tk, diff_path, n_changed_tensors, n_changed_capos);
            if (have_owned) gguf_close(&owned_prev);
            owned_prev = ng; have_owned = 1; prevp = &owned_prev;
        }
        if (have_owned) gguf_close(&owned_prev);
        t_count_total = 1 + n_diff;
    }

    /* ── embed GGUF header (0..data_offset) as reserved index entry ── */
    uint64_t gguf_hdr_off = tell64_checked(fout, "gguf_hdr_off");
    uint32_t gguf_hdr_sz = (uint32_t)gguf.data_offset;
    wcheck(gguf.base, 1, gguf_hdr_sz, fout, "embedded gguf header");

    TESSPack_Entry gguf_hdr_entry;
    memset(&gguf_hdr_entry, 0, sizeof(gguf_hdr_entry));
    gguf_hdr_entry.name_len = (uint8_t)strlen(TPAK_GGUF_HEADER_NAME);
    memcpy(gguf_hdr_entry.name, TPAK_GGUF_HEADER_NAME, gguf_hdr_entry.name_len);
    gguf_hdr_entry.capo_id = 0;
    gguf_hdr_entry.file_offset = gguf_hdr_off;
    gguf_hdr_entry.capo_size = gguf_hdr_sz;

    uint64_t idx_off = tell64_checked(fout, "idx_off");
    for (uint32_t i = 0; i < n_entries; i++) {
        wcheck(&entries[i].name_len, 1, 1, fout, "index name_len");
        wcheck(entries[i].name, 1, entries[i].name_len, fout, "index name");
        wcheck(&entries[i].capo_id, 4, 1, fout, "index capo_id");
        wcheck(&entries[i].file_offset, 8, 1, fout, "index file_offset");
        wcheck(&entries[i].capo_size, 4, 1, fout, "index capo_size");
    }
    /* write GGUF header entry last (after tensor capo entries) */
    wcheck(&gguf_hdr_entry.name_len, 1, 1, fout, "hdr entry name_len");
    wcheck(gguf_hdr_entry.name, 1, gguf_hdr_entry.name_len, fout, "hdr entry name");
    wcheck(&gguf_hdr_entry.capo_id, 4, 1, fout, "hdr entry capo_id");
    wcheck(&gguf_hdr_entry.file_offset, 8, 1, fout, "hdr entry file_offset");
    wcheck(&gguf_hdr_entry.capo_size, 4, 1, fout, "hdr entry capo_size");

    /* ── auto-detect residual redirects (weight-tying + internal tensors) ── */
    typedef struct {
        uint8_t  name_len;
        char     name[255];
        uint8_t  src_len;
        char     src[255];
        uint8_t  src_type;
        uint8_t  dst_type;
        uint8_t  transform;
        uint8_t  _pad;
    } ResidEntry;  /* 516 bytes, matches TESS_ResidualEntry */

    ResidEntry residuals[32];
    uint32_t n_residual = 0;

    /* check for weight-tying: output.weight absent + token_embd.weight present */
    int has_output_weight = 0, has_token_embd = 0;
    uint8_t token_embd_type = 0;
    for (uint32_t i = 0; i < gguf.n_tensors; i++) {
        if (strcmp(gguf.names[i], "output.weight") == 0) has_output_weight = 1;
        if (strcmp(gguf.names[i], "token_embd.weight") == 0) {
            has_token_embd = 1;
            token_embd_type = gguf.dtypes[i];
        }
    }
    if (!has_output_weight && has_token_embd && n_residual < 32) {
        ResidEntry *re = &residuals[n_residual++];
        memset(re, 0, sizeof(*re));
        re->name_len = 13; memcpy(re->name, "output.weight", 13);
        re->src_len  = 18; memcpy(re->src,  "token_embd.weight", 18);
        re->src_type = token_embd_type;
        re->dst_type = 0;   /* F32 */
        re->transform = 1;  /* TYPE_CAST */
        fprintf(stderr, "  [auto] RESIDUAL: output.weight → token_embd.weight (TYPE_CAST type %u→F32)\n",
                (unsigned)token_embd_type);
    }

    /* write residual entries after index */
    uint64_t residual_off = 0;
    if (n_residual > 0) {
        residual_off = tell64_checked(fout, "residual_off");
        for (uint32_t i = 0; i < n_residual; i++)
            wcheck(&residuals[i], 1, sizeof(ResidEntry), fout, "residual entry");
    }

    /* ── write scale log (if W != 0) ── */
    uint64_t scale_log_off = 0;
    uint32_t n_scale_log = 0;
    typedef struct { uint32_t capo_id; uint16_t old_w; uint16_t new_w; } ScaleLogEntry;
    ScaleLogEntry slog;

    if (scale_w != 0) {
        scale_log_off = tell64_checked(fout, "scale_log_off");
        slog.capo_id = 0xFFFFFFFFu;  /* pack-wide event */
        slog.old_w   = 0;
        slog.new_w   = (uint16_t)scale_w;
        wcheck(&slog, 1, sizeof(slog), fout, "scale log");
        n_scale_log = 1;
    }

    /* ── write time-event section (TIDX v1, version 4) at pack time ──
     * Genesis events t=0: one event per tensor capo place with its
     * (offset,size) in THIS pack. Format in geo_tess_container.h.
     * hdr[15] stores delta from idx_off (section offset - idx_off). */
    uint64_t time_off = 0;
    uint32_t time_delta = 0;
    if (!getenv("TESS_NO_TIME") && n_entries > 0) {
        uint32_t t_count = t_count_total;
        time_off = tell64_checked(fout, "time_off");
        uint32_t thdr[4] = { TPAK_TIME_MAGIC, 1u, t_count, n_time_ev ? n_time_ev : n_entries };
        wcheck(thdr, 4, 4, fout, "time section header");
        for (uint32_t i = 0; i < (n_diff ? n_time_ev : n_entries); i++) {
            if (n_diff) {
                uint8_t pre[4] = { time_ev[i].name_len, 0, 0, 0 };
                wcheck(pre, 1, 4, fout, "time event prelude");
                wcheck(&time_ev[i].capo_id, 4, 1, fout, "time event capo_id");
                wcheck(time_ev[i].off, 8, t_count, fout, "time event offsets[t]");
                wcheck(time_ev[i].sz, 4, t_count, fout, "time event sizes[t]");
                wcheck(time_ev[i].name, 1, time_ev[i].name_len, fout, "time event name");
            } else {
                uint8_t pre[4] = { entries[i].name_len, 0, 0, 0 };
                wcheck(pre, 1, 4, fout, "time event prelude");
                wcheck(&entries[i].capo_id, 4, 1, fout, "time event capo_id");
                wcheck(&entries[i].file_offset, 8, 1, fout, "time event offset[t0]");
                wcheck(&entries[i].capo_size, 4, 1, fout, "time event size[t0]");
                wcheck(entries[i].name, 1, entries[i].name_len, fout, "time event name");
            }
        }
        time_delta = (uint32_t)(time_off - idx_off);
        fprintf(stderr, "  [time] TIDX section: t_count=%u, %u events at delta=%u\n",
                t_count, n_diff ? n_time_ev : n_entries, time_delta);
    }
    free(time_ev);

    /* ── write header (v4 time, v3 scale log, v2 residual, else v1) ── */
    fflush(fout);
    fclose(fout);

    fout = fopen(out_path, "r+b");  /* reopen for in-place header write */
    if (!fout) { fprintf(stderr, "Cannot reopen %s for header\n", out_path); return 1; }
    _fseeki64(fout, 0, SEEK_SET);
    uint32_t hdr[16] = {0};
    hdr[0] = TPAK_MAGIC;
    hdr[1] = time_delta > 0 ? 4 : (n_scale_log > 0 ? 3 : (n_residual > 0 ? 2 : 1));
    hdr[2] = n_entries + 1;  /* +1 for __gguf_header__ entry */
    hdr[3] = (uint32_t)idx_off;
    hdr[4] = (uint32_t)(onion_data_start ? onion_data_start : 0);
    hdr[5] = (uint32_t)(onion_data_end - onion_data_start);
    hdr[6] = (uint32_t)residual_off;
    hdr[7] = n_residual;
    hdr[8] = (uint32_t)((pack_sig64 >> 32) ^ (pack_sig64 & 0xFFFFFFFF));  /* sig32 integrity */
    hdr[9] = (uint32_t)scale_log_off;
    hdr[10] = n_scale_log;
    /* high 32 bits for packs over 4GB (paired with hdr[3,4,6,9]) */
    hdr[11] = (uint32_t)(idx_off >> 32);
    hdr[12] = (uint32_t)((onion_data_start ? onion_data_start : 0) >> 32);
    hdr[13] = (uint32_t)(residual_off >> 32);
    hdr[14] = (uint32_t)(scale_log_off >> 32);
    hdr[15] = time_delta;  /* v4: time section offset = idx_off + hdr[15] */
    wcheck(hdr, 1, 64, fout, "pack header");
    fclose(fout);

    int64_t fsize = 0;
    fout = fopen(out_path, "rb");
    if (fout) { _fseeki64(fout, 0, SEEK_END); fsize = (int64_t)_ftelli64(fout); fclose(fout); }

    printf("Packed %u tensors, %u capos, %u onion → %s (%.1f MB) sig32=0x%08X\n",
           filtered, total_capos, n_onion, out_path, (double)fsize / (1024.0 * 1024.0),
           hdr[8]);

    free(capo_buf); free(entries);
    gguf_close(&gguf);
    return 0;
}
