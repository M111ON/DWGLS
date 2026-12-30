/*
 * mem_bw_bench.c — host memory bandwidth across cache levels
 * ═══════════════════════════════════════════════════════════════════
 * Re-run after any RAM change (re-seat, dual channel, XMP) to see whether
 * the DRAM numbers moved. Working sets sweep L2 → L3 → DRAM, best of 3.
 *
 *   CPU (this machine) : Pentium G4400, 512 KB L2, 3 MB L3, DDR4-2133
 *   DDR4-2133 peak     : single channel 17.1 GB/s, dual 34.1 GB/s
 *                        (real copy traffic is ~40-60% of peak)
 *
 * read  = 4 independent accumulator chains (bandwidth, not latency)
 * write = memset
 * copy  = memcpy; the GB/s column counts bytes copied, traffic is 2x
 *
 * BUILD: gcc -O2 -Wall -Wextra -o build/mem_bw_bench bench/mem_bw_bench.c
 * RUN:   ./build/mem_bw_bench
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>

static double now_s(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec / 1e9;
}

static void run(size_t n, const char *label) {
    uint8_t *a = (uint8_t *)malloc(n);
    uint8_t *b = (uint8_t *)malloc(n);
    if (!a || !b) { printf("%-8s oom\n", label); free(a); free(b); return; }
    memset(a, 1, n);
    memset(b, 2, n);

    int reps = (int)((2ull << 30) / n);
    if (reps < 1) reps = 1;
    if (reps > 20000) reps = 20000;

    double bc = 0, br = 0, bw = 0;
    uint64_t chk = 0;
    for (int trial = 0; trial < 3; trial++) {
        double t0 = now_s();
        for (int r = 0; r < reps; r++) memcpy(b, a, n);
        double dt = now_s() - t0;
        if ((double)n * reps / dt > bc) bc = (double)n * reps / dt;

        uint64_t acc = 0;
        t0 = now_s();
        for (int r = 0; r < reps; r++) {
            const uint64_t *p = (const uint64_t *)a;
            uint64_t s0 = 0, s1 = 0, s2 = 0, s3 = 0;
            size_t i = 0;
            for (; i + 4 <= n / 8; i += 4) { s0 += p[i]; s1 += p[i+1]; s2 += p[i+2]; s3 += p[i+3]; }
            for (; i < n / 8; i++) s0 += p[i];
            acc += s0 + s1 + s2 + s3;
        }
        dt = now_s() - t0;
        if ((double)n * reps / dt > br) br = (double)n * reps / dt;
        chk = acc;

        t0 = now_s();
        for (int r = 0; r < reps; r++) memset(a, (int)(r & 0xFF), n);
        dt = now_s() - t0;
        if ((double)n * reps / dt > bw) bw = (double)n * reps / dt;
    }

    printf("%-8s %6u KB  read %6.2f  write %6.2f  copy %6.2f GB/s  (traffic %5.2f, reps %d, chk %08x)\n",
           label, (unsigned)(n >> 10), br / 1e9, bw / 1e9, bc / 1e9, bc * 2.0 / 1e9, reps,
           (unsigned)(chk & 0xFFFFFFFFu));

    free(a);
    free(b);
}

int main(void) {
    printf("host memory bandwidth, best of 3 (copy column = bytes copied; traffic = 2x)\n");
    run(128u << 10, "L2");
    run(2u << 20, "L3");
    run(8u << 20, "DRAM-s");
    run(64u << 20, "DRAM-m");
    run(256u << 20, "DRAM-l");
    run(512u << 20, "DRAM-xl");
    return 0;
}
