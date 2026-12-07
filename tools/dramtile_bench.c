/*
 * dramtile_bench.c — DRamTile store performance benchmark
 * ═══════════════════════════════════════════════════════
 * Measures core DramTile operations on both Windows (MinGW) and
 * Linux (WSL/gcc) so the two can be compared side by side.
 *
 * Workloads:
 *   A  anonymous store : init / put / get / free  (RAM-backed)
 *   B  twin-file store : init / put / sync / reopen / get  (mmap file)
 *   C  cold region     : init / alloc  (bonded spill area)
 *   D  KV put          : dt_put_kv throughput
 *
 * Build:
 *   Windows: gcc -O2 -Icore -Icore/infra tools/dramtile_bench.c core/dramtile_store.c -o build/dramtile_bench.exe -lm -lws2_32
 *   Linux  : gcc -O2 -Icore -Icore/infra tools/dramtile_bench.c core/dramtile_store.c -o build/dramtile_bench -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#include "dramtile_store.h"

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
static double now_ms(void) {
    LARGE_INTEGER f, c;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&c);
    return (double)c.QuadPart * 1000.0 / (double)f.QuadPart;
}
#else
#include <time.h>
static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}
#endif

#define NENTRIES   384
#define ENTRY_SZ   (4u * 1024u)          /* 4 KB each -> ~16 MB logical */
#define CAP_BYTES  (64ul << 20)          /* 64 MB anonymous store */
char g_twin_file[DT_MAX_PATH] = "build/dramtile_bench.twin";
#define TWIN_BYTES (64ul << 20)

static uint8_t *payloads[NENTRIES];
static char     names[NENTRIES][32];

static void gen_workload(void) {
    /* collect NENTRIES names whose dt_name_to_addr are all distinct,
       so the store's linear probe never collapses entries. */
    uint32_t seen[1 << 16];
    int nseen = 0;
    int i = 0, cand = 0;
    while (i < NENTRIES && cand < 100000) {
        char tmp[32];
        snprintf(tmp, sizeof(tmp), "entry%d", cand);
        uint32_t a = dt_name_to_addr(tmp);
        int dup = 0;
        for (int j = 0; j < nseen; j++) if (seen[j] == a) { dup = 1; break; }
        if (!dup) {
            seen[nseen++] = a;
            snprintf(names[i], sizeof(names[i]), "entry%d", cand);
            payloads[i] = (uint8_t*)malloc(ENTRY_SZ);
            uint8_t *p = payloads[i];
            uint32_t kx = (uint32_t)(i * 2654435761u);
            for (size_t j = 0; j < ENTRY_SZ; j++)
                p[j] = (uint8_t)((j * 2654435761u) >> 24) ^ (uint8_t)kx;
            i++;
        }
        cand++;
    }
    /* pad if needed (shouldn't happen) */
    while (i < NENTRIES) {
        snprintf(names[i], sizeof(names[i]), "entry%d", cand);
        payloads[i] = (uint8_t*)malloc(ENTRY_SZ);
        memset(payloads[i], 0, ENTRY_SZ);
        i++; cand++;
    }
}

static void bench_anon(void) {
    DRamTileStore store;
    memset(&store, 0, sizeof(store));
    double t0 = now_ms();
    int rc = dt_store_init(&store, CAP_BYTES);
    double init_ms = now_ms() - t0;
    if (rc != 0) { printf("  anon init FAILED\n"); return; }

    /* put */
    t0 = now_ms();
    int put_ok = 0, put_fail = 0;
    for (int i = 0; i < NENTRIES; i++) {
        if (dt_put(&store, names[i], payloads[i], ENTRY_SZ)) put_ok++;
        else put_fail++;
    }
    double put_ms = now_ms() - t0;

    /* get + verify */
    t0 = now_ms();
    int bad = 0;
    for (int i = 0; i < NENTRIES; i++) {
        uint8_t *p = dt_get(&store, names[i]);
        if (!p || memcmp(p, payloads[i], ENTRY_SZ) != 0) bad++;
    }
    double get_ms = now_ms() - t0;

    /* free all */
    t0 = now_ms();
    for (int i = 0; i < NENTRIES; i++) dt_free(&store, names[i]);
    double free_ms = now_ms() - t0;

    size_t total = (size_t)NENTRIES * ENTRY_SZ;
    printf("  A anon  put_ok=%d put_fail=%d  init=%.2f ms  put=%.2f ms (%.2f GB/s, %.0f ns/op)  get=%.2f ms (%.2f GB/s, %.0f ns/op)  free=%.2f ms  verify_bad=%d  locked=%u\n",
           put_ok, put_fail, init_ms, put_ms, (double)total/1e9/(put_ms/1000.0), put_ms*1e6/NENTRIES,
           get_ms, (double)total/1e9/(get_ms/1000.0), get_ms*1e6/NENTRIES,
           free_ms, bad, store.locked);

    dt_store_destroy(&store);
}

static void bench_twin(void) {
    remove(g_twin_file);
    DRamTileStore store;
    memset(&store, 0, sizeof(store));
    double t0 = now_ms();
    int rc = dt_store_init_twin(&store, g_twin_file, TWIN_BYTES);
    double init_ms = now_ms() - t0;
    if (rc != 0) { printf("  twin init FAILED\n"); return; }

    t0 = now_ms();
    int put_ok = 0, put_fail = 0;
    for (int i = 0; i < NENTRIES; i++) {
        if (dt_put(&store, names[i], payloads[i], ENTRY_SZ)) put_ok++;
        else put_fail++;
    }
    double put_ms = now_ms() - t0;

    t0 = now_ms();
    int sync_rc = dt_store_sync(&store, 0);
    double sync_ms = now_ms() - t0;

    t0 = now_ms();
    dt_store_save_dir(&store);
    double savedir_ms = now_ms() - t0;

    dt_store_destroy_twin(&store);

    /* reopen */
    DRamTileStore store2;
    memset(&store2, 0, sizeof(store2));
    t0 = now_ms();
    rc = dt_store_init_twin(&store2, g_twin_file, TWIN_BYTES);
    double reopen_ms = now_ms() - t0;
    if (rc != 0) { printf("  twin reopen FAILED\n"); return; }
    dt_store_load_dir(&store2);

    t0 = now_ms();
    int bad = 0;
    for (int i = 0; i < NENTRIES; i++) {
        uint8_t *p = dt_get(&store2, names[i]);
        if (!p || memcmp(p, payloads[i], ENTRY_SZ) != 0) bad++;
    }
    double get_ms = now_ms() - t0;

    size_t total = (size_t)NENTRIES * ENTRY_SZ;
    printf("  B twin  put_ok=%d put_fail=%d  init=%.2f ms  put=%.2f ms (%.2f GB/s)  sync=%.2f ms  save_dir=%.2f ms  reopen=%.2f ms  get=%.2f ms (%.2f GB/s)  verify_bad=%d  sync_rc=%d\n",
           put_ok, put_fail, init_ms, put_ms, (double)total/1e9/(put_ms/1000.0), sync_ms, savedir_ms,
           reopen_ms, get_ms, (double)total/1e9/(get_ms/1000.0), bad, sync_rc);

    dt_store_destroy_twin(&store2);
    remove(g_twin_file);
}

static void bench_cold(void) {
    DRamTileStore store;
    memset(&store, 0, sizeof(store));
    /* need a base store for cold to attach; init anonymous minimal */
    dt_store_init(&store, 1 << 20);
    double t0 = now_ms();
    int rc = dt_store_init_cold(&store, (size_t)(256ul << 20));
    double init_ms = now_ms() - t0;
    if (rc != 0) { printf("  cold init FAILED\n"); dt_store_destroy(&store); return; }

    t0 = now_ms();
    int fails = 0;
    for (int i = 0; i < NENTRIES; i++) {
        uint8_t *p = dt_cold_alloc(&store, ENTRY_SZ);
        if (!p) { fails++; continue; }
        memcpy(p, payloads[i], ENTRY_SZ);
    }
    double alloc_ms = now_ms() - t0;

    printf("  C cold  init=%.2f ms  alloc %d x %uB = %.2f ms (%.0f ns/op)  fails=%d  capacity=%.0f MB used=%.0f MB locked=%u\n",
           init_ms, NENTRIES, ENTRY_SZ, alloc_ms, alloc_ms*1e6/NENTRIES, fails,
           (double)store.cold_capacity/1e6, (double)store.cold_used/1e6, store.locked);

    dt_store_destroy(&store);
}

static void bench_kvput(void) {
    DRamTileStore store;
    memset(&store, 0, sizeof(store));
    dt_store_init(&store, CAP_BYTES);
    /* kv region */
    store.kv_base = (uint8_t*)malloc((size_t)(16ul << 20));
    store.kv_capacity = (size_t)(16ul << 20);
    store.kv_used = 0;

    double t0 = now_ms();
    int bad = 0;
    for (int i = 0; i < NENTRIES; i++) {
        if (!dt_put_kv(&store, names[i], payloads[i], ENTRY_SZ)) bad++;
    }
    double put_ms = now_ms() - t0;

    size_t total = (size_t)NENTRIES * ENTRY_SZ;
    printf("  D kvput put=%d/%d  %.2f ms (%.2f GB/s, %.0f ns/op)  fails=%d\n",
           NENTRIES - bad, NENTRIES, put_ms, (double)total/1e9/(put_ms/1000.0),
           put_ms*1e6/NENTRIES, bad);

    free(store.kv_base);
    dt_store_destroy(&store);
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    const char *twin_path = (argc > 1) ? argv[1] : "build/dramtile_bench.twin";
    snprintf(g_twin_file, sizeof(g_twin_file), "%s", twin_path);
    gen_workload();

    printf("DRamTile bench — %d entries x %u B = %.2f MB logical  twin=%s\n", NENTRIES, ENTRY_SZ,
           (double)NENTRIES * ENTRY_SZ / 1e6, g_twin_file);
#ifdef _WIN32
    printf("platform: Windows (MinGW)\n");
#else
    printf("platform: Linux\n");
#endif

    bench_anon();
    bench_twin();
    bench_cold();
    bench_kvput();

    for (int i = 0; i < NENTRIES; i++) free(payloads[i]);
    return 0;
}
