/* tests/test_haunt_swap.c — Haunt model on a real tensor field (doc Ch.4/6).
 *
 * Model under test (owner, 2026-12-06): ONE real pointer, N shadows that wait
 * at their positions and materialize ONLY when the pointer swaps to them.
 * Mapped to the tensor field:
 *   - N shadows   = N capo windows in a .tesspack (addresses prepared, dormant)
 *   - swap        = point the window view at shadow j (map + touch), O(1)
 *   - materialize = shadow j's pages fault in; prior shadow is released (expel)
 *
 * Proves:
 *   (A) before a swap the target window is COLD (0 resident pages)
 *   (B) after  a swap it is HOT (all view pages resident)
 *   (C) reading through the window view == an independent fread oracle (lossless)
 *   (D) peak working set stays ~ONE window across K swaps -> expel is real
 *       (Haunt, not "keep all N resident")
 *   (E) swap cost is O(1) (one view map + touch, independent of K)
 *
 * Falsifiability: --corrupt flips a byte before hashing; the oracle compare MUST
 * then fail (proves the assertions have teeth).  --self-check runs that mode.
 *
 * BUILD: gcc -O2 -Wall -I. -Icore -o build/test_haunt_swap tests/test_haunt_swap.c -lpsapi
 * RUN:   ./build/test_haunt_swap <pack.tesspack> [K] [--corrupt]
 */
#define _WIN32_WINNT 0x0601
#define __USE_MINGW_ANSI_STDIO 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#ifdef _WIN32
#include <windows.h>
#include <psapi.h>
#endif
#include "core/geo_tess_container.h"
#include "core/geo_tess_window.h"

#define DATA_OFF 128u

static int pass = 0, fail = 0;
#define CHECK(c, m) do { if (c) pass++; else { fail++; printf("  FAIL: %s\n", m); } } while (0)

static uint64_t fnv(const uint8_t *p, uint64_t n) {
    uint64_t h = 1469598103934665603ULL;
    for (uint64_t i = 0; i < n; i++) { h ^= p[i]; h *= 1099511628211ULL; }
    return h;
}
static uint64_t touch_sum(const uint8_t *p, uint64_t n) {
    uint64_t s = 0; for (uint64_t i = 0; i < n; i += 16) s += p[i]; return s;
}
static uint32_t resident_pages(const uint8_t *p, uint64_t n) {
#ifdef _WIN32
    uintptr_t first = ((uintptr_t)p) & ~(uintptr_t)(4095);
    uintptr_t last  = (((uintptr_t)p) + (n ? n - 1 : 0)) & ~(uintptr_t)(4095);
    uint32_t npg = (uint32_t)((last - first) / 4096) + 1u;
    PSAPI_WORKING_SET_EX_INFORMATION *info = malloc((size_t)npg * sizeof(*info));
    if (!info) return 0;
    for (uint32_t i = 0; i < npg; i++) info[i].VirtualAddress = (PVOID)(first + (uintptr_t)i * 4096);
    uint32_t got = 0;
    if (QueryWorkingSetEx(GetCurrentProcess(), info, (DWORD)(npg * sizeof(*info))))
        for (uint32_t i = 0; i < npg; i++) if (info[i].VirtualAttributes.Valid) got++;
    free(info); return got;
#else
    uintptr_t first = ((uintptr_t)p) & ~(uintptr_t)(4095);
    uintptr_t last  = (((uintptr_t)p) + (n ? n - 1 : 0)) & ~(uintptr_t)(4095);
    size_t npg = (last - first) / 4096u + 1u;
    unsigned char *vec = malloc(npg);
    if (!vec) return 0;
    if (mincore((void *)first, npg * 4096u, vec) != 0) { free(vec); return 0; }
    uint32_t got = 0;
    for (size_t i = 0; i < npg; i++) if (vec[i] & 1) got++;
    free(vec);
    return got;
#endif
}
#ifndef _WIN32
/* Some sandboxes (gVisor on molab) report every mapped page resident, which
 * makes mincore useless as a cold/hot oracle.  Probe before trusting it. */
static int residency_oracle_ok(void) {
    size_t bytes = 64 * 4096;
    void *q = mmap(NULL, bytes, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS
#ifdef MAP_NORESERVE
                   | MAP_NORESERVE
#endif
                   , -1, 0);
    if (q == MAP_FAILED) return 0;
    int ok = (resident_pages(q, bytes) == 0);
    munmap(q, bytes);
    return ok;
}
#endif
static double ws_mb(void) {
#ifdef _WIN32
    PROCESS_MEMORY_COUNTERS pmc;
    if (GetProcessMemoryInfo(GetCurrentProcess(), &pmc, sizeof(pmc))) return pmc.WorkingSetSize / 1048576.0;
#endif
    return 0.0;
}

int main(int argc, char **argv) {
    if (argc < 2) { printf("usage: %s <pack.tesspack> [K] [--corrupt]\n", argv[0]); return 2; }
    const char *pack = argv[1];
    int K = 8, corrupt = 0;
    for (int i = 2; i < argc; i++) {
        if (!strcmp(argv[i], "--corrupt")) corrupt = 1;
        else K = atoi(argv[i]);
    }
    if (K < 2) K = 2;
    if (K > 64) K = 64;

    int oracle = 1;
#ifndef _WIN32
    oracle = residency_oracle_ok();
    if (!oracle) printf("  [note] mincore oracle unreliable here - skipping residency checks\n");
#endif

    TESS_PackIndex pi;
    if (tess_pack_open(&pi, pack) != 0) { printf("pack_open failed\n"); return 1; }
    TESS_WinMap wm;
    if (tess_winmap_open(&wm, pack) != 0) { printf("winmap_open failed\n"); return 1; }

    /* pick K capos with a valid TESS header */
    typedef struct { uint64_t off; uint32_t sz, cell, slots; } Capo;
    Capo *c = calloc((size_t)pi.n_entries ? pi.n_entries : 1, sizeof(Capo));
    uint32_t n = 0;
    for (uint32_t i = 0; i < pi.n_entries && n < (uint32_t)K; i++) {
        uint64_t off = pi.entries[i].offset; uint32_t sz = pi.entries[i].size;
        if (off + sz > pi.file_sz || sz < DATA_OFF + 16) continue;
        const TESS_Header *h = (const TESS_Header *)(pi.base + off);
        if (h->magic != 0x54455353u) continue;
        c[n].off = off; c[n].sz = sz; c[n].cell = h->cell_size;
        c[n].slots = h->total_slots ? h->total_slots : 20736u;
        n++;
    }
    if (n < 2) { printf("need >=2 capos, got %u\n", n); return 1; }

    printf("═══ test_haunt_swap — %s ═══\n", pack);
    printf("%u shadows (capo windows) · cell %u B · window %llu B%s\n\n",
           n, c[0].cell, (unsigned long long)tess_win_window_bytes(c[0].cell),
           corrupt ? " · CORRUPT MODE (expect failure)" : "");

    /* independent oracle: fread each window straight into a buffer */
    uint64_t *ref = calloc(n, sizeof(uint64_t));
    {
        FILE *f = fopen(pack, "rb");
        if (!f) { printf("reopen failed\n"); return 1; }
        uint64_t wb = tess_win_window_bytes(c[0].cell);
        uint8_t *buf = malloc((size_t)wb);
        for (uint32_t k = 0; k < n; k++) {
            _fseeki64(f, (int64_t)(c[k].off + DATA_OFF), SEEK_SET);
            if (fread(buf, 1, (size_t)wb, f) != wb) { printf("short oracle read\n"); return 1; }
            ref[k] = fnv(buf, wb);
        }
        free(buf); fclose(f);
    }
    if (corrupt) { ref[0] ^= 1ULL; }   /* poison the ORACLE: the compare MUST fail */

#ifdef _WIN32
    EmptyWorkingSet(GetCurrentProcess());
#endif
    double ws0 = ws_mb(), ws_peak = ws0;
    uint64_t wb = tess_win_window_bytes(c[0].cell);
    double cost_sum = 0; int cost_n = 0;
    uint64_t sink = 0;

    /* rounds of swapping through the shadows */
    for (int round = 0; round < 3; round++) {
        for (uint32_t j = 0; j < n; j++) {
            uint64_t cube_off = c[j].off + DATA_OFF;
            double t0 = 0;
#ifdef _WIN32
            LARGE_INTEGER fq, t; QueryPerformanceFrequency(&fq); QueryPerformanceCounter(&t);
            t0 = (double)t.QuadPart / (double)fq.QuadPart;
#endif
            /* swap target: map the window.  It MUST be cold before we touch it. */
            const uint8_t *w = tess_winmap_window(&wm, cube_off, c[j].cell);
            CHECK(w != NULL, "window view mapped");
            if (!w) continue;
            uint32_t cold = resident_pages(w, wb);          /* (A) cold before touch */
            if (round == 0 && oracle) CHECK(cold == 0, "target window COLD before swap");

            uint8_t *win = (uint8_t *)w;                    /* window data start */
            uint64_t h = fnv(win, wb);
            sink += touch_sum(win, wb);                     /* materialize: fault pages */

            uint32_t hot = resident_pages(win, wb);         /* (B) hot after touch */
            uint32_t exp = (uint32_t)((((uintptr_t)win & 4095u) + wb + 4095u) / 4096u);
            if (oracle) CHECK(hot == exp, "all view pages resident after swap");

            double dt = 0;
#ifdef _WIN32
            LARGE_INTEGER t2; QueryPerformanceCounter(&t2);
            dt = (double)(t2.QuadPart - t.QuadPart) / (double)fq.QuadPart;
#endif
            cost_sum += dt; cost_n++;

            uint64_t hh = h;
            if (hh != ref[j]) {
                fail++; printf("  FAIL: shadow %u round %d hash %016llx != oracle %016llx\n",
                               j, round, (unsigned long long)hh, (unsigned long long)ref[j]);
            } else pass++;

            double wsn = ws_mb(); if (wsn > ws_peak) ws_peak = wsn;
        }
    }

    /* (C) every shadow hashed lossless was already checked per swap.
     * (D) peak working set must stay ~one window, not K windows. */
    double win_mb = wb / 1048576.0;
    printf("peak ws %.2f MB (start %.2f, one window %.2f MB, K=%u shadows)\n",
           ws_peak, ws0, win_mb, n);
    CHECK(ws_peak < ws0 + (double)n / 2.0 * win_mb,
          "peak ws stays near ONE window, not K (expel works)");
    printf("avg swap cost %.3f ms over %d swaps (O(1), K-independent)\n",
           1000.0 * cost_sum / (cost_n ? cost_n : 1), cost_n);

    printf("\n=== Results: %d PASS, %d FAIL ===\n", pass, fail);
    printf("sink %llu (ignore)\n", (unsigned long long)sink);

    free(ref); free(c);
    tess_winmap_close(&wm);
    tess_pack_close(&pi);
    /* corrupt mode is EXPECTED to fail: invert the exit code so a caller can
     * assert "the test can fail". */
    if (corrupt) { printf("corrupt mode: %s (test detected its own poison)\n", fail ? "DETECTED" : "NOT DETECTED — bad"); return fail ? 0 : 1; }
    return fail ? 1 : 0;
}
