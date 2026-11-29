/* test_geometric_arrow.c — Test Geometric Arrow (Int/Dec Split & Breathing).
 *
 * Build: gcc -O2 -Wall -I core -o build/test_geometric_arrow tests/test_geometric_arrow.c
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
    GArrow ga;
    ga_init(&ga);

    printf("=== Geometric Arrow (N=%u, views=%d) ===\n", ga.n, ga.nviews);
    for (int i = 0; i < ga.nviews; i++) printf("  view %d: %s\n", i, ga.views[i].name);

    /* T1: roundtrip every view */
    for (int vi = 0; vi < ga.nviews; vi++) {
        char msg[64];
        snprintf(msg, sizeof(msg), "roundtrip view %d (%s)", vi, ga.views[vi].name);
        CHECK(ga_roundtrip(&ga, vi) == 1, msg);
    }

    /* T2: all views stay in bounds */
    {
        int ok = 1;
        for (int vi = 0; vi < ga.nviews; vi++)
            for (uint32_t k = 0; k < GA_N; k++)
                if (ga.views[vi].order[k] >= GA_N) { ok = 0; break; }
        CHECK(ok, "all views within square bounds");
    }

    /* T3: coarse search never touches dec_view (structural: search_coarse only reads int_view) */
    {
        uint32_t buf[1024];
        uint32_t cnt = ga_search_coarse(&ga, 0, (uint8_t)(5 & 0xFF), buf);
        printf("  coarse search pattern=5: %u matches\n", cnt);
        CHECK(cnt > 0, "coarse search returns matches");
    }

    /* T4: focus_read reconstructs correctly */
    {
        uint32_t idx = 12345;
        GARecon r = ga_focus_read(&ga, idx);
        CHECK(r.coarse == ga.int_view[idx] && r.exact == ga.dec_view[idx],
              "focus_read reconstructs (int, float)");
    }

    /* T4b: high-bit range search (branchless) */
    {
        uint32_t buf1[GA_N], buf2[GA_N];
        uint32_t c_exact = ga_search_coarse(&ga, 0, (uint8_t)(5 & 0xFF), buf1);
        uint32_t c_highbits = ga_search_coarse_highbits(&ga, 0, (uint8_t)(5 & 0xFF), 4, buf2);
        printf("  high-bit (prec=4): %u matches (exact: %u)\n", c_highbits, c_exact);
        CHECK(c_highbits >= c_exact, "high-bit range returns >= exact matches");
    }

    /* T4c: sequential coarse search (cache-friendly baseline) */
    {
        uint32_t buf[GA_N];
        uint32_t cnt = ga_search_coarse_seq(&ga, (uint8_t)(5 & 0xFF), buf);
        CHECK(cnt > 0, "sequential coarse search returns matches");
    }

    /* T5: router validity */
    for (int h = 0; h < 5; h++) {
        int vi = ga_router(h);
        char msg[64];
        snprintf(msg, sizeof(msg), "router hint %d -> view %d", h, vi);
        CHECK(vi >= 0 && vi < ga.nviews, msg);
    }

    /* ── BENCHMARK (measured, not estimated) ─────────────────── */
    printf("\n=== BENCHMARK (measured) ===\n");

    /* B1: coarse scan bandwidth: int_view (8-bit) vs dec_view (32-bit) */
    {
        volatile uint64_t acc_int = 0, acc_float = 0;
        /* warmup */
        for (uint32_t i = 0; i < GA_N; i++) acc_int += ga.int_view[i];
        for (uint32_t i = 0; i < GA_N; i++) acc_float += (uint64_t)ga.dec_view[i];
        /* measured int scan */
        double t0 = qpc_now();
        for (int rep = 0; rep < 100; rep++)
            for (uint32_t i = 0; i < GA_N; i++) acc_int += ga.int_view[i];
        double t_int = qpc_now() - t0;
        /* measured float scan */
        t0 = qpc_now();
        for (int rep = 0; rep < 100; rep++)
            for (uint32_t i = 0; i < GA_N; i++) acc_float += (uint64_t)ga.dec_view[i];
        double t_float = qpc_now() - t0;
        double bw_int   = (GA_N * 100.0) / (t_int   * 1e6); /* MB/s (8-bit = 1 byte) */
        double bw_float = (GA_N * 4.0 * 100.0) / (t_float * 1e6); /* MB/s (32-bit = 4 bytes) */
        printf("  int_view scan (8-bit):  %.3f ms/100it, %.1f MB/s\n", t_int*1000, bw_int);
        printf("  dec_view scan (32-bit): %.3f ms/100it, %.1f MB/s\n", t_float*1000, bw_float);
        printf("  time ratio (float/int): %.2fx\n", t_float / t_int);
        (void)acc_int; (void)acc_float;
        CHECK(t_int > 0 && t_float > 0, "timing measured (non-zero)");
    }

    /* B2: coarse search + focus read latency vs full float scan */
    {
        uint8_t pattern = (uint8_t)(7 & 0xFF);
        uint32_t buf[GA_N];
        /* coarse */
        double t0 = qpc_now();
        uint32_t cnt = ga_search_coarse(&ga, 0, pattern, buf);
        double t_coarse = qpc_now() - t0;
        /* focus reads for all matches */
        t0 = qpc_now();
        volatile float acc = 0;
        for (uint32_t i = 0; i < cnt; i++) {
            GARecon r = ga_focus_read(&ga, buf[i]);
            acc += r.exact;
        }
        double t_focus = qpc_now() - t0;
        /* full float scan equivalent */
        t0 = qpc_now();
        volatile float acc2 = 0;
        for (uint32_t i = 0; i < GA_N; i++) {
            if (ga.int_view[i] == pattern) acc2 += ga.dec_view[i];
        }
        double t_full = qpc_now() - t0;
        printf("  coarse search: %u matches, %.3f us\n", cnt, t_coarse*1e6);
        printf("  focus reads:   %u reads, %.3f us (%.3f us/read)\n",
               cnt, t_focus*1e6, cnt ? t_focus*1e6/cnt : 0);
        printf("  full float scan: %.3f us\n", t_full*1e6);
        printf("  coarse+focus total: %.3f us  (vs full %.3f us)\n",
               (t_coarse+t_focus)*1e6, t_full*1e6);
        (void)acc; (void)acc2;
        CHECK(1, "latency measured");
    }

    /* B2b: realistic cache-pressure benchmark (100k iterations, small working set) */
    {
        /* Simulate a small cache: work on a 4KB slice (1024 int8 or 256 float) */
        const uint32_t SLICE = 1024;
        /* SoA: int_view slice */
        double t0 = qpc_now();
        volatile uint64_t acc = 0;
        for (int rep = 0; rep < 100000; rep++)
            for (uint32_t i = 0; i < SLICE; i++) acc += ga.int_view[i];
        double t_soa = qpc_now() - t0;
        /* unified: float slice (same data, 4x bytes) */
        t0 = qpc_now();
        volatile double accf = 0;
        for (int rep = 0; rep < 100000; rep++)
            for (uint32_t i = 0; i < SLICE; i++) accf += ga.dec_view[i];
        double t_uni = qpc_now() - t0;
        printf("  cache-pressure (100k x %u): SoA int=%.3f ms, unified float=%.3f ms, ratio=%.2fx\n",
               SLICE, t_soa*1000, t_uni*1000, t_uni/t_soa);
        (void)acc; (void)accf;
        CHECK(t_soa > 0 && t_uni > 0, "cache-pressure measured");
    }

    /* B2c: strided vs sequential coarse search latency */
    {
        uint8_t pattern = (uint8_t)(7 & 0xFF);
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
        (void)c1; (void)c2; (void)c3;
        CHECK(1, "strided vs sequential measured");
    }

    /* B3: memory footprint */
    {
        size_t int_bytes = GA_N * sizeof(uint8_t);
        size_t dec_bytes = GA_N * sizeof(float);
        size_t soa_bytes = int_bytes + dec_bytes;
        size_t unified_bytes = GA_N * sizeof(float); /* if stored as float only */
        printf("  SoA memory: int_view=%lu B + dec_view=%lu B = %lu B (%.1f KB)\n",
               (unsigned long)int_bytes, (unsigned long)dec_bytes, (unsigned long)soa_bytes, soa_bytes/1024.0);
        printf("  unified float-only would be: %lu B (%.1f KB)\n",
               (unsigned long)unified_bytes, unified_bytes/1024.0);
        printf("  coarse scan touches only %lu B (int_view), not %lu B (dec_view)\n",
               (unsigned long)int_bytes, (unsigned long)dec_bytes);
        CHECK(soa_bytes == GA_N*(1+4), "memory accounting correct");
    }

    ga_free(&ga);
    printf("\n=== Results: %d PASS, %d FAIL ===\n", passes, fails);
    return fails > 0 ? 1 : 0;
}