/* test_ring_loadrange.c — tess_capo_load_range must transparently peel
 * --ring capos (marker "RING") back to raw F16 codes, so bridge/serve
 * readers need no ring-specific path.
 * BUILD: gcc -O2 -Icore -Iinclude tests/test_ring_loadrange.c -o build/test_ring_loadrange -lm
 * RUN:   test_ring_loadrange <ring.tesspack> <expected.bin> <tensor-name>
 * expected.bin = raw tensor bytes dumped from the source GGUF.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include "geo_tess_container.h"

int main(int argc, char **argv)
{
    if (argc < 4) { fprintf(stderr, "usage: %s <pack> <expected.bin> <tensor>\n", argv[0]); return 2; }
    FILE *f = fopen(argv[2], "rb");
    if (!f) { perror(argv[2]); return 2; }
    fseek(f, 0, SEEK_END); long exp_sz = ftell(f); fseek(f, 0, SEEK_SET);
    uint8_t *expected = malloc(exp_sz);
    if (fread(expected, 1, exp_sz, f) != (size_t)exp_sz) { fprintf(stderr, "read fail\n"); return 2; }
    fclose(f);

    uint32_t total_elems = (uint32_t)(exp_sz / 2);
    uint32_t n_capos = (total_elems + TESS_TOTAL_SLOTS - 1) / TESS_TOTAL_SLOTS;
    uint8_t *got = malloc(exp_sz);
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    for (uint32_t c = 0; c < n_capos; c++) {
        uint32_t off = c * TESS_TOTAL_SLOTS;
        uint32_t chunk = total_elems - off; if (chunk > TESS_TOTAL_SLOTS) chunk = TESS_TOTAL_SLOTS;
        TESS_CapoReader cr;
        if (tess_capo_open_pack(&cr, argv[1], argv[3], c) != 0) {
            fprintf(stderr, "FAIL open capo %u\n", c); return 1;
        }
        int got_bytes = tess_capo_load_range(&cr, 0, chunk, got + (uint64_t)off * 2);
        tess_capo_close(&cr);
        if (got_bytes != (int)(chunk * 2)) {
            fprintf(stderr, "FAIL load_range capo %u bytes=%d expected %u\n", c, got_bytes, chunk * 2);
            return 1;
        }
    }
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double ms = (t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) / 1e6;
    int ok = memcmp(got, expected, exp_sz) == 0;
    printf("[%s] ring load_range %u capos, %ld bytes, %.1f ms (%.2f MB/s codes)\n",
           ok ? "PASS" : "FAIL", n_capos, exp_sz, ms, exp_sz / (ms / 1000.0) / 1e6);
    return ok ? 0 : 1;
}
