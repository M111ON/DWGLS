/* bake_rdh_scan.c - BAKE-1: RDH walk over a real GGUF, report only.
 *
 * For every tensor: split it into blocks of `block` bytes, walk each block
 * through rdh_capture() (the geometric 12-gon walk), and report the RDH
 * coordinate (ring, wedge) it lands on. Nothing is written.
 *
 * Gate (BAKE-PLAN 2026-12-07 §4 B1), on qwen3-0.6b-q8_0 and qwen2.5-0.5b:
 *   - every tensor covered exactly once: block_count * block + remainder = bytes
 *   - block count x block size = tensor bytes (remainder 0 = no gap)
 *   - report the address occupancy so collisions are visible, not hidden
 *
 * "What is a block" is still an owner decision (BAKE-PLAN §5 item 2), so the
 * block size is explicit: --block N overrides; default = the dtype's quant
 * block bytes (the field's cell), mirrored from core/gguf_reader.h.
 *
 * BUILD: make bake-rdh-scan
 * RUN:   ./build/bake_rdh_scan <model.gguf> [--block N]
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "../core/gguf_reader.h"
#include "../core/rdh_addr.h"
#include "../core/rdh_capture.h"

/* {type_size, block_size} per GGML type - same table as core/gguf_reader.h.
 * Kept local so this report tool has no llama dependency. */
static const struct { uint16_t tsz, blck; } TINFO[42] = {
    {4,1},{2,1},{18,32},{20,32},{0,0},{0,0},{22,32},{24,32},{34,32},{36,32},
    {84,256},{110,256},{144,256},{176,256},{210,256},{292,256},
    {2,256},{2,256},{2,256},{1,256},{2,32},{1,256},{1,256},{2,256},
    {1,1},{2,1},{4,1},{8,1},{8,1},{1,256},{2,1},
    {0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{6,32}
};
static const char *TNAME[42] = {
    "F32","F16","Q4_0","Q4_1","-","-","Q5_0","Q5_1","Q8_0","Q8_1",
    "Q2_K","Q3_K","Q4_K","Q5_K","Q6_K","Q8_K","IQ2_XXS","IQ2_XS","IQ3_XXS","IQ1_S",
    "IQ4_NL","IQ3_S","IQ2_S","IQ4_XS","I8","I16","I32","I64","F64","IQ1_M","BF16",
    "-","-","-","-","-","-","-","-","-","-","Q1_0"
};

#define ADDR_SPACE (144u * 144u)   /* RDH_CAPTURE_144 capacity */

int main(int argc, char **argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s <model.gguf> [--block N]\n", argv[0]); return 1; }
    const char *path = argv[1];
    uint64_t block_override = 0;
    for (int i = 2; i + 1 < argc; i++)
        if (strcmp(argv[i], "--block") == 0) block_override = strtoull(argv[i + 1], NULL, 10);

    GgufReader r;
    if (gguf_open(path, &r) != 0) { fprintf(stderr, "FAIL: cannot open %s\n", path); return 1; }
    RDHConfig cfg = RDH_CAPTURE_144;

    printf("RDH scan (report only, writes nothing)\n");
    printf("model: %s  tensors=%u  data_offset=%llu\n", path, r.n_tensors,
           (unsigned long long)r.data_offset);
    printf("%-44s %-5s %12s %6s %9s %5s %8s %7s\n",
           "tensor", "dtype", "bytes", "block", "blocks", "rem", "distinct", "max/addr");

    uint8_t *hit = (uint8_t *)calloc(ADDR_SPACE, 1);
    uint8_t *global = (uint8_t *)calloc(ADDR_SPACE, 1);
    if (!hit || !global) { fprintf(stderr, "FAIL: OOM\n"); return 1; }

    uint64_t all_bytes = 0, all_blocks = 0, all_rem = 0, all_distinct = 0;
    uint32_t tensors_with_gap = 0;

    for (uint32_t i = 0; i < r.n_tensors; i++) {
        uint32_t dtype = r.dtypes[i];
        uint32_t block = (uint32_t)block_override;
        if (block == 0) block = (dtype < 42) ? TINFO[dtype].tsz : 1;
        if (block == 0) block = 1;

        uint64_t bytes = r.sizes[i];
        const uint8_t *data = NULL;
        if (r.base) data = r.base + r.data_offset + r.offsets[i];
        else {
            /* fallback: copy the tensor once */
            static uint8_t *tmp = NULL; static uint32_t tmp_cap = 0;
            if (bytes > tmp_cap) { free(tmp); tmp = (uint8_t *)malloc((size_t)bytes); tmp_cap = (uint32_t)bytes; }
            if (!tmp || gguf_read_tensor(path, &r, i, tmp, tmp_cap) != 0) continue;
            data = tmp;
        }

        uint64_t nblk = bytes / block, rem = bytes % block;
        memset(hit, 0, ADDR_SPACE);
        uint32_t max_occ = 0;
        for (uint64_t b = 0; b < nblk; b++) {
            int64_t key = rdh_capture(data + b * block, block, &cfg);
            uint32_t ring = (uint32_t)(key / cfg.n_wedges);
            uint32_t wedge = (uint32_t)(key % cfg.n_wedges);
            uint32_t a = ring * 144u + wedge;
            if (a < ADDR_SPACE) {
                if (++hit[a] > max_occ) max_occ = hit[a];
                global[a] = 1;
            }
        }
        uint32_t distinct = 0;
        for (uint32_t a = 0; a < ADDR_SPACE; a++) if (hit[a]) distinct++;

        const char *tn = (dtype < 42) ? TNAME[dtype] : "?";
        printf("%-44.44s %-5s %12llu %6u %9llu %5llu %8u %7u\n",
               r.names[i], tn, (unsigned long long)bytes, block,
               (unsigned long long)nblk, (unsigned long long)rem, distinct, max_occ);

        all_bytes += bytes; all_blocks += nblk; all_rem += rem; all_distinct += distinct;
        if (rem) tensors_with_gap++;
    }

    uint32_t gdistinct = 0;
    for (uint32_t a = 0; a < ADDR_SPACE; a++) if (global[a]) gdistinct++;

    printf("== summary ==\n");
    printf("tensors=%u  bytes=%llu  blocks=%llu  remainder=%llu  tensors_with_gap=%u\n",
           r.n_tensors, (unsigned long long)all_bytes, (unsigned long long)all_blocks,
           (unsigned long long)all_rem, tensors_with_gap);
    printf("global address coverage: %u / %u (%.1f%%)  sum(distinct per tensor)=%llu\n",
           gdistinct, ADDR_SPACE, 100.0 * gdistinct / ADDR_SPACE,
           (unsigned long long)all_distinct);
    printf("verdict: %s\n", tensors_with_gap == 0
           ? "coverage exact (every tensor: blocks x block == bytes, no gap/overlap)"
           : "GAPS present - block size does not divide every tensor (see rem column)");

    free(hit); free(global);
    gguf_close(&r);
    return tensors_with_gap ? 2 : 0;
}
