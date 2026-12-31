/*
 * tools/geo_cube_serve.c — bake REAL GGUF into the cube-view geometry,
 * ══════════════════════════════════════════════════════════════════════
 * serve it back through all 6 face-views. No name directory in the hot
 * path — part id → geometric address is closed-form math.
 *
 *   1 part = 128 KB = one slot of the window
 *   part id f → tesseract view : tes=f/1152 · cell=(f%1152)/144 · slot=f%144
 *              → iso_fold      : anchor × hilbert_8x8 × layer (geo_dram_tile)
 *              → byte offset   = dram_addr × PART_BYTES
 *
 *   6 cube views (kis_cube_views.h, S₃ on 12³) reorder the sweep —
 *   XOR checksum over the whole model must be IDENTICAL in every view
 *   and match the zero-padded source stream (order-invariant oracle).
 *
 * BUILD: gcc -O2 -Wall -Icore -o build/geo_cube_serve tools/geo_cube_serve.c -lm
 * RUN:   ./build/geo_cube_serve [model.gguf]
 *
 * LCC TAG (env GEO_LCC_TAG=1): each part read is also keyed by its flat
 * part id via tess_lettercube.h LCKey (box/pair/inner, index-based
 * bijection over 20736). Per-pair XOR buckets are printed and checked
 * against the whole-model XOR. Default off: serve path unchanged.
 *
 * LCC RESOLVE (env GEO_LCC_RESOLVE=1): part ids are resolved through
 * LCKey BEFORE the offset math — f -> lc_flat_to_key -> lc_key_to_flat
 * -> part_offset — in both bake jobs and the 6-view sweep (single call
 * site inside part_offset). A full key-roundtrip gate over all parts
 * runs first; any mismatch aborts before bake. Default off: offsets
 * are the plain closed form, byte-identical either way (bijection).
 *
 * WINDOW (freeze-frame stacking, round136 B): the window is NOT fixed at
 * 20736 parts. It is ceil(parts/1728) cubes, so part ids past one field
 * continue into the next box (LCKey.box = f/20736) — iso_fold/dram_addr
 * are pure arithmetic with no clamp, so offsets stay a bijection for any
 * f. Models <=20736 parts keep byte-identical offsets/xor as before.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <process.h>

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
static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}
#endif

#include "../core/gguf_reader.h"
#include "../core/kis_cube_views.h"
#include "../core/iso_fold.h"
#include "../core/tess_lettercube.h"

#define PART_BYTES   (128u * 1024u)
#define MAX_PARTS_HARD (1u << 20)  /* sanity cap only; window sizes to the model */

/* LCC resolve gate (env GEO_LCC_RESOLVE, set in main before any bake) */
static int g_lcc_resolve = 0;
static inline uint32_t resolve_part(uint32_t f) {
    if (!g_lcc_resolve) return f;
    LCKey key; lc_flat_to_key(f, &key);
    return lc_key_to_flat(&key);
}

/* flat part id → geometric byte offset (through the real fold) */
static inline size_t part_offset(uint32_t f) {
    f = resolve_part(f);
    uint32_t tes = f / ISO_TES_SIZE;
    uint32_t rem = f % ISO_TES_SIZE;
    IsoFold fo   = iso_fold(tes, rem / ISO_TES_SLOTS, rem % ISO_TES_SLOTS);
    return (size_t)iso_unfold(&fo) * PART_BYTES;
}

/* XOR one zero-padded part taken from a tensor slice */
static uint64_t xor_padded_part(const uint8_t *src, uint32_t len) {
    static uint8_t blk[PART_BYTES];
    memset(blk, 0, sizeof(blk));
    memcpy(blk, src, len);
    uint64_t x = 0;
    for (uint32_t b = 0; b < PART_BYTES; b += 64)
        x ^= *(const uint64_t *)(blk + b)
           ^ *(const uint64_t *)(blk + b + 8)
           ^ *(const uint64_t *)(blk + b + 16)
           ^ *(const uint64_t *)(blk + b + 24)
           ^ *(const uint64_t *)(blk + b + 32)
           ^ *(const uint64_t *)(blk + b + 40)
           ^ *(const uint64_t *)(blk + b + 48)
           ^ *(const uint64_t *)(blk + b + 56);
    return x;
}

/* ── parallel copy/memcmp workers (bake & verify are fault/copy bound) ── */
#define N_THREADS 8

typedef struct {
    const uint8_t *src;      /* source bytes (gguf mmap) */
    uint8_t       *dst;      /* window position          */
    uint32_t       len;
} CopyJob;

typedef struct {
    CopyJob *jobs;
    uint32_t lo, hi;
    volatile uint32_t bad;   /* verify: mismatch count */
} WorkerArg;

static void worker_copy(WorkerArg *a) {
    for (uint32_t j = a->lo; j < a->hi; j++)
        memcpy(a->jobs[j].dst, a->jobs[j].src, a->jobs[j].len);
}

static unsigned __stdcall worker_verify(void *p) {
    WorkerArg *a = (WorkerArg *)p;
    for (uint32_t j = a->lo; j < a->hi; j++)
        if (memcmp(a->jobs[j].dst, a->jobs[j].src, a->jobs[j].len) != 0)
            a->bad++;
    return 0;
}

static unsigned __stdcall worker_copy_thunk(void *p) {
    worker_copy((WorkerArg *)p);
    return 0;
}

int main(int argc, char **argv) {
    const char *path = argc > 1 ? argv[1]
        : "I:\\model\\Qwen2.5-0.5B-Instruct-Q8_0.gguf";

    GgufReader r;
    if (gguf_open((char *)path, &r) != 0) { printf("FAIL open\n"); return 1; }
    printf("=== geo_cube_serve — %s ===\n", path);
    printf("tensors %u · %.1f MB · window sized to model (cubes x %u slots x 128KB)\n\n",
           r.n_tensors, (double)r.base_sz / 1e6, (unsigned)KIS_CUBE);

    /* count parts */
    uint64_t total_bytes = 0; uint32_t total_parts = 0;
    for (uint32_t i = 0; i < r.n_tensors; i++) {
        total_bytes += r.sizes[i];
        total_parts += (r.sizes[i] + PART_BYTES - 1) / PART_BYTES;
    }
    /* freeze-frame window: round up to whole cubes so the 6-view sweep
       covers every part; >20736 parts simply stack further boxes */
    uint32_t n_cubes = (total_parts + (uint32_t)KIS_CUBE - 1) / (uint32_t)KIS_CUBE;
    if (n_cubes == 0) n_cubes = 1;
    uint32_t window_parts = n_cubes * (uint32_t)KIS_CUBE;
    printf("parts: %u (%.1f MB payload) · window %u cubes = %u parts (%.2f GB)\n",
           total_parts, (double)total_bytes / 1e6, n_cubes, window_parts,
           (double)window_parts * PART_BYTES / 1e9);
    if (total_parts > MAX_PARTS_HARD) { printf("FAIL: exceeds sanity cap\n"); return 1; }

    /* LCC RESOLVE gate: env on -> every part id goes through LCKey in
       part_offset (bake + sweep). Bijection gate over all parts first. */
    {
        const char *renv = getenv("GEO_LCC_RESOLVE");
        g_lcc_resolve = (renv && strcmp(renv, "0") != 0);
        if (g_lcc_resolve) {
            uint32_t kb = 0;
            for (uint32_t f = 0; f < total_parts; f++)
                if (resolve_part(f) != f) kb++;
            printf("LCC-RESOLVE on: LCKey roundtrip bad %u/%u parts · offsets via key (bake+sweep)\n\n",
                   kb, total_parts);
            if (kb) { printf("FAIL: LCKey roundtrip broken\n"); return 1; }
        }
    }

    /* sparse window: reserve full space, touch only baked slots */
    uint8_t *win = (uint8_t *)VirtualAlloc(NULL,
        (size_t)window_parts * PART_BYTES, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!win) { printf("FAIL: VirtualAlloc\n"); return 1; }

    /* ── BAKE (parallel): build jobs → threaded copy ─────────────────── */
    uint64_t verified = 0; uint32_t bad = 0;
    CopyJob *jobs = (CopyJob *)malloc(sizeof(CopyJob) * total_parts);
    if (!jobs) { printf("FAIL: jobs\n"); return 1; }
    double t0 = now_ms();
    {
        /* job table only — fresh VirtualAlloc pages are already zero, so
           partial-tail padding comes for free; workers do all the copying */
        uint32_t f = 0;
        for (uint32_t i = 0; i < r.n_tensors; i++) {
            const uint8_t *src = r.base + r.data_offset + r.offsets[i];
            uint32_t np = (r.sizes[i] + PART_BYTES - 1) / PART_BYTES;
            for (uint32_t p = 0; p < np; p++, f++) {
                uint32_t off = p * PART_BYTES;
                uint32_t len = r.sizes[i] - off; if (len > PART_BYTES) len = PART_BYTES;
                jobs[f].src = src + off;
                jobs[f].dst = win + part_offset(f);
                jobs[f].len = len;
            }
        }
        verified = total_bytes;
        HANDLE th[N_THREADS]; WorkerArg wa[N_THREADS];
        uint32_t per = (total_parts + N_THREADS - 1) / N_THREADS;
        for (uint32_t k = 0; k < N_THREADS; k++) {
            wa[k].jobs = jobs;
            wa[k].lo = k * per; wa[k].hi = (k + 1) * per;
            if (wa[k].hi > total_parts) wa[k].hi = total_parts;
            wa[k].bad = 0;
            if (wa[k].lo < wa[k].hi)
                th[k] = (HANDLE)_beginthreadex(NULL, 0, worker_copy_thunk, &wa[k], 0, NULL);
            else th[k] = NULL;
        }
        for (uint32_t k = 0; k < N_THREADS; k++)
            if (th[k]) { WaitForSingleObject(th[k], INFINITE); CloseHandle(th[k]); }
    }
    double bake_ms = now_ms() - t0;
    printf("BAKE   %u parts · %.0f ms (%.2f GB/s scatter write, %d threads)\n\n",
           total_parts, bake_ms, (double)total_bytes / 1e9 / (bake_ms / 1000.0), N_THREADS);

    /* ── VERIFY (parallel memcmp vs source) ──────────────────────────── */
    t0 = now_ms();
    {
        HANDLE th[N_THREADS]; WorkerArg wa[N_THREADS];
        uint32_t per = (total_parts + N_THREADS - 1) / N_THREADS;
        for (uint32_t k = 0; k < N_THREADS; k++) {
            wa[k].jobs = jobs;
            wa[k].lo = k * per; wa[k].hi = (k + 1) * per;
            if (wa[k].hi > total_parts) wa[k].hi = total_parts;
            wa[k].bad = 0;
            if (wa[k].lo < wa[k].hi)
                th[k] = (HANDLE)_beginthreadex(NULL, 0, worker_verify, &wa[k], 0, NULL);
            else th[k] = NULL;
        }
        for (uint32_t k = 0; k < N_THREADS; k++)
            if (th[k]) { WaitForSingleObject(th[k], INFINITE); CloseHandle(th[k]); }
        for (uint32_t k = 0; k < N_THREADS; k++) bad += wa[k].bad;
    }
    double vf_ms = now_ms() - t0;
    printf("VERIFY %.1f MB byte-identical · %u bad parts · %.0f ms (%.2f GB/s, %s)\n\n",
           (double)verified / 1e6, bad, vf_ms,
           (double)verified / 1e9 / (vf_ms / 1000.0),
           bad ? "LOSSLESS BROKEN" : "lossless");
    if (bad) { VirtualFree(win, 0, MEM_RELEASE); return 1; }

    /* ── 6-VIEW SWEEP — XOR checksum per view == zero-padded source ──── */
    uint64_t src_xor = 0;
    int views_ok = 1;
    /* LCC tagging (env GEO_LCC_TAG): key each part by flat part id, bucket
     * its XOR by LCKey.pair. XOR of all buckets must equal src_xor. */
    const char *lcc_env = getenv("GEO_LCC_TAG");
    int lcc_tag = (lcc_env && strcmp(lcc_env, "0") != 0);
    uint64_t lcc_xor[LC_PAIRS]; uint32_t lcc_parts[LC_PAIRS]; uint32_t lcc_rt_ok = 0;
    memset(lcc_xor, 0, sizeof(lcc_xor)); memset(lcc_parts, 0, sizeof(lcc_parts));
    {
        uint32_t f = 0;
        uint64_t tensor_xor_all = 0;
        if (lcc_tag) printf("%6s %-48s %6s %10s %22s %18s\n",
                            "tidx", "tensor", "parts", "f_start", "LCKey(box,pair,inner)", "xor");
        for (uint32_t i = 0; i < r.n_tensors; i++) {
            const uint8_t *src = r.base + r.data_offset + r.offsets[i];
            uint32_t np = (r.sizes[i] + PART_BYTES - 1) / PART_BYTES;
            uint32_t f0 = f; uint64_t tx = 0;
            for (uint32_t p = 0; p < np; p++, f++) {
                uint32_t off = p * PART_BYTES;
                uint32_t len = r.sizes[i] - off; if (len > PART_BYTES) len = PART_BYTES;
                uint64_t px = xor_padded_part(src + off, len);
                src_xor ^= px;
                if (lcc_tag) {
                    LCKey key; lc_flat_to_key(f, &key);
                    if (lc_key_to_flat(&key) == f) lcc_rt_ok++;
                    lcc_xor[key.pair] ^= px;
                    lcc_parts[key.pair]++;
                    tx ^= px;
                }
            }
            if (lcc_tag) {
                LCKey k0; lc_flat_to_key(f0, &k0);
                tensor_xor_all ^= tx;
                printf("%6u %-48.48s %6u %10u %10u,%2u,%4u %18llx\n",
                       i, r.names[i] ? r.names[i] : "?", np, f0,
                       k0.box, k0.pair, k0.inner, (unsigned long long)tx);
            }
        }
        if (lcc_tag)
            printf("tensor-xor == model-xor: %s\n\n",
                   (tensor_xor_all == src_xor) ? "yes" : "NO");
    }
    if (lcc_tag) {
        uint64_t all = 0;
        printf("LCC-TAG (env GEO_LCC_TAG, key=flat part id):\n");
        printf("%6s %10s %18s\n", "pair", "parts", "xor");
        for (uint32_t pr = 0; pr < LC_PAIRS; pr++) {
            all ^= lcc_xor[pr];
            printf("%6u %10u %18llx\n", pr, lcc_parts[pr],
                   (unsigned long long)lcc_xor[pr]);
        }
        printf("lcc roundtrip: %u/%u parts ok · buckets-xor == model-xor: %s\n\n",
               lcc_rt_ok, total_parts, (all == src_xor) ? "yes" : "NO");
        if (lcc_rt_ok != total_parts || all != src_xor) views_ok = 0;
    }

    printf("%6s %10s %12s %10s\n", "view", "sweep_ms", "GB/s", "xor_match");
    /* parallel sweep: one worker per cube-group, XOR is associative */
    typedef struct {
        uint8_t *win; uint32_t total_parts, n_cubes, v, k_lo, k_hi; uint64_t xo;
    } SweepArg;
    unsigned __stdcall sweep_worker(void *p) {
        SweepArg *a = (SweepArg *)p;
        uint64_t x = 0;
        for (uint32_t k = a->k_lo; k < a->k_hi; k++) {
            for (uint32_t rr = 0; rr < KIS_CUBE; rr++) {
                uint32_t rp = kis_view6_slot(a->v, rr);
                uint32_t g  = k * (uint32_t)KIS_CUBE + rp;
                if (g >= a->total_parts) continue;
                const uint8_t *chunk = a->win + part_offset(g);
                for (uint32_t b = 0; b < PART_BYTES; b += 64)
                    x ^= *(const uint64_t *)(chunk + b)
                       ^  *(const uint64_t *)(chunk + b + 8)
                       ^  *(const uint64_t *)(chunk + b + 16)
                       ^  *(const uint64_t *)(chunk + b + 24)
                       ^  *(const uint64_t *)(chunk + b + 32)
                       ^  *(const uint64_t *)(chunk + b + 40)
                       ^  *(const uint64_t *)(chunk + b + 48)
                       ^  *(const uint64_t *)(chunk + b + 56);
            }
        }
        a->xo = x;
        return 0;
    }
    for (uint32_t v = 0; v < KIS_VIEWS; v++) {
        t0 = now_ms();
        SweepArg sa[N_THREADS];
        HANDLE th2[N_THREADS];
        uint32_t per = n_cubes / N_THREADS ? n_cubes / N_THREADS : 1;
        for (uint32_t k = 0; k < N_THREADS; k++) {
            sa[k].win = win; sa[k].total_parts = total_parts; sa[k].n_cubes = n_cubes; sa[k].v = v;
            sa[k].k_lo = k * per; sa[k].k_hi = (k + 1) * per;
            if (k == N_THREADS - 1 || sa[k].k_hi > n_cubes) sa[k].k_hi = n_cubes;
            sa[k].xo = 0;
            th2[k] = (HANDLE)_beginthreadex(NULL, 0, sweep_worker, &sa[k], 0, NULL);
        }
        for (uint32_t k = 0; k < N_THREADS; k++)
            { WaitForSingleObject(th2[k], INFINITE); CloseHandle(th2[k]); }
        uint64_t xo = 0;
        for (uint32_t k = 0; k < N_THREADS; k++) xo ^= sa[k].xo;
        double ms = now_ms() - t0;
        int ok = (xo == src_xor);
        if (!ok) views_ok = 0;
        printf("%6u %10.1f %12.2f %10s\n",
               v, ms, (double)total_bytes / 1e9 / (ms / 1000.0),
               ok ? "yes" : "NO");
    }
    printf("\nsix-view lossless: %s\n", views_ok ? "ALL VIEWS MATCH SOURCE" : "MISMATCH");

    VirtualFree(win, 0, MEM_RELEASE);
    gguf_close(&r);
    return views_ok ? 0 : 1;
}
