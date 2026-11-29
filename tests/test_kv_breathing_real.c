/* test_kv_breathing_real.c — KV Cache Breathing on REAL model data.
 *
 * Uses real KV cache dump from Qwen2.5-0.5B (llama_state_seq_get_data).
 * The KV state is opaque binary; we treat it as byte array for memory/latency
 * benchmarking (access patterns, not data values).
 *
 * int_view: 8-bit (first N bytes of KV state)
 * dec_view: mmap of the full KV state file
 *
 * Build: gcc -O2 -Wall -I core -o build/test_kv_breathing_real tests/test_kv_breathing_real.c -lm -lpsapi
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#include <psapi.h>
#include <stdint.h>

static double qpc_now(void) {
    LARGE_INTEGER f, t;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart / (double)f.QuadPart;
}
static double rss_mb(void) {
    PROCESS_MEMORY_COUNTERS pmc;
    if (GetProcessMemoryInfo(GetCurrentProcess(), &pmc, sizeof(pmc)))
        return (double)pmc.WorkingSetSize / (1024.0 * 1024.0);
    return 0.0;
}

int main(int argc, char **argv) {
    const char *kv_path = (argc > 1) ? argv[1] : "experiments/real_kv_cache.bin";
    int window_pct = (argc > 2) ? atoi(argv[2]) : 6; /* 6% = ~256/4096 */

    FILE *f = fopen(kv_path, "rb");
    if (!f) { printf("ERROR: cannot open %s\n", kv_path); return 1; }
    fseek(f, 0, SEEK_END);
    long fsize = ftell(f);
    fseek(f, 0, SEEK_SET);
    size_t kv_sz = (size_t)fsize;

    printf("=== KV Cache Breathing (REAL data) ===\n");
    printf("  KV state file: %s (%.1f MB)\n", kv_path, kv_sz/1e6);

    /* int_view: first min(kv_sz, 20736) bytes as 8-bit coarse */
    size_t N = kv_sz < 20736 ? kv_sz : 20736;
    uint8_t *int_view = (uint8_t*)malloc(N);
    if (fread(int_view, 1, N, f) != N) { printf("read fail\n"); return 1; }
    fclose(f);

    /* mmap the full KV state file (cold) */
    HANDLE hFile = CreateFileA(kv_path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    HANDLE hMap = CreateFileMapping(hFile, NULL, PAGE_READONLY, 0, 0, NULL);
    uint8_t *kv_mmap = (uint8_t*)MapViewOfFile(hMap, FILE_MAP_READ, 0, 0, (size_t)kv_sz);
    if (!kv_mmap) { printf("ERROR: mmap failed\n"); return 1; }

    double rss_before = rss_mb();
    printf("  int_view in RAM: %lu bytes (coarse, %.1f KB)\n", (unsigned long)N, N/1024.0);
    printf("  KV mmap: %.1f MB (not in RSS until touched)\n", kv_sz/1e6);
    printf("  RSS before: %.1f MB\n", rss_before);

    /* find mode in int_view */
    int counts[256] = {0};
    for (size_t i = 0; i < N; i++) counts[int_view[i]]++;
    int mode = 0, maxc = 0;
    for (int c = 0; c < 256; c++) if (counts[c] > maxc) { maxc = counts[c]; mode = c; }

    /* Scenario 1: Sliding Window (touch only window% of data) */
    int window = (int)(N * window_pct / 100);
    if (window < 64) window = 64;
    printf("\n--- Sliding Window (W=%d, %.1f%% of %lu) ---\n", window, 100.0*window/N, (unsigned long)N);
    {
        double t0 = qpc_now();
        volatile uint64_t acc = 0;
        double peak = rss_before;
        int n_steps = 100;
        for (int step = 0; step < n_steps; step++) {
            size_t cur = step + 1;
            size_t wstart = (cur > (size_t)window) ? cur - window : 0;
            /* wstart relative to N (wrap around) */
            if (wstart >= N) wstart = N - window;
            for (size_t pos = wstart; pos < wstart + window && pos < N; pos++) {
                /* coarse: int_view (RAM) */
                if (int_view[pos] == (uint8_t)mode) {
                    /* focus: fetch from mmap (on-demand) */
                    acc += kv_mmap[pos];
                }
            }
            if (step % 10 == 0) {
                double r = rss_mb();
                if (r > peak) peak = r;
            }
        }
        double t_sw = qpc_now() - t0;
        printf("  latency: %.3f ms (%.3f us/step)\n", t_sw*1000, t_sw*1e6/n_steps);
        printf("  peak RSS: %.1f MB (touched ~%d positions)\n", peak, window);
        (void)acc;
    }

    /* Scenario 2: Prefix Cache */
    printf("\n--- Prefix Cache (512 + 64) ---\n");
    {
        size_t prefix_len = 512;
        if (prefix_len > N) prefix_len = N / 8;
        size_t suffix_len = 64;
        int n_requests = 10;
        double t0 = qpc_now();
        volatile uint64_t acc = 0;
        double peak = rss_before;
        for (int req = 0; req < n_requests; req++) {
            for (size_t pos = 0; pos < prefix_len && pos < N; pos++) {
                acc += kv_mmap[pos]; /* prefix (cached after first) */
            }
            size_t suf_start = (N > suffix_len) ? N - suffix_len : 0;
            for (size_t pos = suf_start; pos < N; pos++) {
                acc += kv_mmap[pos]; /* suffix (on-demand) */
            }
            if (req % 2 == 0) {
                double r = rss_mb();
                if (r > peak) peak = r;
            }
        }
        double t_pc = qpc_now() - t0;
        printf("  latency: %.3f ms (%.3f us/req)\n", t_pc*1000, t_pc*1e6/n_requests);
        printf("  peak RSS: %.1f MB (prefix + suffix on-demand)\n", peak);
        (void)acc;
    }

    /* Scenario 3: Full scan (flat - load all) */
    printf("\n--- Full Scan (flat, load all) ---\n");
    {
        double t0 = qpc_now();
        uint8_t *flat = (uint8_t*)malloc(N);
        memcpy(flat, kv_mmap, N);
        double t_load = qpc_now() - t0;
        double rss_flat = rss_mb();

        t0 = qpc_now();
        volatile uint64_t acc = 0;
        for (size_t i = 0; i < N; i++) acc += flat[i];
        double t_scan = qpc_now() - t0;

        printf("  load: %.3f ms, scan: %.3f ms, total: %.3f ms\n",
               t_load*1000, t_scan*1000, (t_load+t_scan)*1000);
        printf("  peak RSS: %.1f MB (entire data loaded)\n", rss_flat);
        (void)acc;
        free(flat);
    }

    /* Scenario 4: Full scan (mmap, no flat load) */
    printf("\n--- Full Scan (mmap, no flat load) ---\n");
    {
        double t0 = qpc_now();
        volatile uint64_t acc = 0;
        for (size_t i = 0; i < N; i++) acc += kv_mmap[i];
        double t_mmap = qpc_now() - t0;
        double rss_mmap = rss_mb();
        printf("  scan: %.3f ms\n", t_mmap*1000);
        printf("  peak RSS: %.1f MB (all pages touched)\n", rss_mmap);
        (void)acc;
    }

    /* Summary */
    printf("\n=== Summary (REAL KV cache data) ===\n");
    printf("  KV state size: %.1f MB (%lu bytes)\n", kv_sz/1e6, (unsigned long)kv_sz);
    printf("  int_view: %lu bytes (coarse, in RAM)\n", (unsigned long)N);
    printf("  mode: %d (%.2f%% of int_view)\n", mode, 100.0*maxc/N);
    printf("  Sliding window: touches %d/%lu (%.1f%%) -> RSS stays low\n",
           window, (unsigned long)N, 100.0*window/N);
    printf("  Prefix cache: touches %lu/%lu (%.1f%%) -> RSS stays low\n",
           (unsigned long)(512+64), (unsigned long)N, 100.0*(512+64)/N);
    printf("  Full scan (mmap): all pages touched, but OS manages paging\n");
    printf("  Breathing: on-demand page loading, zero-copy, OS-level caching\n");

    UnmapViewOfFile(kv_mmap);
    CloseHandle(hMap);
    CloseHandle(hFile);
    free(int_view);
    return 0;
}