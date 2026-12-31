/* tesspack_verify: verify .tesspack against original GGUF — lossless check.
 * Usage: tesspack_verify <model.gguf> <model.tesspack> [tensor_filter]
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "gguf_reader.h"
#include "geo_tess_container.h"
#include "geo_epicycle_chain.h" /* --ring capos: "RING" marker in fml._pad */

static uint32_t gguf_cell_size(uint32_t dtype) {
    static const uint32_t table[] = {
        4, 2, 18, 20, 0, 0, 22, 24, 34, 36, 84, 110, 144, 176, 210, 292,
    };
    if (dtype < sizeof(table)/sizeof(table[0])) return table[dtype];
    if (dtype == 41) return 6;   /* Q1_0 */
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "Usage: %s <model.gguf> <model.tesspack> [tensor_filter]\n", argv[0]);
        return 1;
    }
    const char *gguf_path = argv[1];
    const char *pack_path = argv[2];
    const char *filter = (argc > 3) ? argv[3] : NULL;

    GgufReader gguf;
    if (gguf_open(gguf_path, &gguf) != 0) {
        fprintf(stderr, "Cannot open GGUF: %s\n", gguf_path);
        return 1;
    }

    /* onion (f32/f16) entries are stored raw and contiguous, never scattered —
     * they have no capo to open, so they need their own path here. */
    TESS_PackIndex pi;
    int have_pi = (tess_pack_open_mmap(&pi, pack_path) == 0);

    uint32_t total = 0, matched = 0, failed = 0, skipped = 0;

    for (uint32_t i = 0; i < gguf.n_tensors; i++) {
        if (filter && !strstr(gguf.names[i], filter)) continue;
        total++;

        uint32_t dtype = gguf.dtypes[i];
        uint32_t csz = gguf_cell_size(dtype);
        if (csz == 0) { skipped++; continue; }

        uint32_t n_blocks = gguf.sizes[i] / csz;
        if (n_blocks == 0) { skipped++; continue; }

        const uint8_t *tensor_data = gguf.base + gguf.data_offset + gguf.offsets[i];

        if (have_pi && (dtype == 0 || dtype == 1)) {
            const uint8_t *onion = NULL;
            uint32_t onion_sz = 0;
            if (tess_pack_find_onion(&pi, gguf.names[i], &onion, &onion_sz) == 0) {
                if (onion_sz != gguf.sizes[i]) {
                    fprintf(stderr, "MISMATCH: %s onion size %u != %llu\n", gguf.names[i],
                            onion_sz, (unsigned long long)gguf.sizes[i]);
                    failed++;
                } else if (memcmp(onion, tensor_data, onion_sz) == 0) {
                    matched++;
                } else {
                    fprintf(stderr, "MISMATCH: %s onion bytes\n", gguf.names[i]);
                    failed++;
                }
                continue;
            }
            /* no onion entry: fall back to capo path (older packs store f32/f16 as capos) */
        }

        uint32_t n_capos = (n_blocks + TESS_TOTAL_SLOTS - 1) / TESS_TOTAL_SLOTS;

        for (uint32_t c = 0; c < n_capos; c++) {
            uint32_t off = c * TESS_TOTAL_SLOTS;
            uint32_t chunk = n_blocks - off;
            if (chunk > TESS_TOTAL_SLOTS) chunk = TESS_TOTAL_SLOTS;

            TESS_CapoReader cr;
            if (tess_capo_open_pack(&cr, pack_path, gguf.names[i], c) != 0) {
                fprintf(stderr, "FAIL open pack: %s capo %u\n", gguf.names[i], c);
                failed++;
                continue;
            }

            uint8_t *decoded = (uint8_t *)malloc((uint64_t)chunk * csz);
            if (cr.fml && memcmp(cr.fml->_pad, "RING", 4) == 0) {
                /* ring capo: cube cells are epicycle waveforms (64B/code);
                 * gather by placement slot, peel nibble rings -> F16 codes */
                static const EcRing nib[4] = {{1,16},{2,16},{3,16},{4,16}};
                uint32_t eff = tess_capo_eff_slots(cr.hdr);
                int32_t *waves = (int32_t *)malloc((uint64_t)chunk * EC_L * 2 * 4);
                for (uint32_t i2 = 0; i2 < chunk; i2++) {
                    uint32_t slot = tess_stride_scatter_in(i2, eff);
                    memcpy(waves + (size_t)i2 * EC_L * 2,
                           cr.cube_data + (uint64_t)slot * (EC_L * 2 * sizeof(int32_t)),
                           EC_L * 2 * sizeof(int32_t));
                }
                uint32_t *vals = (uint32_t *)malloc((uint64_t)chunk * 4);
                uint16_t *out16 = (uint16_t *)decoded;
                for (int j = 0; j < 4; j++) {
                    ec_decode_ring(waves, nib[j], chunk, vals, NULL);
                    for (uint32_t i2 = 0; i2 < chunk; i2++)
                        out16[i2] = (uint16_t)((j == 0) ? vals[i2]
                                                       : out16[i2] | (uint16_t)(vals[i2] << (4 * j)));
                }
                free(waves); free(vals);
            } else {
                tess_capo_load_range(&cr, 0, chunk, decoded);
            }
            tess_capo_close(&cr);

            const uint8_t *expected = tensor_data + (uint64_t)off * csz;
            if (memcmp(decoded, expected, (uint64_t)chunk * csz) == 0) {
                matched++;
            } else {
                fprintf(stderr, "MISMATCH: %s capo %u\n", gguf.names[i], c);
                for (uint32_t j = 0; j < chunk * csz; j++) {
                    if (decoded[j] != expected[j]) {
                        fprintf(stderr, "  first diff at cell %u byte %u: got %02x expected %02x\n",
                                j / csz, j % csz, decoded[j], expected[j]);
                        break;
                    }
                }
                failed++;
            }
            free(decoded);
        }
    }

    printf("Verify: %u/%u capos matched, %u failed, %u skipped\n", matched, total, failed, skipped);
    if (have_pi) tess_pack_close(&pi);
    gguf_close(&gguf);
    return failed ? 1 : 0;
}
