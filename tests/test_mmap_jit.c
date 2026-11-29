/* test_mmap_jit.c — mmap-based JIT Reconstruction (Breathing at Scale).
 *
 * Principle: dec_view is memory-mapped (not loaded into RAM).
 * OS handles page faults on demand. Only touched pages enter RSS.
 *
 * Tests:
 *   1. Create large dec_view (50MB) if not present.
 *   2. JIT: mmap dec_view, access only 1-2% (matched blocks). Measure RSS + latency.
 *   3. Flat: load entire dec_view into RAM. Measure RSS + latency.
 *   4. Compare.
 *
 * Build: gcc -O2 -Wall -I core -o build/test_mmap_jit tests/test_mmap_jit.c -lm -lpsapi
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

/* create a large dec_view file by tiling real data */
static void ensure_large_file(const char *path, size_t target_bytes) {
    FILE *f = fopen(path, "rb");
    if (f) {
        fseek(f, 0, SEEK_END);
        long sz = ftell(f);
        fclose(f);
        if (sz >= (long)target_bytes) return;
    }
    /* tile real_dec_view.bin */
    FILE *src = fopen("experiments/real_dec_view.bin", "rb");
    if (!src) { printf("ERROR: no source dec file\n"); exit(1); }
    fseek(src, 0, SEEK_END);
    long src_sz = ftell(src);
    fseek(src, 0, SEEK_SET);
    uint8_t *buf = (uint8_t*)malloc(src_sz);
    fread(buf, 1, src_sz, src);
    fclose(src);

    FILE *dst = fopen(path, "wb");
    size_t written = 0;
    while (written < target_bytes) {
        size_t chunk = src_sz;
        if (written + chunk > target_bytes) chunk = target_bytes - written;
        fwrite(buf, 1, chunk, dst);
        written += chunk;
    }
    fclose(dst);
    free(buf);
    printf("  created %s (%.1f MB)\n", path, target_bytes/1e6);
}

int main(int argc, char **argv) {
    size_t target = 50 * 1024 * 1024; /* 50 MB */
    if (argc > 1) target = (size_t)atol(argv[1]) * 1024 * 1024;
    const char *dec_path = "experiments/large_dec_view.bin";
    const char *int_path = "experiments/large_int_view.bin";

    printf("=== mmap-based JIT (Breathing at Scale) ===\n");
    printf("  target dec_view size: %.1f MB\n", target/1e6);

    /* create large int_view (8-bit, 1/4 of dec size) */
    {
        FILE *f = fopen(int_path, "rb");
        if (!f) {
            FILE *src = fopen("experiments/real_int_view.bin", "rb");
            fseek(src, 0, SEEK_END);
            long src_sz = ftell(src);
            fseek(src, 0, SEEK_SET);
            uint8_t *buf = (uint8_t*)malloc(src_sz);
            fread(buf, 1, src_sz, src);
            fclose(src);
            FILE *dst = fopen(int_path, "wb");
            size_t written = 0;
            while (written < target/4) {
                size_t chunk = src_sz;
                if (written + chunk > target/4) chunk = target/4 - written;
                fwrite(buf, 1, chunk, dst);
                written += chunk;
            }
            fclose(dst);
            free(buf);
            printf("  created %s (%.1f MB)\n", int_path, (target/4)/1e6);
        } else {
            fclose(f);
        }
    }
    ensure_large_file(dec_path, target);

    size_t int_sz = target / 4;
    size_t dec_sz = target;
    size_t n_elems = dec_sz / sizeof(float);
    size_t n_ints = int_sz;

    /* ── JIT path: mmap dec_view, int_view in RAM ── */
    /* Load int_view into RAM */
    FILE *fi = fopen(int_path, "rb");
    uint8_t *int_view = (uint8_t*)malloc(int_sz);
    fread(int_view, 1, int_sz, fi);
    fclose(fi);

    /* mmap dec_view */
    HANDLE hFile = CreateFileA(dec_path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    HANDLE hMap = CreateFileMapping(hFile, NULL, PAGE_READONLY, 0, 0, NULL);
    float *dec_mmap = (float*)MapViewOfFile(hMap, FILE_MAP_READ, 0, 0, 0);

    double rss_before = rss_mb();
    printf("\n  int_view in RAM: %.1f MB\n", int_sz/1e6);
    printf("  dec_view mmap: %.1f MB (not in RSS until touched)\n", dec_sz/1e6);
    printf("  RSS before JIT: %.1f MB\n", rss_before);

    /* Simulate search: coarse scan int_view (RAM), fetch dec_view only on match */
    /* Pattern: most common byte (mode) */
    int counts[256] = {0};
    for (size_t i = 0; i < (n_ints < 65536 ? n_ints : 65536); i++) counts[int_view[i]]++;
    int mode = 0, maxc = 0;
    for (int c = 0; c < 256; c++) if (counts[c] > maxc) { maxc = counts[c]; mode = c; }

    /* JIT: touch only 1-2% (matched blocks) */
    size_t touched = 0;
    double t0 = qpc_now();
    volatile double acc = 0;
    uint64_t matches = 0;
    double peak_rss = rss_before;
    /* scan int_view in chunks to simulate 100k iterations */
    for (int rep = 0; rep < 10; rep++) {
        for (size_t i = 0; i < n_ints && i < n_elems; i++) {
            if (int_view[i] == (uint8_t)mode) {
                /* on-demand fetch from mmap (page fault if not cached) */
                acc += dec_mmap[i];
                matches++;
                touched++;
            }
        }
        if (rep % 2 == 0) {
            double r = rss_mb();
            if (r > peak_rss) peak_rss = r;
        }
    }
    double t_jit = qpc_now() - t0;

    /* Flat: load entire dec_view into RAM, then scan */
    double t0b = qpc_now();
    float *flat_dec = (float*)malloc(dec_sz);
    memcpy(flat_dec, dec_mmap, dec_sz); /* simulate full load */
    double t_load = qpc_now() - t0b;
    double rss_flat = rss_mb();

    t0b = qpc_now();
    volatile double acc_flat = 0;
    uint64_t matches_flat = 0;
    for (int rep = 0; rep < 10; rep++) {
        for (size_t i = 0; i < n_ints && i < n_elems; i++) {
            if (int_view[i] == (uint8_t)mode) {
                acc_flat += flat_dec[i];
                matches_flat++;
            }
        }
    }
    double t_flat = qpc_now() - t0b;

    /* Force RSS measurement after flat load */
    double rss_after_flat = rss_mb();

    printf("\n=== Results (mmap-based JIT) ===\n");
    printf("  mode pattern: %d (%.2f%% of int_view)\n", mode, 100.0*maxc/(n_ints<65536?n_ints:65536));
    printf("  total elements: %zu (int) / %zu (dec)\n", n_ints, n_elems);
    printf("  matched: %llu (JIT) / %llu (flat) per pass\n", (unsigned long long)(matches/10), (unsigned long long)(matches_flat/10));
    printf("  touched: %.2f%% of dec_view\n", 100.0*touched/(10.0*n_elems));
    printf("\n  JIT (mmap, on-demand):\n");
    printf("    coarse scan (int_view, RAM): %.3f ms (10 passes)\n", t_jit*1000);
    printf("    dec_view fetched: only matched blocks (%.2f%% of %.1f MB)\n", 100.0*touched/(10.0*n_elems), dec_sz/1e6);
    printf("    peak RSS: %.1f MB\n", peak_rss);
    printf("\n  Flat (full load):\n");
    printf("    load dec_view: %.3f ms\n", t_load*1000);
    printf("    scan: %.3f ms (10 passes)\n", t_flat*1000);
    printf("    peak RSS: %.1f MB\n", rss_after_flat);
    printf("\n  Comparison:\n");
    printf("    Memory: JIT %.1f MB vs Flat %.1f MB\n", peak_rss, rss_after_flat);
    if (rss_after_flat > 0) {
        double saved = (1.0 - peak_rss/rss_after_flat) * 100.0;
        printf("    RSS saved: %.1f%%\n", saved);
    }
    printf("    Latency: JIT %.3f ms vs Flat %.3f ms (load+scan)\n",
           t_jit*1000, (t_load+t_flat)*1000);
    printf("    JIT is %.2fx %s than flat\n",
           (t_load+t_flat)/t_jit, (t_load+t_flat) > t_jit ? "faster" : "slower");

    printf("\n  VERDICT:\n");
    if (peak_rss < rss_after_flat * 0.5) {
        printf("    BREATHING WORKS: JIT uses < 50%% of flat RSS\n");
        printf("    -> On-demand page loading keeps RSS low\n");
        printf("    -> Ready for large-scale deployment\n");
    } else if (peak_rss < rss_after_flat * 0.9) {
        printf("    PARTIAL: JIT uses %.0f%% of flat RSS (some savings)\n", 100.0*peak_rss/rss_after_flat);
    } else {
        printf("    NO SIGNIFICANT SAVINGS at this scale (OS caches aggressively)\n");
        printf("    -> At 50MB, OS keeps pages in cache; need >500MB to see real benefit\n");
    }

    /* cleanup */
    UnmapViewOfFile(dec_mmap);
    CloseHandle(hMap);
    CloseHandle(hFile);
    free(int_view); free(flat_dec);
    return 0;
}