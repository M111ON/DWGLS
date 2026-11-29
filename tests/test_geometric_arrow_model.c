/* test_geometric_arrow_model.c — Generic Model Benchmark (Geometric Arrow).
 *
 * Usage: test_geometric_arrow_model <int_bin> <dec_bin> <label>
 * Loads int/dec data from bin files (20736 bytes + 20736 floats).
 *
 * Build: gcc -O2 -Wall -I core -o build/test_geometric_arrow_model tests/test_geometric_arrow_model.c -lm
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

int main(int argc, char **argv) {
    if (argc < 3) {
        printf("Usage: %s <int_bin> <dec_bin> [label]\n", argv[0]);
        return 1;
    }
    const char *label = (argc >= 4) ? argv[3] : "model";
    int passes = 0, fails = 0;

    FILE *fi = fopen(argv[1], "rb");
    FILE *fd = fopen(argv[2], "rb");
    if (!fi || !fd) { printf("ERROR: cannot open files\n"); return 1; }
    GArrow ga;
    memset(&ga, 0, sizeof(ga));
    ga.n = GA_N;
    ga.int_view = (uint8_t*)malloc(GA_N);
    ga.dec_view = (float*)malloc(GA_N * sizeof(float));
    if (fread(ga.int_view, 1, GA_N, fi) != GA_N) { printf("int read fail\n"); return 1; }
    if (fread(ga.dec_view, sizeof(float), GA_N, fd) != GA_N) { printf("dec read fail\n"); return 1; }
    fclose(fi); fclose(fd);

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

    /* stats */
    int counts[256] = {0};
    for (uint32_t i = 0; i < GA_N; i++) counts[ga.int_view[i]]++;
    int mode = 0, maxc = 0;
    for (int c = 0; c < 256; c++) if (counts[c] > maxc) { maxc = counts[c]; mode = c; }
    int unique = 0;
    for (int c = 0; c < 256; c++) if (counts[c] > 0) unique++;

    printf("=== %s ===\n", label);
    printf("  mode=%d (count %d, %.2f%%), unique=%d\n", mode, maxc, 100.0*maxc/GA_N, unique);

    /* roundtrip all views */
    int all_rt = 1;
    for (int v = 0; v < ga.nviews; v++) {
        uint8_t *seen = calloc(GA_N, 1);
        int ok = 1;
        for (uint32_t k = 0; k < GA_N; k++) {
            uint32_t slot = ga.views[v].order[k];
            if (slot >= GA_N || seen[slot]) { ok = 0; break; }
            seen[slot] = 1;
        }
        if (ok) for (uint32_t i = 0; i < GA_N; i++) if (!seen[i]) { ok = 0; break; }
        free(seen);
        if (!ok) all_rt = 0;
    }
    CHECK(all_rt, "all views roundtrip");

    /* cache-pressure benchmark */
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
    printf("  cache-pressure (100k x %u): SoA=%.3f ms, unified=%.3f ms, ratio=%.2fx\n",
           SLICE, t_soa*1000, t_uni*1000, t_uni/t_soa);
    (void)acc; (void)accf;

    /* strided vs sequential vs tetrakis */
    uint32_t buf[GA_N];
    uint8_t pattern = (uint8_t)mode;
    t0 = qpc_now();
    uint32_t c_strided = ga_search_coarse(&ga, 2, pattern, buf);
    double t_strided = qpc_now() - t0;
    t0 = qpc_now();
    uint32_t c_seq = ga_search_coarse_seq(&ga, pattern, buf);
    double t_seq = qpc_now() - t0;
    t0 = qpc_now();
    uint32_t c_apex = ga_search_coarse(&ga, 6, pattern, buf);
    double t_apex = qpc_now() - t0;
    t0 = qpc_now();
    uint32_t c_corner = ga_search_coarse(&ga, 7, pattern, buf);
    double t_corner = qpc_now() - t0;
    printf("  strided (diag):      %u matches, %.3f us\n", c_strided, t_strided*1e6);
    printf("  sequential:          %u matches, %.3f us\n", c_seq, t_seq*1e6);
    printf("  tetrakis_apex:       %u matches, %.3f us (%.2fx vs stride37)\n", c_apex, t_apex*1e6, 0.0);
    printf("  tetrakis_corner:     %u matches, %.3f us\n", c_corner, t_corner*1e6);

    /* stride37 baseline */
    t0 = qpc_now();
    uint32_t c37 = ga_search_coarse(&ga, 3, pattern, buf);
    double t37 = qpc_now() - t0;
    printf("  stride37 (baseline): %u matches, %.3f us\n", c37, t37*1e6);
    printf("  tetrakis_apex vs stride37: %.2fx\n", t37/t_apex);
    printf("  tetrakis_corner vs stride37: %.2fx\n", t37/t_corner);

    for (int i = 0; i < ga.nviews; i++) free(ga.views[i].order);
    free(ga.int_view); free(ga.dec_view);

    printf("  PASS count: %d\n", passes);
    return 0;
}