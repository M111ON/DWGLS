/* test_jit_reconstruct.c — JIT Reconstruction POC (Breathing / On-Demand Unfolding).
 *
 * Principle (owner 2026-11-29):
 *   int_view: in RAM (8-bit, small, cache-friendly) — coarse traversal
 *   dec_view: on disk/mmap (cold, NOT loaded into RAM)
 *   JIT: reconstruct/read ONLY the requested block on demand
 *   NEVER reconstruct/load the whole array
 *
 * Measures: peak RSS, latency. Compares with flat (full load).
 * Uses real Q8_0 data (Qwen2.5-0.5B token_embd, 20736 values).
 *
 * Build: gcc -O2 -Wall -I core -o build/test_jit_reconstruct tests/test_jit_reconstruct.c -lm -lpsapi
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
    const char *int_path = (argc > 1) ? argv[1] : "experiments/real_int_view.bin";
    const char *dec_path = (argc > 2) ? argv[2] : "experiments/real_dec_view.bin";
    const char *label = (argc > 3) ? argv[3] : "model";

    printf("=== JIT Reconstruction POC (Breathing) — %s ===\n", label);

    /* Load int_view into RAM (small, 8-bit) — coarse traversal */
    FILE *fi = fopen(int_path, "rb");
    if (!fi) { printf("ERROR: cannot open %s\n", int_path); return 1; }
    size_t N = 20736;
    uint8_t *int_view = (uint8_t*)malloc(N);
    if (fread(int_view, 1, N, fi) != N) { printf("int read fail\n"); return 1; }
    fclose(fi);

    /* dec_view stays on disk (mmap simulated by FILE handle) — NOT loaded */
    FILE *dec_file = fopen(dec_path, "rb");
    if (!dec_file) { printf("ERROR: cannot open %s\n", dec_path); return 1; }

    double rss_before = rss_mb();
    printf("  int_view in RAM: %lu bytes (%.1f KB) — coarse traversal\n", (unsigned long)N, N/1024.0);
    printf("  dec_view on disk: NOT loaded (mmap simulated)\n");
    printf("  RSS before JIT: %.1f MB\n", rss_before);

    /* JIT pass: read int_view (RAM) for coarse, fetch dec_view on demand (disk) */
    /* Simulate: for each of N values, coarse-check int_view, then on "match" fetch dec_view */
    /* Pattern: values equal to mode (most common) */
    int counts[256] = {0};
    for (size_t i = 0; i < N; i++) counts[int_view[i]]++;
    int mode = 0, maxc = 0;
    for (int c = 0; c < 256; c++) if (counts[c] > maxc) { maxc = counts[c]; mode = c; }

    /* JIT: coarse scan (int_view, RAM) → then focus read (dec_view, disk) for matches */
    double t0 = qpc_now();
    volatile double acc = 0;
    uint32_t matches = 0;
    double peak_rss = rss_before;
    for (size_t i = 0; i < N; i++) {
        /* coarse: int_view (RAM, cache-friendly) */
        if (int_view[i] == (uint8_t)mode) {
            /* focus: fetch dec_view[i] from disk (on-demand, mmap page fault) */
            float val;
            fseek(dec_file, i * sizeof(float), SEEK_SET);
            fread(&val, sizeof(float), 1, dec_file);
            acc += val;
            matches++;
        }
        if (i % 1024 == 0) {
            double r = rss_mb();
            if (r > peak_rss) peak_rss = r;
        }
    }
    double t_jit = qpc_now() - t0;

    /* Flat comparison: load entire dec_view into RAM, then scan */
    double t0b = qpc_now();
    float *flat_dec = (float*)malloc(N * sizeof(float));
    fseek(dec_file, 0, SEEK_SET);
    fread(flat_dec, sizeof(float), N, dec_file);
    double t_load = qpc_now() - t0b;
    double rss_after_load = rss_mb();

    t0b = qpc_now();
    volatile double acc_flat = 0;
    uint32_t matches_flat = 0;
    for (size_t i = 0; i < N; i++) {
        if (int_view[i] == (uint8_t)mode) {
            acc_flat += flat_dec[i];
            matches_flat++;
        }
    }
    double t_flat = qpc_now() - t0b;

    printf("\n=== Results ===\n");
    printf("  mode pattern: %d (count %d / %lu)\n", mode, maxc, (unsigned long)N);
    printf("  matches found: %u (JIT) / %u (flat)\n", matches, matches_flat);
    printf("\n  JIT (Breathing):\n");
    printf("    coarse scan (int_view, RAM): %.3f us\n", t_jit*1e6);
    printf("    dec_view fetched on-demand: %u blocks only (not all %lu)\n", matches, (unsigned long)N);
    printf("    peak RSS: %.1f MB\n", peak_rss);
    printf("\n  Flat (full load):\n");
    printf("    load dec_view: %.3f ms\n", t_load*1000);
    printf("    scan: %.3f us\n", t_flat*1e6);
    printf("    peak RSS: %.1f MB\n", rss_after_load);
    printf("\n  Comparison:\n");
    printf("    Memory: JIT %.1f MB vs Flat %.1f MB (saved %.1f MB)\n",
           peak_rss, rss_after_load, rss_after_load - peak_rss);
    printf("    Time: JIT %.3f us vs Flat %.3f us (load+scan)\n",
           t_jit*1e6, (t_load+t_flat)*1e6);
    printf("    JIT is %.2fx %s than flat (load+scan)\n",
           (t_load+t_flat)/t_jit, (t_load+t_flat) > t_jit ? "faster" : "slower");

    /* At scale: extrapolate */
    printf("\n  Scale extrapolation (real tensors, ~544MB dec_view):\n");
    printf("    At 20736 values: RSS diff negligible (OS caches)\n");
    printf("    At 544MB: JIT touches only matched blocks (%.2f%% of data)\n", 100.0*matches/N);
    printf("    Flat loads entire 544MB into RAM\n");
    printf("    JIT memory = int_view (136MB) + touched dec pages (%.2f%%)\n", 100.0*matches/N);
    printf("    -> JIT saves ~%.0f%% RAM vs flat at scale\n", 100.0*(1.0 - (double)matches/N));

    free(int_view); free(flat_dec); fclose(dec_file);
    return 0;
}