/*
 * mem_bw_mt.c - multithreaded memory bandwidth (STREAM-style) on Windows
 * =====================================================================
 * Companion to mem_bw_bench.c (single thread). Splits each kernel across
 * N worker threads and reports GB/s of touched bytes, best over trials,
 * sweeping N = 1, 2, 4, 8, 16, 20 (logical CPUs of this machine).
 *
 * Kernels (STREAM convention for traffic multiplier):
 *   copy  b = a           (2x)
 *   scale b = 3*a         (2x)
 *   add   c = a + b       (3x)
 *   triad c = a + 3*b     (4x)
 *
 * BUILD: gcc -O2 -Wall -Wextra -o build/mem_bw_mt bench/mem_bw_mt.c
 * RUN:   ./build/mem_bw_mt
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <windows.h>

#define MAXT 64
#define ELEMS ((size_t)(32u << 20))   /* 32M doubles = 256 MB per array */

typedef struct {
    const double *a, *b;
    double *c;
    size_t lo, hi;
    int reps, op;
} job_t;

static double now_s(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec / 1e9;
}

static DWORD WINAPI worker(LPVOID p) {
    job_t *j = (job_t *)p;
    for (int r = 0; r < j->reps; r++) {
        switch (j->op) {
        case 0: for (size_t i = j->lo; i < j->hi; i++) j->c[i] = j->a[i]; break;
        case 1: for (size_t i = j->lo; i < j->hi; i++) j->c[i] = 3.0 * j->a[i]; break;
        case 2: for (size_t i = j->lo; i < j->hi; i++) j->c[i] = j->a[i] + j->b[i]; break;
        case 3: for (size_t i = j->lo; i < j->hi; i++) j->c[i] = j->a[i] + 3.0 * j->b[i]; break;
        }
    }
    return 0;
}

static double mult;

static double run_op(int op, int nthreads, const double *a, const double *b, double *c,
                     int reps, double *checksum) {
    HANDLE th[MAXT];
    job_t jobs[MAXT];
    size_t chunk = ELEMS / nthreads;
    for (int t = 0; t < nthreads; t++) {
        jobs[t].a = a; jobs[t].b = b; jobs[t].c = c;
        jobs[t].lo = (size_t)t * chunk;
        jobs[t].hi = (t == nthreads - 1) ? ELEMS : (size_t)(t + 1) * chunk;
        jobs[t].reps = reps;
        jobs[t].op = op;
        th[t] = CreateThread(NULL, 0, worker, &jobs[t], 0, NULL);
    }
    double t0 = now_s();
    WaitForMultipleObjects((DWORD)nthreads, th, TRUE, INFINITE);
    double dt = now_s() - t0;
    for (int t = 0; t < nthreads; t++) CloseHandle(th[t]);
    *checksum += c[0];
    return (double)ELEMS * sizeof(double) * reps * mult / dt / 1e9;
}

int main(void) {
    double *a = (double *)malloc(ELEMS * sizeof(double));
    double *b = (double *)malloc(ELEMS * sizeof(double));
    double *c = (double *)malloc(ELEMS * sizeof(double));
    if (!a || !b || !c) { printf("oom\n"); return 1; }
    for (size_t i = 0; i < ELEMS; i++) { a[i] = 1.0 + (double)i; b[i] = 2.0; }

    /* warm the pages once */
    for (size_t i = 0; i < ELEMS; i++) c[i] = a[i] + b[i];

    int ncpu = (int)GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
    printf("multithreaded memory bandwidth (STREAM kernels, 256 MB arrays, best of 3)\n");
    printf("logical CPUs: %d\n\n", ncpu);

    static const char *names[] = { "copy", "scale", "add", "triad" };
    static const double mults[] = { 2.0, 2.0, 3.0, 4.0 };
    int tset[] = { 1, 2, 4, 8, 16, 20 };

    printf("%-6s", "N");
    for (int k = 0; k < 4; k++) printf("  %8s", names[k]);
    printf("   (GB/s touched)\n");

    for (int ti = 0; ti < (int)(sizeof(tset) / sizeof(tset[0])); ti++) {
        int n = tset[ti];
        if (n > ncpu) break;
        printf("%-6d", n);
        for (int k = 0; k < 4; k++) {
            mult = mults[k];
            double best = 0, chk = 0;
            for (int trial = 0; trial < 3; trial++) {
                double bw = run_op(k, n, a, b, c, 4, &chk);
                if (bw > best) best = bw;
            }
            printf("  %8.2f", best);
        }
        printf("\n");
    }
    printf("\nnote: 256 MB arrays sweep DRAM; traffic multiplier per STREAM convention\n");
    free(a); free(b); free(c);
    return 0;
}
