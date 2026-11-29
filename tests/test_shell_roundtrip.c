#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "geo_tess_container.h"
#include "geo_shell_field.h"
#include "gguf_reader.h"

static uint32_t gguf_cell_size(uint32_t dtype) {
    static const uint32_t table[] = { 4, 2, 18, 20, 0, 0, 22, 24, 34, 36, 84, 110, 144, 176, 210, 292 };
    if (dtype < sizeof(table)/sizeof(table[0])) return table[dtype];
    if (dtype == 41) return 6;
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 4) { fprintf(stderr, "Usage: %s <tesspack> <gguf> <tensor_name>\n", argv[0]); return 1; }
    const char *pack_path = argv[1];
    const char *gguf_path = argv[2];
    const char *tensor_name = argv[3];

    GgufReader gguf;
    if (gguf_open(gguf_path, &gguf) != 0) { fprintf(stderr, "Cannot open GGUF\n"); return 1; }
    int ti = -1;
    for (uint32_t i = 0; i < gguf.n_tensors; i++)
        if (strcmp(gguf.names[i], tensor_name) == 0) { ti = i; break; }
    if (ti < 0) { fprintf(stderr, "Tensor not found\n"); gguf_close(&gguf); return 1; }
    uint32_t csz = gguf_cell_size(gguf.dtypes[ti]);
    uint64_t n_blocks = gguf.sizes[ti] / csz;
    const uint8_t *src_data = gguf.base + gguf.data_offset + gguf.offsets[ti];
    fprintf(stderr, "GGUF tensor: %s, blocks=%lu, cell_size=%u\n", tensor_name, (unsigned long)n_blocks, csz);

    FILE *f = fopen(pack_path, "rb");
    if (!f) { fprintf(stderr, "Cannot open pack\n"); gguf_close(&gguf); return 1; }
    fseek(f, 0, SEEK_END);
    long file_sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = (uint8_t *)malloc((size_t)file_sz);
    if (!buf || fread(buf, 1, (size_t)file_sz, f) != (size_t)file_sz) {
        fprintf(stderr, "Read error\n"); fclose(f); gguf_close(&gguf); return 1;
    }
    fclose(f);

    /* Read index entries */
    uint64_t capo_offsets[64]; uint32_t capo_n = 0;
    size_t pos = 0;
    while (pos < (size_t)file_sz) {
        size_t found_at = (size_t)-1;
        for (size_t s = pos; s + strlen(tensor_name) <= (size_t)file_sz; s++) {
            if (memcmp(buf + s, tensor_name, strlen(tensor_name)) == 0) { found_at = s; break; }
        }
        if (found_at == (size_t)-1) break;
        uint8_t nl = (found_at > 0) ? buf[found_at - 1] : 0;
        if (nl == (uint8_t)strlen(tensor_name)) {
            uint64_t foff = *(uint64_t *)(buf + found_at + nl + 4);
            uint32_t csz_entry = *(uint32_t *)(buf + found_at + nl + 12);
            if (csz_entry > 0 && foff + csz_entry <= (uint64_t)file_sz) {
                int dup = 0;
                for (uint32_t d = 0; d < capo_n; d++)
                    if (capo_offsets[d] == foff) { dup = 1; break; }
                if (!dup && capo_n < 64) {
                    capo_offsets[capo_n++] = foff;
                }
            }
        }
        pos = found_at + 1;
    }

    fprintf(stderr, "Found %u capos\n", capo_n);

    uint64_t total_decoded = 0;
    int all_ok = 1;

    for (uint32_t ci = 0; ci < capo_n; ci++) {
        uint64_t off = capo_offsets[ci];
        TESS_Header *hdr = (TESS_Header *)(buf + off);
        TESS_Formula *fml = (TESS_Formula *)(buf + off + TESS_HEADER_SIZE);
        uint32_t cell_sz = hdr->cell_size;
        const uint8_t *cube = buf + off + TESS_HEADER_SIZE + TESS_FORMULA_SIZE;
        uint32_t n_elems = hdr->tensor_count ? hdr->tensor_count : hdr->total_slots;

        ShellField sf;
        ShellField *sf_ptr = NULL;
        if (fml->stride_seed == 0) {
            uint32_t D;
            memcpy(&D, fml->_pad, sizeof(D));
            if (D > 0) {
                uint32_t N = TESS_TOTAL_SLOTS / D;
                if (N == 0) N = 1;
                ShellFieldConfig sfcfg;
                memset(&sfcfg, 0, sizeof(sfcfg));
                sfcfg.N = N; sfcfg.D = D;
                uint32_t n_shells = 12;
                if (D < 12) n_shells = 1;
                uint32_t base_dims = D / n_shells;
                uint32_t rem = D % n_shells;
                sfcfg.n_zones = n_shells;
                for (uint32_t z = 0; z < n_shells; z++) {
                    sfcfg.zones[z].n_shells = 1;
                    sfcfg.zones[z].dims_per = base_dims + (z < rem ? 1 : 0);
                    if (sfcfg.zones[z].dims_per == 0) sfcfg.zones[z].dims_per = 1;
                }
                sfcfg.gear_fn = shell_gear_37;
                if (shell_field_init(&sf, &sfcfg) == 0) sf_ptr = &sf;
            }
        }

        uint8_t *decoded = (uint8_t *)malloc((size_t)n_elems * cell_sz);
        memset(decoded, 0, (size_t)n_elems * cell_sz);
        uint32_t eff = TESS_TOTAL_SLOTS;
        for (uint32_t i = 0; i < n_elems; i++) {
            uint32_t slot;
            if (sf_ptr) {
                slot = tess_shell_scatter(sf_ptr, i);
                if (slot >= eff) slot = i % eff;
            } else {
                slot = tess_stride_scatter_in(i, eff);
                if (slot >= eff) slot = i % eff;
            }
            uint32_t src_off = slot * cell_sz;
            if (src_off + cell_sz <= eff * cell_sz) {
                memcpy(decoded + (uint64_t)i * cell_sz, cube + src_off, cell_sz);
            }
        }

        uint64_t base = total_decoded;
        int capo_ok = 1;
        uint32_t first_bad = 0;
        int found_bad = 0;
        for (uint32_t i = 0; i < n_elems; i++) {
            uint64_t idx = base + i;
            if (idx >= n_blocks) break;
            if (memcmp(decoded + (uint64_t)i * cell_sz, src_data + idx * csz, csz) != 0) {
                capo_ok = 0;
                if (!found_bad) {
                    first_bad = i;
                    found_bad = 1;

                }
                break;
            }
        }
        if (!capo_ok) {
            all_ok = 0;
            fprintf(stderr, "  Capo %u: MISMATCH at i=%u\n", fml->capo_id, first_bad);
        } else {
            fprintf(stderr, "  Capo %u: OK (%u elems, %s)\n", fml->capo_id, n_elems, sf_ptr ? "shell" : "stride37");
        }

        total_decoded += n_elems;
        free(decoded);
    }

    fprintf(stderr, "\nRoundtrip: %s (%lu/%lu elems)\n",
            all_ok ? "PASS" : "FAIL", (unsigned long)total_decoded, (unsigned long)n_blocks);
    gguf_close(&gguf);
    free(buf);
    return all_ok ? 0 : 1;
}