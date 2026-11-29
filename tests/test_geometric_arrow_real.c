/* test_geometric_arrow_real.c — Real Weight Tensor Benchmark (Geometric Arrow).
 *
 * Loads real int/dec data extracted from Qwen2.5-0.5B token_embd.weight (Q8_0).
 * Runs search_coarse + cache-pressure benchmark on real data.
 *
 * Build: gcc -O2 -Wall -I core -o build/test_geometric_arrow_real tests/test_geometric_arrow_real.c -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#include "geometric_arrow.h"

#define CHECK(cond, msg) do { \
    if (cond) { printf("  PASS: %s\n", msg); passes++; } \
    else { printf("  FAIL: %s\n", msg); fails++; } \
} while(0)

static double qpc_now(void) {
    LARGE_INTEGER f, t;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart / (double)f.QuadPart;
}

int main(void) {
    int passes = 0, fails = 0;

    /* Load real data */
    FILE *fi = fopen("experiments/real_int_view.bin", "rb");
    FILE *fd = fopen("experiments/real_dec_view.bin", "rb");
    if (!fi || !fd) {
        printf("ERROR: cannot open real data files (run q40.py first)\n");
        return 1;
    }
    GArrow ga;
    memset(&ga, 0, sizeof(ga));
    ga.n = GA_N;
    ga.int_view = (uint8_t*)malloc(GA_N);
    ga.dec_view = (float*)malloc(GA_N * sizeof(float));
    if (fread(ga.int_view, 1, GA_N, fi) != GA_N) { printf("int read fail\n"); return 1; }
    if (fread(ga.dec_view, sizeof(float), GA_N, fd) != GA_N) { printf("dec read fail\n"); return 1; }
    fclose(fi); fclose(fd);

    /* init views */
    int vi = 0;
    ga_view_row(&ga.views[vi++]);
    ga_view_col(&ga.views[vi++]);
    ga_view_diag(&ga.views[vi++]);
    ga_view_stride(&ga.views[vi++], 37, "stride37");
    ga_view_stride(&ga.views[vi++], 145, "diag_main");
    ga_view_stride(&ga.views[vi++], 143, "diag_anti");
    ga_view_tetrakis_apex(&ga.views[vi++]);
    ga_view_tetrakis_corner(&ga.views[vi++]);
    ga_view_level_major(&ga.views[vi++]);
    ga.nviews = vi;

    printf("=== Real Weight Tensor Benchmark (Qwen2.5-0.5B token_embd) ===\n");
    printf("  N=%u, views=%d\n", ga.n, ga.nviews);

    /* Find most common int value (mode) for a realistic pattern */
    int counts[256] = {0};
    for (uint32_t i = 0; i < GA_N; i++) counts[ga.int_view[i]]++;
    int mode = 0, maxc = 0;
    for (int c = 0; c < 256; c++) if (counts[c] > maxc) { maxc = counts[c]; mode = c; }
    printf("  int_view mode = %d (count %d / %u = %.2f%%)\n", mode, maxc, GA_N, 100.0*maxc/GA_N);
    /* pick a rare pattern too */
    int rare = 0, minc = GA_N;
    for (int c = 0; c < 256; c++) if (counts[c] > 0 && counts[c] < minc) { minc = counts[c]; rare = c; }
    printf("  rare pattern = %d (count %d)\n", rare, minc);

    /* T1: roundtrip all views on real data */
    for (int v = 0; v < ga.nviews; v++) {
        char msg[64];
        snprintf(msg, sizeof(msg), "roundtrip view %d (%s)", v, ga.views[v].name);
        /* roundtrip checks permutation completeness, independent of data values */
        uint8_t *seen = calloc(GA_N, 1);
        int ok = 1;
        for (uint32_t k = 0; k < GA_N; k++) {
            uint32_t slot = ga.views[v].order[k];
            if (slot >= GA_N || seen[slot]) { ok = 0; break; }
            seen[slot] = 1;
        }
        if (ok) for (uint32_t i = 0; i < GA_N; i++) if (!seen[i]) { ok = 0; break; }
        free(seen);
        CHECK(ok, msg);
    }

    /* T2: coarse search for mode pattern (real pattern) */
    uint32_t buf[GA_N];
    for (int v = 0; v < ga.nviews; v++) {
        uint32_t cnt = ga_search_coarse(&ga, v, (uint8_t)mode, buf);
        char msg[64];
        snprintf(msg, sizeof(msg), "coarse search mode=%d via %s: %u matches", mode, ga.views[v].name, cnt);
        printf("  %s\n", msg);
    }

    /* T3: high-bit matching on real data */
    {
        uint32_t c_exact = ga_search_coarse(&ga, 0, (uint8_t)mode, buf);
        uint32_t c_hb4 = ga_search_coarse_highbits(&ga, 0, (uint8_t)mode, 4, buf);
        uint32_t c_hb2 = ga_search_coarse_highbits(&ga, 0, (uint8_t)mode, 2, buf);
        printf("  high-bit (mode=%d): exact=%u, prec=4 -> %u, prec=2 -> %u\n",
               mode, c_exact, c_hb4, c_hb2);
        CHECK(c_hb4 >= c_exact, "high-bit range >= exact");
    }

    /* ── BENCHMARK on real data ──────────────────────────────── */
    printf("\n=== BENCHMARK (real data, measured) ===\n");

    /* B1: coarse scan bandwidth: int_view (8-bit) vs dec_view (32-bit) */
    {
        volatile uint64_t acc_int = 0, acc_float = 0;
        double t0 = qpc_now();
        for (int rep = 0; rep < 100; rep++)
            for (uint32_t i = 0; i < GA_N; i++) acc_int += ga.int_view[i];
        double t_int = qpc_now() - t0;
        t0 = qpc_now();
        for (int rep = 0; rep < 100; rep++)
            for (uint32_t i = 0; i < GA_N; i++) acc_float += (uint64_t)ga.dec_view[i];
        double t_float = qpc_now() - t0;
        printf("  int_view scan (8-bit):  %.3f ms/100it (%.1f MB/s)\n", t_int*1000, (GA_N*100.0)/(t_int*1e6));
        printf("  dec_view scan (32-bit): %.3f ms/100it (%.1f MB/s)\n", t_float*1000, (GA_N*4.0*100.0)/(t_float*1e6));
        printf("  time ratio (float/int): %.2fx\n", t_float / t_int);
        (void)acc_int; (void)acc_float;
    }

    /* B2: cache-pressure (100k x 1024) real data */
    {
        const uint32_t SLICE = 1024;
        double t0 = qpc_now();
        volatile uint64_t acc = 0;
        for (int rep = 0; rep < 100000; rep++)
            for (uint32_t i = 0; i < SLICE; i++) acc += ga.int_view[i];
        double t_soa = qpc_now() - t0;
        t0 = qpc_now();
        volatile double accf = 0;
        for (int rep = 0; rep < 100000; rep++)
            for (uint32_t i = 0; i < SLICE; i++) accf += ga.dec_view[i];
        double t_uni = qpc_now() - t0;
        printf("  cache-pressure (100k x %u): SoA int=%.3f ms, unified float=%.3f ms, ratio=%.2fx\n",
               SLICE, t_soa*1000, t_uni*1000, t_uni/t_soa);
        (void)acc; (void)accf;
    }

    /* B3: strided vs sequential vs high-bit on real data */
    {
        uint8_t pattern = (uint8_t)mode;
        uint32_t buf[GA_N];
        /* strided (diagonal view) */
        double t0 = qpc_now();
        uint32_t c1 = ga_search_coarse(&ga, 2, pattern, buf);
        double t_strided = qpc_now() - t0;
        /* sequential */
        t0 = qpc_now();
        uint32_t c2 = ga_search_coarse_seq(&ga, pattern, buf);
        double t_seq = qpc_now() - t0;
        /* high-bit (prec=4) */
        t0 = qpc_now();
        uint32_t c3 = ga_search_coarse_highbits(&ga, 2, pattern, 4, buf);
        double t_hb = qpc_now() - t0;
        printf("  strided coarse (diag): %u matches, %.3f us\n", c1, t_strided*1e6);
        printf("  sequential coarse:     %u matches, %.3f us\n", c2, t_seq*1e6);
        printf("  high-bit (prec=4):     %u matches, %.3f us\n", c3, t_hb*1e6);
    }

    /* B4: Tetrakis view gain (vs stride-37) */
    printf("\n  --- Tetrakis View Gain ---\n");
    {
        uint8_t pattern = (uint8_t)mode;
        uint32_t buf[GA_N];
        /* stride37 (view 3) */
        double t0 = qpc_now();
        uint32_t c37 = ga_search_coarse(&ga, 3, pattern, buf);
        double t37 = qpc_now() - t0;
        /* tetrakis_apex (view 6) */
        t0 = qpc_now();
        uint32_t cap = ga_search_coarse(&ga, 6, pattern, buf);
        double tap = qpc_now() - t0;
        /* tetrakis_corner (view 7) */
        t0 = qpc_now();
        uint32_t cco = ga_search_coarse(&ga, 7, pattern, buf);
        double tco = qpc_now() - t0;
        printf("  stride37:        %u matches, %.3f us\n", c37, t37*1e6);
        printf("  tetrakis_apex:   %u matches, %.3f us\n", cap, tap*1e6);
        printf("  tetrakis_corner: %u matches, %.3f us\n", cco, tco*1e6);
        printf("  tetrakis_apex vs stride37: %.2fx\n", t37/tap);
        printf("  tetrakis_corner vs stride37: %.2fx\n", t37/tco);
    }

    /* B5: focus read latency on real matched indices */
    {
        uint32_t buf[GA_N];
        uint32_t cnt = ga_search_coarse_seq(&ga, (uint8_t)mode, buf);
        /* focus read all matches */
        double t0 = qpc_now();
        volatile float acc = 0;
        for (uint32_t i = 0; i < cnt; i++) {
            GARecon r = ga_focus_read(&ga, buf[i]);
            acc += r.exact;
        }
        double t_focus = qpc_now() - t0;
        printf("  focus reads: %u matches, %.3f us total (%.4f us/read)\n",
               cnt, t_focus*1e6, cnt ? t_focus*1e6/cnt : 0);
        (void)acc;
    }

    /* cleanup */
    for (int i = 0; i < ga.nviews; i++) free(ga.views[i].order);
    free(ga.int_view); free(ga.dec_view);

    printf("\n=== Results: %d PASS, %d FAIL ===\n", passes, fails);
    return fails > 0 ? 1 : 0;
}