/*
 * fs_bench_mdim.c — GeoFS MDIM as a filesystem: throughput vs NTFS
 * ═══════════════════════════════════════════════════════════════════
 * Measures the real cost of using the MDIM volume as a filesystem:
 *   A  write/read N small files   (in-memory volume)
 *   B  write/read the same bytes  (NTFS baseline, same directory)
 *   C  name lookup latency        (linear stride probe, no hash)
 *   D  fill volume               (how many files fit, probe depth)
 *   E  durability modes          (mmap flush vs full 1.3 MB save per op)
 *   F  space overhead            (blocks used × 64 / payload bytes)
 *
 * BUILD: gcc -O2 -Wall -Wextra -I. -Iinclude -Icore -Icore/infra -no-pie
 *            -o build/fs_bench_mdim bench/fs_bench_mdim.c -lm -lws2_32
 * RUN:   ./build/fs_bench_mdim [n_files] [file_bytes]
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "geofs_mdim.h"

static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1e6;
}

static uint32_t rng_state = 12345u;
static uint32_t rnd(void) {
    rng_state = rng_state * 1664525u + 1013904223u;
    return rng_state;
}

#define MAXF 4096
static char      g_name[MAXF][MDIM_MAX_NAME];
static uint8_t  *g_pay[MAXF];
static uint32_t  g_size[MAXF];

static void make_payload(uint32_t i, uint32_t sz) {
    g_pay[i] = (uint8_t *)malloc(sz ? sz : 1);
    uint32_t s = 0x9E3779B9u ^ (i * 2654435761u);
    for (uint32_t k = 0; k < sz; k++) {
        s = s * 1664525u + 1013904223u;
        g_pay[i][k] = (uint8_t)(s >> 24);
    }
    g_size[i] = sz;
    snprintf(g_name[i], MDIM_MAX_NAME, "f%04u.bin", i);
}

static const uint8_t *small_dummy(void) {
    static uint8_t d[64];
    for (int k = 0; k < 64; k++) d[k] = (uint8_t)(k + 3);
    return d;
}

int main(int argc, char **argv) {
    uint32_t n_files = argc > 1 ? (uint32_t)atoi(argv[1]) : 200u;
    uint32_t fbytes  = argc > 2 ? (uint32_t)atoi(argv[2]) : 2048u;
    if (n_files > MAXF) n_files = MAXF;

    printf("GeoFS MDIM filesystem benchmark — %u files x %u B\n", n_files, fbytes);
    printf("volume: %u slots x %u B = %u B | data region %u slots\n",
           MDIM_SLOTS, MDIM_SLOT_SZ, MDIM_VOL_BYTES, MDIM_DATA_SPAN);

    for (uint32_t i = 0; i < n_files; i++) make_payload(i, fbytes);
    uint64_t payload = (uint64_t)n_files * fbytes;

    /* ── A: in-memory volume ─────────────────────────────────────── */
    MdimVolume v;
    if (mdim_volume_init(&v, NULL) != MDIM_OK) { printf("init fail\n"); return 1; }

    double t0 = now_ms();
    uint32_t placed = 0;
    for (uint32_t i = 0; i < n_files; i++) {
        int err = MDIM_OK;
        if (mdim_summon(&v, g_name[i], g_pay[i], g_size[i], &err) == MDIM_FRAME_NONE) {
            printf("  summon fail at %u err=%d\n", i, err);
            break;
        }
        placed++;
    }
    double tw = now_ms() - t0;

    uint8_t *buf = (uint8_t *)malloc(fbytes ? fbytes : 1);
    t0 = now_ms();
    uint32_t ok = 0;
    for (uint32_t i = 0; i < placed; i++) {
        MdimFile f;
        uint32_t act = 0;
        if (mdim_open(&v, g_name[i], &f) == MDIM_OK &&
            mdim_read(&v, &f, buf, fbytes, &act) == MDIM_OK &&
            act == g_size[i] && memcmp(buf, g_pay[i], act) == 0) ok++;
    }
    double tr = now_ms() - t0;

    /* ── C: lookup latency (stride probe, no hash) ──────────────── */
    const uint32_t NL = 20000;
    t0 = now_ms();
    uint32_t hits = 0;
    for (uint32_t k = 0; k < NL; k++) {
        uint32_t i = rnd() % placed;
        if (mdim_find_slot(&v, g_name[i], NULL) != MDIM_FRAME_NONE) hits++;
    }
    double tl = now_ms() - t0;

    /* ── F: space overhead at this load ─────────────────────────── */
    MdimStats st = mdim_stats(&v);
    uint64_t used_bytes = (uint64_t)st.n_blocks_used * MDIM_SLOT_SZ;

    printf("\nA  in-memory volume\n");
    printf("   write %5u files   %8.2f ms   %7.2f MB/s\n", placed, tw,
           (double)payload / 1e6 / (tw / 1000.0));
    printf("   read  %5u files   %8.2f ms   %7.2f MB/s   verified %u/%u\n",
           placed, tr, (double)payload / 1e6 / (tr / 1000.0), ok, placed);
    printf("C  lookup %u probes  %8.2f ms   %7.2f us/op    hits %u\n",
           NL, tl, tl * 1000.0 / NL, hits);
    printf("F  payload %llu B → used %llu B (%.2fx) | max probe %u\n",
           (unsigned long long)payload, (unsigned long long)used_bytes,
           (double)used_bytes / (double)payload, st.max_probe);

    /* ── B: NTFS baseline, same bytes, same directory ──────────── */
    {
        const char *d = "build/fs_bench_mdim.dir";
        char cmd[256];
        snprintf(cmd, sizeof(cmd), "mkdir \"%s\" 2>nul", d);
        (void)system(cmd);
        char path[320];
        double b0 = now_ms();
        for (uint32_t i = 0; i < placed; i++) {
            snprintf(path, sizeof(path), "%s/%s", d, g_name[i]);
            FILE *f = fopen(path, "wb");
            if (f) { fwrite(g_pay[i], 1, g_size[i], f); fclose(f); }
        }
        double bw = now_ms() - b0;

        uint8_t *bb = (uint8_t *)malloc(fbytes ? fbytes : 1);
        b0 = now_ms();
        uint32_t bok = 0;
        for (uint32_t i = 0; i < placed; i++) {
            snprintf(path, sizeof(path), "%s/%s", d, g_name[i]);
            FILE *f = fopen(path, "rb");
            if (!f) continue;
            size_t n = fread(bb, 1, fbytes, f);
            fclose(f);
            if (n == g_size[i] && memcmp(bb, g_pay[i], n) == 0) bok++;
        }
        double br = now_ms() - b0;
        free(bb);
        printf("\nB  NTFS baseline (same %u files)\n", placed);
        printf("   write             %8.2f ms   %7.2f MB/s\n", bw,
               (double)payload / 1e6 / (bw / 1000.0));
        printf("   read              %8.2f ms   %7.2f MB/s   verified %u/%u\n", br,
               (double)payload / 1e6 / (br / 1000.0), bok, placed);
        snprintf(cmd, sizeof(cmd), "rmdir /s /q \"%s\"", d);
        (void)system(cmd);
    }

    /* ── D: fill the volume with small files ────────────────────── */
    {
        MdimVolume fv;
        mdim_volume_init(&fv, NULL);
        uint8_t small[512];
        for (int k = 0; k < 512; k++) small[k] = (uint8_t)(k * 7 + 1);
        char nm[MDIM_MAX_NAME];
        uint32_t cnt = 0;
        double fd0 = now_ms();
        for (;;) {
            snprintf(nm, MDIM_MAX_NAME, "s%05u.dat", cnt);
            int err = MDIM_OK;
            if (mdim_summon(&fv, nm, small, sizeof(small), &err) == MDIM_FRAME_NONE) {
                printf("\nD  fill 512 B files → %u files then err=%d", cnt, err);
                break;
            }
            cnt++;
        }
        double fd = now_ms() - fd0;
        MdimStats fs = mdim_stats(&fv);
        printf("  (%.1f ms, %.1f us/file) | used %u slots | max probe %u\n",
               fd, fd * 1000.0 / (cnt ? cnt : 1), fs.n_blocks_used, fs.max_probe);
        mdim_volume_free(&fv);
    }

    /* ── E: durability modes ────────────────────────────────────── */
    {
        const char *vp = "build/fs_bench_mdim.vol";
        MdimVolume sv;
        mdim_volume_init(&sv, NULL);
        int err = MDIM_OK;
        mdim_summon(&sv, "seed.bin", g_pay[0], g_size[0], &err);
        mdim_volume_save(&sv, vp);
        mdim_volume_free(&sv);

        /* per-op cost of "open + write + save 1.3 MB" (mdim_cli non-mmap) */
        double s0 = now_ms();
        for (int r = 0; r < 20; r++) {
            MdimVolume t;
            mdim_volume_load(&t, vp);
            char nm[MDIM_MAX_NAME];
            snprintf(nm, MDIM_MAX_NAME, "r%03d.bin", r);
            mdim_summon(&t, nm, small_dummy(), 64, &err);
            mdim_volume_save(&t, vp);
            mdim_volume_free(&t);
        }
        double save_ms = (now_ms() - s0) / 20.0;

        /* per-op cost of mmap + write + flush (mdim_cli mmap) */
        s0 = now_ms();
        for (int r = 0; r < 20; r++) {
            MdimVolume t;
            mdim_volume_mmap_open(vp, &t);
            char nm[MDIM_MAX_NAME];
            snprintf(nm, MDIM_MAX_NAME, "m%03d.bin", r);
            mdim_summon(&t, nm, small_dummy(), 64, &err);
            mdim_volume_mmap_flush(&t);
            mdim_volume_free(&t);
        }
        double mmap_ms = (now_ms() - s0) / 20.0;
        printf("\nE  per-op cost (write 64 B file)\n");
        printf("   load + save whole volume  %8.2f ms/op  (1.3 MB rewrite)\n", save_ms);
        printf("   mmap + flush              %8.2f ms/op\n", mmap_ms);
        remove(vp);
    }

    /* ── G: dirty-range durability ─────────────────────────────────
     * Saturn Assist syncs only dirty ranges (sa_sync_dirty), never the
     * whole window. Same idea applied to the volume flush: cost of
     * flushing 1.3 MB vs the one 64 B slot that actually changed. */
    {
        const char *vp = "build/fs_bench_mdim_flush.vol";
        MdimVolume sv;
        mdim_volume_init(&sv, NULL);
        int err = MDIM_OK;
        mdim_summon(&sv, "seed.bin", g_pay[0], g_size[0], &err);
        mdim_volume_save(&sv, vp);
        mdim_volume_free(&sv);

        MdimVolume t;
        mdim_volume_mmap_open(vp, &t);
        const int R = 50;

        double f0 = now_ms();
        for (int r = 0; r < R; r++) {
            mdim_slot_bytes(&t, 300)[8] ^= 1u;
#if defined(_WIN32)
            FlushViewOfFile(t.bytes, MDIM_VOL_BYTES);
            FlushFileBuffers((HANDLE)t.h_file);
#else
            msync(t.bytes, MDIM_VOL_BYTES, MS_SYNC);
            fsync((int)(intptr_t)t.h_file);
#endif
        }
        double whole = (now_ms() - f0) / R;

        f0 = now_ms();
        for (int r = 0; r < R; r++) {
            mdim_slot_bytes(&t, 300)[8] ^= 1u;
#if defined(_WIN32)
            FlushViewOfFile(t.bytes + 300 * MDIM_SLOT_SZ, MDIM_SLOT_SZ);
            FlushFileBuffers((HANDLE)t.h_file);
#else
            msync(t.bytes + 300 * MDIM_SLOT_SZ, MDIM_SLOT_SZ, MS_SYNC);
            fsync((int)(intptr_t)t.h_file);
#endif
        }
        double range = (now_ms() - f0) / R;

        printf("\nG  durability flush, 1 slot changed\n");
        printf("   whole view (1.3 MB)   %8.3f ms/op\n", whole);
        printf("   dirty range (64 B)    %8.3f ms/op   %.1fx cheaper\n",
               range, whole / (range > 0 ? range : 1e-9));
        mdim_volume_free(&t);
        remove(vp);
    }

    mdim_volume_free(&v);
    free(buf);
    for (uint32_t i = 0; i < n_files; i++) free(g_pay[i]);
    return 0;
}
