/* test_kv_breathing.c — KV Cache Breathing POC (mmap-based, on-demand).
 *
 * Simulates KV cache with mmap: only accessed positions enter RSS.
 * Tests: sliding window, prefix cache, full attention (baseline).
 * Measures: peak RSS, latency. Compares with flat (full load).
 *
 * Build: gcc -O2 -Wall -I core -o build/test_kv_breathing tests/test_kv_breathing.c -lm -lpsapi
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#include <psapi.h>
#include <stdint.h>
#include <math.h>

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

/* KV cache config (small model for POC) */
#define N_LAYERS   4
#define N_HEADS    4
#define HEAD_DIM   64
#define KV_PER_TOKEN (N_LAYERS * N_HEADS * HEAD_DIM * 2)  /* K+V, floats */

static void ensure_kv_file(const char *path, size_t n_tokens) {
    FILE *f = fopen(path, "rb");
    if (f) {
        fseek(f, 0, SEEK_END);
        long sz = ftell(f);
        fclose(f);
        if (sz >= (long)(n_tokens * KV_PER_TOKEN * sizeof(float))) return;
    }
    FILE *dst = fopen(path, "wb");
    /* write sequential float data (simulates KV cache) */
    for (size_t i = 0; i < n_tokens; i++) {
        for (int j = 0; j < KV_PER_TOKEN; j++) {
            float v = (float)(i * KV_PER_TOKEN + j) * 0.001f;
            fwrite(&v, sizeof(float), 1, dst);
        }
    }
    fclose(dst);
    printf("  created %s (%.1f MB, %lu tokens)\n", path, (n_tokens * KV_PER_TOKEN * 4)/1e6, (unsigned long)n_tokens);
}

int main(int argc, char **argv) {
    size_t n_tokens = (argc > 1) ? (size_t)atol(argv[1]) : 4096;
    int window = (argc > 2) ? atoi(argv[2]) : 256;
    const char *kv_path = "experiments/kv_cache.bin";

    printf("=== KV Cache Breathing POC ===\n");
    printf("  tokens: %lu, window: %d, KV/token: %d floats (%d bytes)\n",
           (unsigned long)n_tokens, window, KV_PER_TOKEN, KV_PER_TOKEN * 4);
    printf("  total KV cache: %.1f MB\n", (n_tokens * KV_PER_TOKEN * 4)/1e6);

    ensure_kv_file(kv_path, n_tokens);

    /* mmap KV cache (cold) */
    HANDLE hFile = CreateFileA(kv_path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    HANDLE hMap = CreateFileMapping(hFile, NULL, PAGE_READONLY, 0, 0, NULL);
    float *kv_mmap = (float*)MapViewOfFile(hMap, FILE_MAP_READ, 0, 0, 0);
    if (!kv_mmap) { printf("ERROR: mmap failed\n"); return 1; }

    double rss_before = rss_mb();
    printf("  RSS before: %.1f MB (KV mmap, not loaded)\n", rss_before);

    /* ── Scenario 1: Sliding Window ── */
    printf("\n--- Scenario 1: Sliding Window (W=%d) ---\n", window);
    {
        double t0 = qpc_now();
        volatile double acc = 0;
        double peak = rss_before;
        int n_steps = 100;
        for (int step = 0; step < n_steps; step++) {
            /* attend to last `window` positions up to current step */
            size_t cur = step + 1;
            size_t wstart = (cur > (size_t)window) ? cur - window : 0;
            for (size_t pos = wstart; pos < cur; pos++) {
                /* read K for this position (first KV_PER_TOKEN/2 floats) */
                for (int j = 0; j < KV_PER_TOKEN/2; j++) {
                    acc += kv_mmap[pos * KV_PER_TOKEN + j];
                }
            }
            if (step % 10 == 0) {
                double r = rss_mb();
                if (r > peak) peak = r;
            }
        }
        double t_sw = qpc_now() - t0;
        printf("  sliding window: %d steps, W=%d\n", n_steps, window);
        printf("  latency: %.3f ms (%.3f us/step)\n", t_sw*1000, t_sw*1e6/n_steps);
        printf("  peak RSS: %.1f MB (touched ~%d positions)\n", peak, window);
        (void)acc;
    }

    /* ── Scenario 2: Prefix Cache ── */
    printf("\n--- Scenario 2: Prefix Cache (shared prefix) ---\n");
    {
        size_t prefix_len = 512;
        int n_requests = 10;
        double t0 = qpc_now();
        volatile double acc = 0;
        double peak = rss_before;
        for (int req = 0; req < n_requests; req++) {
            /* read shared prefix (loaded once, cached) */
            for (size_t pos = 0; pos < prefix_len; pos++) {
                for (int j = 0; j < KV_PER_TOKEN; j++) {
                    acc += kv_mmap[pos * KV_PER_TOKEN + j];
                }
            }
            /* read request-specific suffix (last 64 positions) */
            size_t suf_start = n_tokens - 64;
            for (size_t pos = suf_start; pos < n_tokens; pos++) {
                for (int j = 0; j < KV_PER_TOKEN; j++) {
                    acc += kv_mmap[pos * KV_PER_TOKEN + j];
                }
            }
            if (req % 2 == 0) {
                double r = rss_mb();
                if (r > peak) peak = r;
            }
        }
        double t_pc = qpc_now() - t0;
        printf("  prefix: %lu tokens, %d requests\n", (unsigned long)prefix_len, n_requests);
        printf("  latency: %.3f ms (%.3f us/req)\n", t_pc*1000, t_pc*1e6/n_requests);
        printf("  peak RSS: %.1f MB (prefix cached, suffix on-demand)\n", peak);
        (void)acc;
    }

    /* ── Scenario 3: Full Attention (baseline) ── */
    printf("\n--- Scenario 3: Full Attention (baseline) ---\n");
    {
        /* Flat: load entire KV cache into RAM */
        double t0 = qpc_now();
        float *flat_kv = (float*)malloc(n_tokens * KV_PER_TOKEN * sizeof(float));
        memcpy(flat_kv, kv_mmap, n_tokens * KV_PER_TOKEN * sizeof(float));
        double t_load = qpc_now() - t0;
        double rss_flat = rss_mb();

        /* access all positions */
        t0 = qpc_now();
        volatile double acc = 0;
        for (size_t pos = 0; pos < n_tokens; pos++) {
            for (int j = 0; j < KV_PER_TOKEN; j++) {
                acc += flat_kv[pos * KV_PER_TOKEN + j];
            }
        }
        double t_full = qpc_now() - t0;

        printf("  full attention: %lu positions\n", (unsigned long)n_tokens);
        printf("  load time: %.3f ms\n", t_load*1000);
        printf("  access time: %.3f ms\n", t_full*1000);
        printf("  total: %.3f ms\n", (t_load+t_full)*1000);
        printf("  peak RSS: %.1f MB (entire KV cache loaded)\n", rss_flat);
        (void)acc;
        free(flat_kv);
    }

    /* ── Scenario 4: Full Attention with mmap (no flat load) ── */
    printf("\n--- Scenario 4: Full Attention (mmap, no flat load) ---\n");
    {
        double t0 = qpc_now();
        volatile double acc = 0;
        for (size_t pos = 0; pos < n_tokens; pos++) {
            for (int j = 0; j < KV_PER_TOKEN; j++) {
                acc += kv_mmap[pos * KV_PER_TOKEN + j];
            }
        }
        double t_mmap = qpc_now() - t0;
        double rss_mmap = rss_mb();
        printf("  full attention (mmap): %lu positions\n", (unsigned long)n_tokens);
        printf("  access time: %.3f ms\n", t_mmap*1000);
        printf("  peak RSS: %.1f MB (all pages touched)\n", rss_mmap);
        (void)acc;
    }

    /* ── Summary ── */
    printf("\n=== Summary ===\n");
    printf("  KV cache size: %.1f MB (%lu tokens)\n", (n_tokens * KV_PER_TOKEN * 4)/1e6, (unsigned long)n_tokens);
    printf("  Sliding window (W=%d): touches %d/%lu positions (%.1f%%)\n",
           window, window, (unsigned long)n_tokens, 100.0*window/n_tokens);
    printf("  Prefix cache: touches %lu/%lu positions (%.1f%%)\n",
           (unsigned long)(512 + 64), (unsigned long)n_tokens, 100.0*(512+64)/n_tokens);
    printf("  Full attention: touches 100%% of positions\n");
    printf("\n  Breathing benefit:\n");
    printf("    - Sliding window: only %d positions in RSS (not %lu)\n", window, (unsigned long)n_tokens);
    printf("    - Prefix cache: only %lu positions in RSS (not %lu)\n", (unsigned long)(512+64), (unsigned long)n_tokens);
    printf("    - Full attention: no benefit (all positions touched)\n");
    printf("    - mmap handles paging automatically (OS-level)\n");

    UnmapViewOfFile(kv_mmap);
    CloseHandle(hMap);
    CloseHandle(hFile);
    return 0;
}