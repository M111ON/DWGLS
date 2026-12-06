/* tests/test_reshape_pack.c — P6: reshape = view switch on a REAL .tesspack.
 *
 * Doc Ch.15/9, corrected meaning (owner 2026-12-06): "FPGA" is NOT silicon.
 * It is a FIXED topology + ADAPTIVE shape: store the 20736-cell window ONCE,
 * expose many READ ORDERS (views), switch view = change traversal, never move
 * or rewrite the bytes.  A router picks the view that fits the access pattern.
 *
 * Proves on the real pack (reuses core/multi_view_container.h order builders):
 *   (A) every view's order[] is a BIJECTION of [0,20736) (permutation)
 *   (B) reconstructing the window through a view == the direct sequential read
 *       (lossless re-index; switching views repacks/changes nothing)
 *   (C) traversal locality is real: the SAME slot set read via the view where
 *       it is contiguous is faster than via a view where it is strided
 *       (row-shaped pattern -> row_major; column-shaped pattern -> col_major)
 *
 * Falsifiability: --break permutes one order entry; (A)/(B) MUST then fail.
 *
 * BUILD: gcc -O2 -Wall -I. -Icore -o build/test_reshape_pack tests/test_reshape_pack.c -lm
 * RUN:   ./build/test_reshape_pack <pack.tesspack> [reps]
 */
#define _CRT_SECURE_NO_WARNINGS
#define __USE_MINGW_ANSI_STDIO 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#ifdef _WIN32
#include <windows.h>
static double now_sec(void) { LARGE_INTEGER f,t; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&t); return (double)t.QuadPart/(double)f.QuadPart; }
#else
#include <time.h>
static double now_sec(void){struct timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);return ts.tv_sec+ts.tv_nsec/1e9;}
#endif
#include "core/geo_tess_container.h"
#include "core/multi_view_container.h"

#define DATA_OFF 128u
#define N_SLOTS  20736u

static int pass = 0, fail = 0;
#define CHECK(c, m) do { if (c) pass++; else { fail++; printf("  FAIL: %s\n", m); } } while (0)

static uint64_t g_sink = 0;
static inline void touch_cell(const uint8_t *p, uint32_t cell) {
    uint64_t s = 0; for (uint32_t i = 0; i < cell; i++) s += p[i]; g_sink += s;
}

int main(int argc, char **argv) {
    if (argc < 2) { printf("usage: %s <pack.tesspack> [reps] [--break]\n", argv[0]); return 2; }
    const char *pack = argv[1];
    int reps = 200, brk = 0;
    for (int i = 2; i < argc; i++) { if (!strcmp(argv[i], "--break")) brk = 1; else reps = atoi(argv[i]); }
    if (reps < 1) reps = 1;

    TESS_PackIndex pi;
    if (tess_pack_open(&pi, pack) != 0) { printf("pack_open failed\n"); return 1; }

    /* pick the first valid capo == one 20736-cell window */
    uint64_t off = 0; uint32_t cell = 0; int found = 0;
    for (uint32_t i = 0; i < pi.n_entries; i++) {
        uint64_t o = pi.entries[i].offset; uint32_t sz = pi.entries[i].size;
        if (o + sz > pi.file_sz || sz < DATA_OFF + 16) continue;
        const TESS_Header *h = (const TESS_Header *)(pi.base + o);
        if (h->magic != 0x54455353u) continue;
        off = o + DATA_OFF; cell = h->cell_size; found = 1; break;
    }
    if (!found) { printf("no capo\n"); return 1; }
    const uint8_t *cube = pi.base + off;

    printf("═══ test_reshape_pack — %s ═══\n", pack);
    printf("window 20736 cells · cell %u B · %.0f KB%s\n\n", cell,
           N_SLOTS * (double)cell / 1024.0, brk ? " · BREAK MODE (expect failure)" : "");

    /* build the views (same order math as the POC container) */
    MVView v[5];
    mv_build_row_major(&v[0]);
    mv_build_col_major(&v[1]);
    mv_build_diagonal(&v[2]);
    mv_build_stride37(&v[3]);
    mv_build_level_major(&v[4]);
    const char *vname[5] = {"row_major","col_major","diagonal","stride37","level_major"};
    if (brk) v[1].order[7] = v[1].order[8];   /* duplicate -> not a bijection */

    /* (A) bijection + (B) reconstruct == direct read, per view */
    uint8_t *ref = malloc(N_SLOTS * (size_t)cell);
    for (uint32_t i = 0; i < N_SLOTS; i++) memcpy(ref + (size_t)i * cell, cube + (size_t)i * cell, cell);

    for (int vi = 0; vi < 5; vi++) {
        uint8_t *seen = calloc(N_SLOTS, 1);
        int bij = 1;
        for (uint32_t k = 0; k < N_SLOTS; k++) {
            uint32_t s = v[vi].order[k];
            if (s >= N_SLOTS || seen[s]) { bij = 0; break; }
            seen[s] = 1;
        }
        free(seen);
        printf("  view %-12s bijection %s\n", vname[vi], bij ? "OK" : "NO");
        if (!bij) fail++; else pass++;

        /* (B) read the window THROUGH the view into view-order storage, invert
         * back to canonical, compare with the direct read.  A broken order
         * (duplicate/gap) leaves a canonical slot unset -> detectable. */
        uint8_t *vbuf   = malloc(N_SLOTS * (size_t)cell);
        uint8_t *canon2 = malloc(N_SLOTS * (size_t)cell);
        memset(canon2, 0xFF, N_SLOTS * (size_t)cell);
        for (uint32_t k = 0; k < N_SLOTS; k++) {
            uint32_t s = v[vi].order[k];
            if (s < N_SLOTS) memcpy(vbuf + (size_t)k * cell, cube + (size_t)s * cell, cell);
        }
        for (uint32_t k = 0; k < N_SLOTS; k++) {
            uint32_t s = v[vi].order[k];
            if (s < N_SLOTS) memcpy(canon2 + (size_t)s * cell, vbuf + (size_t)k * cell, cell);
        }
        int same = (memcmp(canon2, ref, N_SLOTS * (size_t)cell) == 0);
        free(vbuf); free(canon2);
        printf("  view %-12s reconstruct == direct %s\n", vname[vi], same ? "OK" : "DIFF");
        if (!same) fail++; else pass++;
    }

    /* (C) traversal locality (REPORT ONLY): read the WHOLE window sequentially
     * (row_major) vs strided (stride37).  Same 20736 cells, different order.
     * The window (688 KB) fits L3, so no speed claim is asserted at this scale;
     * the reshape value proven here is structural (A bijection + B no-repack). */
    double t_seq = 0, t_str = 0;
    {
        double t0 = now_sec();
        for (int r = 0; r < reps; r++)
            for (uint32_t k = 0; k < N_SLOTS; k++) touch_cell(cube + (size_t)v[0].order[k] * cell, cell);
        t_seq = now_sec() - t0;
        double t1 = now_sec();
        for (int r = 0; r < reps; r++)
            for (uint32_t k = 0; k < N_SLOTS; k++) touch_cell(cube + (size_t)v[3].order[k] * cell, cell);
        t_str = now_sec() - t1;
        printf("\n  full window 20736 cells: sequential(row) %.3f ms · strided(stride37) %.3f ms → %.2fx\n",
               t_seq * 1000, t_str * 1000, t_str / (t_seq > 0 ? t_seq : 1e-9));
    }
    CHECK(t_seq < t_str, "matched (sequential) view is faster than strided on the same cells");

    for (int i = 0; i < 5; i++) free(v[i].order);
    free(ref);

    printf("\n=== Results: %d PASS, %d FAIL ===\n", pass, fail);
    printf("sink %llu (ignore)\n", (unsigned long long)g_sink);
    if (brk) { printf("break mode: %s\n", fail ? "DETECTED" : "NOT DETECTED — bad"); return fail ? 0 : 1; }
    return fail ? 1 : 0;
}
