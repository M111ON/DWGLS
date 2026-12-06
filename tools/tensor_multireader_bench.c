/* tensor_multireader_bench.c — do N readers on one immutable tensor field scale?
 *
 * Document claim under test (Ch.6): "N pointers = N× throughput, lock-free by
 * construction".  Two regimes, and they are NOT the same claim:
 *
 *   --shared OFF (default, "disjoint"): each thread reads a DIFFERENT slice.
 *        Models N independent pointers at N positions.
 *   --shared ON: every thread reads the SAME working set (overlapping).
 *        Models N cores on one HOT shared set that can live in the shared
 *        last-level cache — the multi-core / shared-single-cache case.
 *
 * Measures:
 *   (a) correctness — each thread's sum vs a sequential oracle over the SAME
 *       bounds (race/corruption detector).  Oracle is a serialized run, not a
 *       call to the code under test.
 *   (b) throughput scaling = tput(T)/tput(1).  Linear => >= 0.9*T; flat =>
 *       memory-bandwidth bound (falsifies "N×", leaves "lock-free" intact).
 *
 * Work definition: disjoint => budget bytes/run; shared => T*budget bytes/run
 * (each thread does the whole budget).  GB/s uses the matching total.
 *
 * The field is loaded into RAM once, so this isolates reader scaling from
 * page-fault/disk behaviour (that layer is tess_window_bench, proof P2).
 *
 * RUN:   ./build/tensor_multireader_bench <file> [--mb N] [--shared]
 * BUILD: gcc -O2 -Wall -I. -Icore -o build/tensor_multireader_bench \
 *          tools/tensor_multireader_bench.c -lpthread -lm
 */
#define _CRT_SECURE_NO_WARNINGS
#define __USE_MINGW_ANSI_STDIO 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <pthread.h>

#ifdef _WIN32
#include <windows.h>
static double now_sec(void) {
    LARGE_INTEGER f, t;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart / (double)f.QuadPart;
}
#else
#include <time.h>
static double now_sec(void) {
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}
#endif

static const uint8_t *g_buf;
static uint64_t g_budget;
static int g_nthreads;
static int g_shared;
static int g_reps = 1;   /* repeat the same slice in-place: keeps the working
                            set fixed but lifts tiny runs off the timer floor */
static pthread_barrier_t g_bar;
static uint64_t *g_partial;

static void bounds_of(int t, int T, uint64_t *lo, uint64_t *hi) {
    if (g_shared) { *lo = 0; *hi = g_budget; }
    else {
        *lo = (uint64_t)t       * g_budget / (uint64_t)T;
        *hi = (uint64_t)(t + 1) * g_budget / (uint64_t)T;
    }
}

static uint64_t sum_slice(const uint8_t *b, uint64_t lo, uint64_t hi) {
    uint64_t s = 0;
    for (uint64_t i = lo; i < hi; i += 16) s += b[i];
    return s;
}

static void *worker(void *arg) {
    int tid = (int)(intptr_t)arg;
    uint64_t lo, hi; bounds_of(tid, g_nthreads, &lo, &hi);
    pthread_barrier_wait(&g_bar);          /* all threads start together */
    uint64_t s = 0;
    for (int r = 0; r < g_reps; r++) s += sum_slice(g_buf, lo, hi);
    g_partial[tid] = s;
    return NULL;
}

int main(int argc, char **argv) {
    if (argc < 2) { printf("usage: %s <file> [--mb N] [--shared]\n", argv[0]); return 2; }
    const char *path = argv[1];
    double mb = 256.0;
    for (int i = 2; i < argc; i++) {
        if (!strcmp(argv[i], "--mb") && i + 1 < argc) mb = atof(argv[++i]);
        else if (!strcmp(argv[i], "--reps") && i + 1 < argc) g_reps = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--shared")) g_shared = 1;
        else if (!strcmp(argv[i], "--disjoint")) g_shared = 0;
        if (g_reps < 1) g_reps = 1;
    }

    FILE *f = fopen(path, "rb");
    if (!f) { printf("cannot open %s\n", path); return 1; }
    fseek(f, 0, SEEK_END); uint64_t fsz = (uint64_t)ftell(f); fseek(f, 0, SEEK_SET);
    g_budget = (uint64_t)(mb * 1048576.0);
    if (g_budget == 0 || g_budget > fsz) g_budget = fsz;

    uint8_t *buf = (uint8_t *)malloc((size_t)g_budget);
    if (!buf) { printf("malloc %llu failed\n", (unsigned long long)g_budget); fclose(f); return 1; }
    if (fread(buf, 1, (size_t)g_budget, f) != g_budget) { printf("short read\n"); free(buf); fclose(f); return 1; }
    fclose(f);
    g_buf = buf;

    printf("═══ tensor_multireader_bench [%s] — %s ═══\n", g_shared ? "SHARED" : "disjoint", path);
    printf("file %.1f MB · field in RAM %.1f MB · stride 16 (every page touched)\n",
           fsz / 1048576.0, g_budget / 1048576.0);
    printf("reps %d · work/run = %s; scaling 1.00x = no gain, ~T x = linear\n\n", g_reps,
           g_shared ? "T x budget (each thread reads the whole hot set)" : "budget (partitioned)");

    int T_list[4] = {1, 2, 4, 8};

    printf("  %-3s %10s %12s %12s  %s\n", "T", "sec", "GB/s", "scaling", "correct");
    double base_tput = 0;
    int any_bad = 0;
    for (int k = 0; k < 4; k++) {
        int T = T_list[k];
        g_nthreads = T;
        free(g_partial); g_partial = (uint64_t *)calloc(T, sizeof(uint64_t));
        pthread_barrier_init(&g_bar, NULL, T);
        pthread_t *th = (pthread_t *)malloc(T * sizeof(pthread_t));
        double t0 = now_sec();
        for (int t = 0; t < T; t++) pthread_create(&th[t], NULL, worker, (void *)(intptr_t)t);
        for (int t = 0; t < T; t++) pthread_join(th[t], NULL);
        double dt = now_sec() - t0;
        pthread_barrier_destroy(&g_bar);
        free(th);

        /* oracle per thread: the same strided read, run sequentially over the
         * exact bounds the worker used. */
        int ok = 1;
        for (int t = 0; t < T; t++) {
            uint64_t lo, hi; bounds_of(t, T, &lo, &hi);
            if (g_partial[t] != (uint64_t)g_reps * sum_slice(g_buf, lo, hi)) ok = 0;
        }
        if (!ok) any_bad = 1;

        uint64_t work = (g_shared ? (uint64_t)T * g_budget : g_budget) * (uint64_t)g_reps;
        double gbs = (double)work / 1e9 / (dt > 0 ? dt : 1e-9);
        if (k == 0) base_tput = gbs;
        printf("  %-3d %10.3f %12.2f %11.2fx  %s\n",
               T, dt, gbs, gbs / (base_tput > 0 ? base_tput : 1e-9),
               ok ? "OK" : "MISMATCH");
    }

    printf("\nverdict: correctness %s (oracle match) · scaling is the GB/s ratio (linear ~ T x)\n",
           any_bad ? "FAIL" : "PASS");
    free(g_partial); free(buf);
    return any_bad ? 1 : 0;
}
