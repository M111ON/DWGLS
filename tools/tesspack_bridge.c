/* tools/tesspack_bridge.c — .tesspack → llama.cpp bridge (pack-only, no GGUF)
 * ═══════════════════════════════════════════════════════════════════════════
 * Direct bridge: open .tesspack → extract embedded GGUF header →
 * llama_model_init_from_user → scatter-decode tensors from pack on demand.
 *
 * No source GGUF required. The .tesspack must contain an __gguf_header__
 * entry (created by tess_gguf_pack, NOT tess_packer).
 *
 * Modes:
 *   TESS_PHASE=bridge  — bridge only (default: bridge + baseline)
 *   TESS_PHASE=plain   — baseline only (standard GGUF load)
 *   TESS_PHASE=both    — run both + compare (default)
 *
 * When a source GGUF path is given as 2nd arg, also runs baseline (Phase A).
 * When only a .tesspack is given, runs bridge-only (Phase B) and skips
 * the comparison.
 *
 * BUILD: make tess-bridge
 * RUN:   ./build/tesspack_bridge <tesspack> [gguf_for_baseline] [dll_dir] [prompt]
 *        env TESS_NGEN   = tokens to generate (default 16)
 *        env TESS_PHASE  = "bridge" | "plain" | "both" (default: auto)
 * ═══════════════════════════════════════════════════════════════════════════ */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
#ifdef _WIN32
#include <windows.h>
#include <io.h>
#include <psapi.h>
#else
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <pthread.h>
#endif
#include "llama.h"
#include "ggml-backend.h"

#include "../core/gguf_reader.h"
#include "../core/geo_tess_container.h"
#include "../core/infra/geo_gpu_pipeline.h" /* DRamTile+GearLock+JetBridge orchestrator (TESS_PIPELINE) */
#include "../core/infra/gear_shift.h" /* Gear2 routing layer: DRamTile=storage, GearShift=routing (TESS_GEARSHIFT) */
#include "../core/infra/geo_fibo_rail.h" /* fibo ring72 -> rail_sync angle: prefetch phase check + TESS_TIME_T tick angle */

/* ── sync shim (TESS_GEARSHIFT=3 overlap producer thread) ── */
#ifdef _WIN32
#define PF_MUTEX CRITICAL_SECTION
static void pf_mutex_init(PF_MUTEX *m) { InitializeCriticalSection(m); }
static void pf_mutex_lock(PF_MUTEX *m) { EnterCriticalSection(m); }
static void pf_mutex_unlock(PF_MUTEX *m) { LeaveCriticalSection(m); }
static void pf_sleep_ms(int ms) { Sleep((DWORD)ms); }
#else
#define PF_MUTEX pthread_mutex_t
static void pf_mutex_init(PF_MUTEX *m) { pthread_mutex_init(m, NULL); }
static void pf_mutex_lock(PF_MUTEX *m) { pthread_mutex_lock(m); }
static void pf_mutex_unlock(PF_MUTEX *m) { pthread_mutex_unlock(m); }
static void pf_sleep_ms(int ms) { usleep((useconds_t)ms * 1000); }
#endif

/* ── tensor data map: pf cache sinks + tied token_embd only (see the
 * lifetime invariant on tmap_add below); never a free-staging pointer ── */
#define TMAP_SIZE 512
typedef struct { const char *name; void *data; } TensorMapEntry;
typedef struct {
    TESS_PackIndex *pi;
    uint32_t n_pack, n_zero, errors;
    uint64_t b_pack;
    double   ms_pack;
    PF_MUTEX tmap_lock; /* guards tmap[]: producer thread (mode3) + loader callback */
    TensorMapEntry tmap[TMAP_SIZE];
    uint32_t tmap_n;
    /* GGUF fallback: mmap the original GGUF so non-pack tensors get real data */
    const uint8_t *gguf_mmap;
    uint64_t       gguf_size;
    struct gguf_context *gguf_meta;
    void *te_data; /* tied token_embd bytes for output.weight (preload/staging dst); NOT a tmap entry */
} TensorHook;

static void *tmap_find_locked(TensorHook *h, const char *name) {
    for (uint32_t i = 0; i < h->tmap_n; i++)
        if (strcmp(h->tmap[i].name, name) == 0) return h->tmap[i].data;
    return NULL;
}
/* tmap lifetime invariant (round LAB4): an entry may only point at a
 * buffer the bridge owns for the process lifetime — pf cache sinks and
 * the kept token_embd preload/staging. Callback dst buffers are either
 * llama-owned (alive during load) or device staging (freed right after
 * upload in provide_tensor); registering freed staging would dangle and
 * the name-dedup path would memcpy from dead memory. First add wins:
 * a repeated add of the same name never replaces the live entry. */
static void tmap_add(TensorHook *h, const char *name, void *data) {
    pf_mutex_lock(&h->tmap_lock);
    if (h->tmap_n < TMAP_SIZE && !tmap_find_locked(h, name))
        h->tmap[h->tmap_n++] = (TensorMapEntry){ name, data };
    pf_mutex_unlock(&h->tmap_lock);
}
static void *tmap_find(TensorHook *h, const char *name) {
    pf_mutex_lock(&h->tmap_lock);
    void *r = tmap_find_locked(h, name);
    pf_mutex_unlock(&h->tmap_lock);
    return r;
}
/* LAB tmap-dissolve step (2026-12-31): token_embd for the tied path is a
 * hook-owned field (te_data), not a central-registry entry -- the tied
 * consumer reads its own known partner directly. Other names register
 * into tmap only from llama-owned dst (alive for the whole load, the
 * dedup/repeat consumers); device staging freed by provide_tensor is
 * never registered (only token_embd staging is kept alive, -> te_data). */
static void te_note(TensorHook *h, const char *name, void *dst) {
    if (dst && name && strcmp(name, "token_embd.weight") == 0) h->te_data = dst;
}
static void hook_note_loaded(TensorHook *h, const char *name, void *dst, int dst_is_staging) {
    if (!dst || !name) return;
    te_note(h, name, dst);
    if (!dst_is_staging && strcmp(name, "token_embd.weight") != 0)
        tmap_add(h, name, dst);
}

static uint32_t cell_size_of(enum ggml_type type) {
    static const uint32_t C[16] = {
        4, 2, 18, 20, 0, 0, 22, 24, 34, 36, 84, 110, 144, 176, 210, 292,
    };
    int idx = (int)type;
    if (idx < 0 || idx >= 16) return 0;
    return C[idx];
}

static double now_ms(void) {
#if defined(_WIN32)
    LARGE_INTEGER f, c;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&c);
    return (double)c.QuadPart * 1000.0 / (double)f.QuadPart;
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1e6;
#endif
}

/* Get current working set (RSS) in MB. Returns 0 on failure. */
static double rss_mb(void) {
#if defined(_WIN32)
    PROCESS_MEMORY_COUNTERS pmc;
    if (GetProcessMemoryInfo(GetCurrentProcess(), &pmc, sizeof(pmc)))
        return (double)pmc.WorkingSetSize / (1024.0 * 1024.0);
    return 0.0;
#else
    /* Linux: /proc/self/statm field 1 = RSS in pages */
    FILE *f = fopen("/proc/self/statm", "r");
    if (!f) return 0.0;
    long pages = 0;
    if (fscanf(f, "%ld", &pages) != 1) { fclose(f); return 0.0; }
    fclose(f);
    return (double)pages * 4096.0 / (1024.0 * 1024.0);
#endif
}

static uint32_t bridge_time_t(void); /* defined with GearShift globals below */

/* Scatter-decode one tensor from pack into dst (all capos).
 * Uses mmap-only index walk — no malloc'd entries. */
static int load_pack_tensor(TensorHook *h, const char *name, uint32_t cell_size,
                            uint64_t total_cells, uint8_t *dst) {
    TESS_PackIndex *pi = h->pi;
    /* count capos with this name by walking mmap'd index */
    uint32_t capo_count = 0;
    {
        const uint8_t *cur = pi->base + pi->index_offset;
        const uint8_t *end = pi->base + pi->file_sz;
        uint32_t nlen = (uint32_t)strlen(name);
        for (uint32_t i = 0; i < pi->n_capos; i++) {
            if (cur + 1 > end) break;
            uint8_t nl = *cur++;
            if (cur + nl + 16 > end) break;
            const uint8_t *np = cur;
            cur += nl;
            uint32_t cid = *(const uint32_t *)cur;
            cur += 16;
            if (nl == (uint8_t)nlen && memcmp(np, name, nlen) == 0) {
                if (cid + 1 > capo_count) capo_count = cid + 1;
            }
        }
    }
    if (capo_count == 0) return -1;

    uint64_t cells_left = total_cells;
    uint32_t serve_t = bridge_time_t();
    for (uint32_t c = 0; c < capo_count && cells_left > 0; c++) {
        TESS_CapoReader cr;
        if (serve_t > 0) {
            /* time snapshot: place (name,c) at t via TIDX, not the t0 index */
            uint64_t off; uint32_t sz;
            int rr = tess_pack_resolve_time(pi, name, c, serve_t, &off, &sz);
            if (rr != 0) return -7;
            if (sz == 0) return -7; /* absent at t: loud, never serve t0 stale */
            if (tess_pack_get_capo_at(pi, &cr, off, sz) != 0) return -2;
        } else if (tess_pack_get_capo_mmap(pi, &cr, name, c) != 0) return -2;
        uint32_t cells = (cells_left >= TESS_TOTAL_SLOTS)
                       ? TESS_TOTAL_SLOTS : (uint32_t)cells_left;
        uint8_t *dst_c = dst + (uint64_t)c * TESS_TOTAL_SLOTS * cell_size;
        if (getenv("TESS_DEBUG_TENSORS"))
            fprintf(stderr, "  [cb]   capo %u/%u n_elems=%u cell=%u cube=%u\n", c, capo_count, cr.n_elems, cr.cell_size, cr.cube_bytes);
        uint32_t got = (uint32_t)tess_capo_load_range(&cr, 0, cells, dst_c);
        if (got != cells * cell_size) return -3;
        cells_left -= cells;
    }
    return (cells_left == 0) ? (int)capo_count : -4;
}

/* (fp16_to_float is in geo_tess_container.h) */

/* ── GearShift routing (TESS_GEARSHIFT=1) ──
 * Pack-sourced (capo) tensors are ROUTED through GearShift: the pack loader
 * fills a cached source buffer, GearShift's dest callback copies it into the
 * loader's tensor buffer. Other paths (onion convert, tied copy, residual,
 * GGUF fallback, rope/zero) stay direct — GearShift routes the capo stream
 * only, and the stats line says how many went each way. */
/* Time snapshot to serve (TESS_TIME_T, default 0 = index/t0). Resolved
 * per place through the TIDX section; absent-at-t is a loud PACK-FAIL. */
static uint32_t g_time_t = 0xFFFFFFFFu;
static uint32_t bridge_time_t(void) {
    if (g_time_t == 0xFFFFFFFFu) {
        const char *e = getenv("TESS_TIME_T");
        g_time_t = e ? (uint32_t)atoi(e) : 0;
    }
    return g_time_t;
}
/* fibo_rail phase verification in the prefetch claim loop (pf_run):
 * claim seq a sits at ring72 position a%72; the countdown value for that
 * position must map via fibo_c72_to_rail_deg to the schedule angle
 * (a%72)*5 exactly (rail_sync_ready). Counters only for that identity.
 * LAB6 gate A/B (TESS_FIBO_GATE=1): a REAL event clock — g_fibo_tick
 * advances once per completed pf_one (time = event ordinal, owner rule,
 * not wall clock). A worker holding claim a waits (1ms polls, lock
 * released) until rail angle(tick) == (a%72)*5 exactly, max 20ms, then
 * bypasses (counted). Default OFF: enable only if A/B shows a benefit. */
static uint32_t g_fibo_checked = 0, g_fibo_failed = 0;
static uint32_t g_fibo_tick = 0;        /* guarded by g_pf_mu */
static uint32_t g_fibo_gated = 0, g_fibo_bypass = 0, g_fibo_waitspins = 0;
static int g_fibo_gate = -1;            /* -1 unknown, 0 off, 1 on */
static int fibo_gate_on(void) {
    if (g_fibo_gate < 0) {
        const char *e = getenv("TESS_FIBO_GATE");
        g_fibo_gate = (e && atoi(e) > 0) ? 1 : 0;
    }
    return g_fibo_gate;
}
static GearShiftStore g_gs;
static int g_gs_on = -1; /* -1 unknown, 0 off, 1 on (from env, once) */
static uint32_t g_gs_routed = 0, g_gs_failed = 0;
/* mode3 overlap locks: g_gs_mu serializes GearShift entry ops between the
 * producer thread and the loader callback; g_pf_mu guards the per-tensor
 * producer state table below. Init once before any thread starts. */
static PF_MUTEX g_gs_mu, g_pf_mu;
static int g_sync_init = 0;
static void bridge_sync_init(void) {
    if (g_sync_init) return;
    pf_mutex_init(&g_gs_mu);
    pf_mutex_init(&g_pf_mu);
    g_sync_init = 1;
}

/* ── mode3 overlap producer gate ──
 * Producer (priority order) claims a tensor PF_LOADING, loads+streams it into
 * the tmap cache, then marks PF_READY. The loader callback: on PF_LOADING it
 * waits (producer is on exactly this tensor); on PF_PENDING it claims
 * PF_DIRECT and loads itself (true overlap, no stall); PF_READY/PF_FAILED/
 * PF_DIRECT fall through to the normal cache/direct paths. Claim transitions
 * happen only under g_pf_mu, so producer and callback can never load the
 * same tensor twice. */
enum { PF_PENDING = 0, PF_LOADING = 1, PF_READY = 2, PF_DIRECT = 3, PF_FAILED = 4 };
static const char **g_pf_names;
static uint8_t *g_pf_state;
/* LAB5 pf-slot handoff: producer writes its cache sink into the tensor's
 * own slot (parallel to g_pf_state, guarded by g_pf_mu); the callback
 * reads the slot directly — no central name registry on the pf path.
 * tmap remains only as fallback (callback llama-dst entries). */
static void **g_pf_sink;
static int g_pf_n = 0;
static int g_pf_active = 0;
static int pf_lookup_locked(const char *name) {
    for (int i = 0; i < g_pf_n; i++)
        if (strcmp(g_pf_names[i], name) == 0) return i;
    return -1;
}
static void *pf_slot_buf(const char *name) {
    if (!g_pf_sink || !name) return NULL;
    pf_mutex_lock(&g_pf_mu);
    int idx = pf_lookup_locked(name);
    void *r = (idx >= 0 && g_pf_state[idx] == PF_READY) ? g_pf_sink[idx] : NULL;
    pf_mutex_unlock(&g_pf_mu);
    return r;
}
static void pf_wait_or_claim(const char *name) {
    if (!g_pf_active) return;
    for (;;) {
        pf_mutex_lock(&g_pf_mu);
        int idx = pf_lookup_locked(name);
        if (idx < 0) { pf_mutex_unlock(&g_pf_mu); return; }
        uint8_t st = g_pf_state[idx];
        if (st == PF_PENDING) { g_pf_state[idx] = PF_DIRECT; pf_mutex_unlock(&g_pf_mu); return; }
        pf_mutex_unlock(&g_pf_mu);
        if (st == PF_LOADING) { pf_sleep_ms(1); continue; }
        return; /* READY / DIRECT(own claim) / FAILED: proceed */
    }
}
typedef struct { uint8_t *dst; size_t need; } GsDst;
static int gs_dest_memcpy(const void *src, size_t sz, void *dst_ctx, void *user_data) {
    GsDst *d = (GsDst *)dst_ctx;
    (void)user_data;
    if (!d || !d->dst || sz != d->need) return -1;
    if (src == d->dst) return 0; /* direct-load path: bytes already in place, no copy */
    memcpy(d->dst, src, sz);
    return 0;
}
static int gs_try_route(TensorHook *h, const char *name, uint8_t *dst, size_t need,
                        uint32_t csz, uint64_t total_cells, int dst_is_staging) {
    if (g_gs_on < 0) {
        const char *e = getenv("TESS_GEARSHIFT");
        g_gs_on = (e && atoi(e) > 0) ? 1 : 0;
        if (g_gs_on) { bridge_sync_init(); gs_init(&g_gs); }
    }
    if (!g_gs_on) return 0;
    pf_wait_or_claim(name); /* mode3: wait only if producer is on this tensor */
    uint8_t *buf = (uint8_t *)pf_slot_buf(name); /* LAB5: own-slot handoff first */
    if (!buf) buf = (uint8_t *)tmap_find(h, name); /* fallback: callback entries */
    if (!buf) {
        /* direct load into the consumer buffer: no staging malloc, no
         * buf->dst copy (gs stream below is src==dst no-op). Prefetched
         * tensors still take cache->dst in the stream, by design. */
        int rc = load_pack_tensor(h, name, csz, total_cells, dst);
        if (rc <= 0) { g_gs_failed++; return 0; }
        buf = dst;
        /* tmap may only point at buffers that outlive this call: llama's own
         * buffer, or the kept-alive token_embd staging. Other device staging
         * is freed after upload, so registering it would dangle. */
        hook_note_loaded(h, name, dst, dst_is_staging);
    }
    bridge_sync_init();
    pf_mutex_lock(&g_gs_mu); /* vs producer thread (mode3): entry ops atomic */
    GSEntry *ex = gs_find(&g_gs, name);
    if (!ex) {
        uint32_t layer = 0;
        if (strncmp(name, "blk.", 4) == 0) layer = (uint32_t)atoi(name + 4);
        if (gs_register(&g_gs, name, layer) != 0) { g_gs_failed++; pf_mutex_unlock(&g_gs_mu); return 0; }
        ex = gs_find(&g_gs, name);
    }
    if (ex && ex->state == GS_DONE) gs_reset_done(&g_gs); /* re-stream into this dst */
    GsDst *d = (GsDst *)malloc(sizeof(GsDst));
    if (!d) { g_gs_failed++; pf_mutex_unlock(&g_gs_mu); return 0; }
    d->dst = dst; d->need = need;
    if (gs_set_dest(&g_gs, name, gs_dest_memcpy, d, NULL) != 0) { free(d); g_gs_failed++; pf_mutex_unlock(&g_gs_mu); return 0; }
    if (gs_stream_from(&g_gs, name, buf, need) != 0) { g_gs_failed++; pf_mutex_unlock(&g_gs_mu); return 0; }
    g_gs_routed++;
    pf_mutex_unlock(&g_gs_mu);
    return 1;
}

/* ── Priority prefetch loop (mode2 sync / mode3 overlap producer) ──
 * Streams every capo tensor through GearShift into the tmap cache in the
 * caller's priority order. overlap=1 adds the PF gate: claim PF_LOADING
 * under g_pf_mu (skipping tensors the callback claimed PF_DIRECT or that are
 * already cached), mark PF_READY on success / PF_FAILED on skip-or-fail so a
 * waiting callback wakes and falls back to its own direct load. */
typedef struct {
    TensorHook *hook;
    struct gguf_context *meta;
    const int32_t *order;
    int n_ord;
    int overlap;
    int n_pref, n_skip;
    int next_idx;  /* guarded by g_pf_mu: workers steal the next tensor */
    int workers;   /* mode3 producer count (TESS_PF_WORKERS, default 4) */
    void *thread_handle; /* HANDLE on Win32, pthread_t* elsewhere (mode3) */
} PfCtx;
static void pf_bump(PfCtx *ctx, int pref) {
    pf_mutex_lock(&g_pf_mu);
    if (pref) ctx->n_pref++; else ctx->n_skip++;
    pf_mutex_unlock(&g_pf_mu);
}
/* Load+stream ONE tensor (order index a) into the tmap cache. Safe to call
 * concurrently for distinct a: load_pack_tensor reads the mmap'd pack only
 * (per-call stack reader), tmp/sink are per-call, and every shared update
 * (PF gate, tmap, GearShift entry ops, counters) takes its lock. */
static void pf_one(PfCtx *ctx, int a) {
    TensorHook *hook = ctx->hook;
    struct gguf_context *meta = ctx->meta;
    {
        int64_t i = ctx->order[a];
        const char *nm = gguf_get_tensor_name(meta, i);
        if (!nm) { pf_bump(ctx, 0); return; }
        enum ggml_type ty = (enum ggml_type)gguf_get_tensor_type(meta, i);
        uint32_t csz = cell_size_of(ty);
        if (ctx->overlap) {
            pf_mutex_lock(&g_pf_mu);
            if (g_pf_state[a] == PF_DIRECT) { pf_mutex_unlock(&g_pf_mu); pf_bump(ctx, 0); return; }
            void *ex = g_pf_sink ? g_pf_sink[a] : NULL;
            if (ex) g_pf_state[a] = PF_READY;
            else g_pf_state[a] = PF_LOADING;
            pf_mutex_unlock(&g_pf_mu);
            if (ex) { pf_bump(ctx, 0); return; }
        } else if (!csz || (g_pf_sink && g_pf_sink[a]) || tmap_find(hook, nm)) { pf_bump(ctx, 0); return; }
        const int64_t *ne = gguf_get_tensor_ne(meta, i);
        uint64_t elems = 1;
        for (int d = 0; d < 4; d++) if (ne[d] > 0) elems *= (uint64_t)ne[d];
        uint64_t cells = elems / (uint64_t)ggml_blck_size(ty);
        size_t need = (size_t)(cells * csz);
        uint8_t *sink = NULL;
        GsDst *dst2 = NULL;
        int ok = 0;
        if (need && csz) {
            sink = (uint8_t *)malloc(need);
            if (sink) {
                /* decode straight into the cache sink: no tmp buffer, no
                 * tmp->sink copy (gs stream below is src==dst no-op). */
                int rc = load_pack_tensor(hook, nm, csz, cells, sink);
                if (rc > 0) {
                    dst2 = (GsDst *)malloc(sizeof(GsDst));
                    if (dst2) {
                        dst2->dst = sink; dst2->need = need;
                        bridge_sync_init();
                        pf_mutex_lock(&g_gs_mu);
                        gs_set_dest(&g_gs, nm, gs_dest_memcpy, dst2, NULL);
                        int src = gs_stream_from(&g_gs, nm, sink, need);
                        pf_mutex_unlock(&g_gs_mu);
                        ok = (src == 0);
                    }
                }
            }
        }
        if (!ok) { /* onion etc: direct path later (callback) */
            free(sink); free(dst2);
            if (ctx->overlap) {
                pf_mutex_lock(&g_pf_mu);
                if (g_pf_state[a] == PF_LOADING) g_pf_state[a] = PF_FAILED;
                pf_mutex_unlock(&g_pf_mu);
            }
            pf_bump(ctx, 0);
            return;
        }
        /* LAB5: publish into the tensor's own slot; callback reads slot.
         * (slot writes under g_pf_mu in both modes — mode2 sync runs
         * before the callback, mode3 races it) */
        pf_mutex_lock(&g_pf_mu);
        if (g_pf_sink) g_pf_sink[a] = sink;
        g_pf_state[a] = PF_READY;
        pf_mutex_unlock(&g_pf_mu);
        pf_bump(ctx, 1);
    }
}
/* Worker loop: steal the next priority index under g_pf_mu, load it outside
 * the lock. One worker = the old sequential pf_run; N workers (mode3,
 * TESS_PF_WORKERS) decode distinct tensors in parallel — completion order
 * differs, cache contents and PF gate semantics do not. */
static void pf_run(PfCtx *ctx) {
    for (;;) {
        pf_mutex_lock(&g_pf_mu);
        int a = ctx->next_idx++;
        if (a < ctx->n_ord) { /* fibo_rail phase check for this claim slot */
            uint32_t pos = (uint32_t)a % FIBO_RAIL_RING72;
            uint16_t c72 = (uint16_t)(pos ? (FIBO_RAIL_RING72 - pos) : FIBO_RAIL_RING72);
            if (fibo_rail_ready(c72, (uint16_t)(pos * FIBO_RAIL_DEG_STEP))) g_fibo_checked++;
            else g_fibo_failed++;
        }
        pf_mutex_unlock(&g_pf_mu);
        if (a >= ctx->n_ord) break;
        if (fibo_gate_on()) { /* LAB6: wait for event-clock phase == slot angle */
            uint16_t want = (uint16_t)(((uint32_t)a % FIBO_RAIL_RING72) * FIBO_RAIL_DEG_STEP);
            double t0 = now_ms();
            for (;;) {
                pf_mutex_lock(&g_pf_mu);
                uint16_t cur = fibo_tick_to_rail_deg(g_fibo_tick);
                int ready = rail_sync_ready(cur, want);
                pf_mutex_unlock(&g_pf_mu);
                if (ready) { pf_mutex_lock(&g_pf_mu); g_fibo_gated++; pf_mutex_unlock(&g_pf_mu); break; }
                if (now_ms() - t0 >= 20.0) { pf_mutex_lock(&g_pf_mu); g_fibo_bypass++; pf_mutex_unlock(&g_pf_mu); break; }
                pf_mutex_lock(&g_pf_mu); g_fibo_waitspins++; pf_mutex_unlock(&g_pf_mu);
                pf_sleep_ms(1);
            }
        }
        pf_one(ctx, a);
        pf_mutex_lock(&g_pf_mu); g_fibo_tick++; pf_mutex_unlock(&g_pf_mu); /* event clock */
    }
}
#ifdef _WIN32
static DWORD WINAPI pf_thread_proc(LPVOID p) { pf_run((PfCtx *)p); return 0; }
static void *pf_thread_start(PfCtx *ctx) {
    return (void *)CreateThread(NULL, 0, pf_thread_proc, ctx, 0, NULL);
}
static void pf_thread_join(void *handle) {
    if (!handle) return;
    WaitForSingleObject((HANDLE)handle, INFINITE);
    CloseHandle((HANDLE)handle);
}
#else
static void *pf_thread_proc(void *p) { pf_run((PfCtx *)p); return NULL; }
static void *pf_thread_start(PfCtx *ctx) {
    pthread_t *t = (pthread_t *)malloc(sizeof(pthread_t));
    if (!t) return NULL;
    if (pthread_create(t, NULL, pf_thread_proc, ctx) != 0) { free(t); return NULL; }
    return t;
}
static void pf_thread_join(void *handle) {
    if (!handle) return;
    pthread_join(*(pthread_t *)handle, NULL);
    free(handle);
}
#endif

/* llama callback: fill tensor data from .tesspack. */
static void provide_tensor_impl(struct ggml_tensor *t, void *ud, uint8_t *dst_override) {
    TensorHook *h = (TensorHook *)ud;
    const char *name = ggml_get_name(t);
    size_t need = (size_t)ggml_nbytes(t);
    uint8_t *dst = dst_override ? dst_override : (uint8_t *)t->data;

    if (getenv("TESS_DEBUG_TENSORS"))
        fprintf(stderr, "  [cb] %s need=%zu type=%d\n", name ? name : "(null)", need, (int)t->type);
    if (!name || name[0] == '\0' || need == 0) {
        if (dst && need) memset(dst, 0, need);
        h->n_zero++;
        return;
    }

    /* ── ONION path: f16/f32 blob → direct or convert ── */
    {
        const uint8_t *onion_data = NULL;
        uint32_t onion_sz = 0;
        int onion_found = 0, time_absent = 0;
        uint32_t serve_t = bridge_time_t();
        if (serve_t > 0) {
            uint64_t off; uint32_t sz;
            if (tess_pack_resolve_time(h->pi, name, 0xFFFFFFFFu, serve_t, &off, &sz) == 0) {
                if (sz == 0) time_absent = 1; /* absent at t: never serve t0 stale */
                else { onion_data = h->pi->base + off; onion_sz = sz; onion_found = 1; }
            }
        }
        if (!onion_found && !time_absent && serve_t == 0 &&
            tess_pack_find_onion(h->pi, name, &onion_data, &onion_sz) == 0) onion_found = 1;
        if (onion_found) {
            uint32_t n_elems = (uint32_t)ggml_nelements(t);
            if (t->type == GGML_TYPE_F32 && onion_sz == n_elems * 2) {
                const uint16_t *f16 = (const uint16_t *)onion_data;
                float *f32 = (float *)dst;
                for (uint32_t k = 0; k < n_elems; k++)
                    f32[k] = fp16_to_float(f16[k]);
                h->n_pack++; h->b_pack += need;
                te_note(h, name, dst);
                if (h->n_pack <= 5)
                    fprintf(stderr, "  [bridge] ONION %s (f16→f32 %u elems)\n", name, n_elems);
                return;
            }
            if (onion_sz == need) {
                memcpy(dst, onion_data, need);
                h->n_pack++; h->b_pack += need;
                te_note(h, name, dst);
                if (h->n_pack <= 5)
                    fprintf(stderr, "  [bridge] ONION %s (%u bytes)\n", name, onion_sz);
                return;
            }
            fprintf(stderr, "  [bridge] ONION-SIZE-MISMATCH %s: pack=%u need=%zu\n",
                    name, onion_sz, need);
        }
    }

    uint32_t csz = cell_size_of(t->type);
    uint64_t total_cells = (csz == 0) ? 0
        : (uint64_t)ggml_nelements(t) / ggml_blck_size(t->type);
    if (csz != 0 && total_cells * csz == need) {
        /* GearShift route first when enabled; falls through to direct load on failure */
        if (gs_try_route(h, name, dst, need, csz, total_cells, dst_override != NULL)) {
            h->n_pack++; h->b_pack += need;
            return;
        }
        double t0 = now_ms();
        int rc = load_pack_tensor(h, name, csz, total_cells, dst);
        h->ms_pack += now_ms() - t0;
        if (rc > 0) {
            h->n_pack++; h->b_pack += need;
            hook_note_loaded(h, name, dst, dst_override != NULL);
            return;
        }
        /* weight-tying: output.weight not in GGUF (Qwen3).
         * REROUTE: patch t->type to the embedding type + share its pointer.
         * Same data, same kernel — octa-tetra compound principle. */
        /* ── WEIGHT-TYING path: share raw blocks with token_embd.weight. ── */
        if (strcmp(name, "output.weight") == 0) {
            void *tied = h->te_data ? h->te_data : pf_slot_buf("token_embd.weight"); /* hook-owned partner, then its pf slot, then tmap fallback */
            if (!tied) tied = tmap_find(h, "token_embd.weight");
            if (tied) {
                /* Verify dimensions match: output.weight may be transposed vs token_embd.
                 * If ne[0] differs, shared pointer reads data with wrong layout. */
                int64_t ow_ne0 = t->ne[0], ow_ne1 = t->ne[1];
                int64_t te_ne0 = -1, te_ne1 = -1;
                if (h->gguf_meta) {
                    int64_t te_idx = gguf_find_tensor(h->gguf_meta, "token_embd.weight");
                    if (te_idx >= 0) {
                        const int64_t *te_ne = gguf_get_tensor_ne(h->gguf_meta, te_idx);
                        te_ne0 = te_ne[0]; te_ne1 = te_ne[1];
                    }
                }
                if (ow_ne0 == te_ne0 && ow_ne1 == te_ne1) {
                    /* round155: copy instead of sharing t->data. Sharing the
                     * pointer corrupts llama's buffer ownership (access
                     * violation at context init on LFM, whose output.weight
                     * is the patched tied head). Same dims+type => same bytes. */
                    memcpy(dst, tied, need);
                    h->n_pack++; h->b_pack += need;
                    hook_note_loaded(h, name, dst, dst_override != NULL);
                    fprintf(stderr, "  [bridge] TIED-%s %s -> copied tied blocks (%zu bytes)\n",
                            ggml_type_name(t->type), name, need);
                    return;
                }
                fprintf(stderr, "  [bridge] TIED-%s %s DIM-MISMATCH: ow=[%lld,%lld] te=[%lld,%lld] -> fallback\n",
                        ggml_type_name(t->type), name, (long long)ow_ne0, (long long)ow_ne1,
                        (long long)te_ne0, (long long)te_ne1);
            }
            fprintf(stderr, "  [bridge] TIED-%s %s - token_embd not loaded yet!\n",
                    ggml_type_name(t->type), name);
        }

        /* ── RESIDUAL path: table-driven redirect ── */
        {
            const TESS_ResidualEntry *re = tess_pack_find_residual(h->pi, name);
            if (re) {
                uint32_t n_elems = (uint32_t)ggml_nelements(t);
                int written = tess_pack_apply_residual(h->pi, re, n_elems, dst);
                if (written > 0) {
                    h->n_pack++; h->b_pack += written;
                    te_note(h, name, dst);
                    fprintf(stderr, "  [bridge] RESIDUAL %s → %s (transform=%u, %d bytes)\n",
                            name, re->src, re->transform, written);
                    return;
                }
                fprintf(stderr, "  [bridge] RESIDUAL-FAIL %s (written=%d)\n", name, written);
            }
        }
        if (rc != -1 && rc != -4)
            fprintf(stderr, "  [bridge] PACK-FAIL %s rc=%d\n", name, rc);
    }

    /* name-dedup: an earlier load of this name sits in the cache. Take the
     * VALUE (memcpy into this tensor's own buffer), never the registry
     * pointer — t->data adoption breaks llama buffer ownership (round155
     * tied lesson) and made tmap a pointer-assigning central registry.
     * tmap is now cache-only: name -> owned bytes, values copied out. */
    {
        void *dup = pf_slot_buf(name); /* LAB5: own slot first */
        if (!dup) dup = tmap_find(h, name);
        if (dup) { memcpy(dst, dup, need); h->n_pack++; h->b_pack += need; return; }
    }

    /* ── GGUF FALLBACK: read tensor data from mmap'd GGUF ── */
    if (h->gguf_mmap && h->gguf_meta) {
        int64_t tid = gguf_find_tensor(h->gguf_meta, name);
        if (tid >= 0) {
            size_t data_off = gguf_get_data_offset(h->gguf_meta);
            size_t t_off    = gguf_get_tensor_offset(h->gguf_meta, tid);
            size_t t_sz     = (size_t)ggml_nbytes(t);
            /* patched-meta tensors (output.weight) have no file offset:
             * bounds-check before memcpy (round158 crash guard) */
            if (data_off + t_off + t_sz > h->gguf_size) {
                fprintf(stderr, "  [bridge] GGUF-FALLBACK-SKIP %s (off %zu+%zu+%zu > file %zu)\n",
                        name, data_off, t_off, t_sz, h->gguf_size);
            } else {
            const uint8_t *src = h->gguf_mmap + data_off + t_off;
            memcpy(dst, src, t_sz);
            h->n_pack++; h->b_pack += t_sz;
            te_note(h, name, dst);
            fprintf(stderr, "  [bridge] GGUF-FALLBACK %s (%zu bytes)\n", name, t_sz);
            return;
            }
        }
        if (h->n_zero < 15)
            fprintf(stderr, "  [bridge] GGUF-MISS %s (tid=%lld)\n", name, (long long)tid);
    } else {
        if (h->n_zero < 5)
            fprintf(stderr, "  [bridge] NO-GGUF-FALLBACK %s (mmap=%p meta=%p)\n", name,
                    (void*)h->gguf_mmap, (void*)h->gguf_meta);
    }

    /* optional tensors (scale/input_scale = identity) */
    memset(dst, 0, need);
    const char *nm = name;
    size_t nl = strlen(nm);
    if ((nl >= 6 && strcmp(nm + nl - 6, ".scale") == 0) ||
        (nl >= 13 && strcmp(nm + nl - 13, ".input_scale") == 0)) {
        for (size_t k = 0; k + 4 <= need; k += 4)
            *(float *)(dst + k) = 1.0f;
    }
    /* rope_freqs.weight: pre-computed rotary frequencies (base^(-2i/n_rot)) */
    if (strcmp(name, "rope_freqs.weight") == 0) {
        int n_f32 = (int)(need / sizeof(float));
        int n_rot = n_f32 * 2;
        float base = 10000.0f;
        if (h->gguf_meta) {
            int64_t kv_idx = gguf_find_key(h->gguf_meta, "llama.rope.freq_base");
            if (kv_idx < 0) kv_idx = gguf_find_key(h->gguf_meta, "rope.freq_base");
            if (kv_idx >= 0) base = gguf_get_val_f32(h->gguf_meta, kv_idx);
            kv_idx = gguf_find_key(h->gguf_meta, "llama.rope.dimension_count");
            if (kv_idx < 0) kv_idx = gguf_find_key(h->gguf_meta, "rope.dimension_count");
            if (kv_idx >= 0) n_rot = (int)gguf_get_val_u32(h->gguf_meta, kv_idx);
            if (n_rot > 0) n_f32 = n_rot / 2;
        }
        for (int i = 0; i < n_f32; i++) {
            ((float *)dst)[i] = powf(base, -2.0f * (float)i / (float)n_rot);
        }
        h->n_pack++; h->b_pack += need;

        fprintf(stderr, "  [bridge] ROPE-FREQS %s (%d floats, base=%.1f, n_rot=%d)\n", name, n_f32, base, n_rot);
        return;
    }
    if (h->n_zero < 10 || h->n_zero % 200 == 0)
        fprintf(stderr, "  [bridge] ZERO [%u] %s type=%u bytes=%llu\n", h->n_zero, name, (unsigned)t->type, (unsigned long long)need);
    h->n_zero++;
}

/* round158: device-buffer staging wrapper (the init_from_user limit fix, on
 * the bridge side instead of forking llama.cpp): when the tensor's buffer is
 * not host memory (CUDA/Vulkan device), fill a malloc staging buffer via the
 * impl, then upload with ggml_backend_tensor_set. token_embd staging is kept
 * alive (leaked on purpose) because the tied output.weight path reads it
 * through the tensor map later in the same load. */
static void provide_tensor(struct ggml_tensor *t, void *ud) {
    if (!t->buffer || ggml_backend_buffer_is_host(t->buffer)) {
        provide_tensor_impl(t, ud, NULL);
        return;
    }
    size_t need = (size_t)ggml_nbytes(t);
    const char *name = ggml_get_name(t);
    uint8_t *staging = (uint8_t *)malloc(need ? need : 1);
    if (!staging) { fprintf(stderr, "  [bridge] FATAL staging malloc %zu for %s\n", need, name); return; }
    provide_tensor_impl(t, ud, staging);
    ggml_backend_tensor_set(t, staging, 0, need);
    if (name && strcmp(name, "token_embd.weight") == 0) {
        fprintf(stderr, "  [bridge] STAGED-KEEP %s (%zu bytes, device upload)\n", name, need);
        return;  /* keep alive for tied output.weight */
    }
    free(staging);
}

/* ── inference run ── */
typedef struct {
    float       *logits;
    int          n_dumps;
    int          n_vocab;
    llama_token *toks;
    int          n_toks;
    double       prompt_ms;
    double       gen_ms;
} RunResult;

static void run_result_free(RunResult *r) {
    free(r->logits); r->logits = NULL;
    free(r->toks);   r->toks   = NULL;
}

static int run_session(struct llama_model *model, const char *prompt,
                       int n_gen, RunResult *res) {
    memset(res, 0, sizeof(*res));
    const struct llama_vocab *vocab = llama_model_get_vocab(model);
    if (!vocab) return -1;
    res->n_vocab = llama_vocab_n_tokens(vocab);
    res->n_dumps = n_gen + 1;
    res->logits = (float *)malloc((size_t)res->n_dumps * res->n_vocab * sizeof(float));
    res->toks   = (llama_token *)malloc((size_t)n_gen * sizeof(llama_token));
    if (!res->logits || !res->toks) { run_result_free(res); return -1; }

    struct llama_context_params cp = llama_context_default_params();
    cp.n_batch = 128;
    cp.n_ctx   = 256;
    struct llama_context *ctx = llama_init_from_model(model, cp);
    if (!ctx) { run_result_free(res); return -2; }

    int n_prompt = llama_tokenize(vocab, prompt, (int32_t)strlen(prompt),
                                  NULL, 0, true, false);
    if (n_prompt < 0) n_prompt = -n_prompt;
    if (n_prompt == 0) { llama_free(ctx); run_result_free(res); return -3; }
    llama_token *ptoks = (llama_token *)malloc((size_t)(n_prompt + 8) * sizeof(llama_token));
    int n2 = llama_tokenize(vocab, prompt, (int32_t)strlen(prompt),
                            ptoks, n_prompt + 8, true, false);
    if (n2 < 0 || n2 > n_prompt + 8) { free(ptoks); llama_free(ctx); run_result_free(res); return -3; }
    n_prompt = n2;

    double t0 = now_ms();
    if (llama_decode(ctx, llama_batch_get_one(ptoks, n_prompt)) != 0) {
        free(ptoks); llama_free(ctx); run_result_free(res); return -4;
    }
    res->prompt_ms = now_ms() - t0;
    memcpy(res->logits, llama_get_logits(ctx), (size_t)res->n_vocab * sizeof(float));
    free(ptoks);

    struct llama_sampler *smpl = llama_sampler_chain_init(llama_sampler_chain_default_params());
    llama_sampler_chain_add(smpl, llama_sampler_init_greedy());
    double t_gen = now_ms();
    for (int g = 0; g < n_gen; g++) {
        llama_token tok = llama_sampler_sample(smpl, ctx, -1);
        llama_sampler_accept(smpl, tok);
        res->toks[res->n_toks++] = tok;
        if (tok == llama_vocab_eos(vocab)) break;
        if (llama_decode(ctx, llama_batch_get_one(&tok, 1)) != 0) break;
        memcpy(res->logits + (size_t)res->n_toks * res->n_vocab,
               llama_get_logits(ctx), (size_t)res->n_vocab * sizeof(float));
    }
    res->gen_ms = now_ms() - t_gen;
    res->n_dumps = res->n_toks + 1;

    llama_sampler_free(smpl);
    llama_free(ctx);
    return 0;
}

static int compare_runs(const RunResult *a, const RunResult *b) {
    int pass = 1;
    uint64_t diffs = 0;
    float maxdiff = 0.0f;
    int nd = a->n_dumps < b->n_dumps ? a->n_dumps : b->n_dumps;
    for (int d = 0; d < nd; d++) {
        const float *pa = a->logits + (size_t)d * a->n_vocab;
        const float *pb = b->logits + (size_t)d * b->n_vocab;
        for (int i = 0; i < a->n_vocab; i++) {
            if (pa[i] != pb[i]) {
                diffs++;
                float dd = pa[i] > pb[i] ? pa[i] - pb[i] : pb[i] - pa[i];
                if (dd > maxdiff) maxdiff = dd;
            }
        }
    }
    if (a->n_toks != b->n_toks || diffs != 0) pass = 0;
    for (int i = 0; i < a->n_toks && i < b->n_toks && pass; i++)
        if (a->toks[i] != b->toks[i]) pass = 0;
    printf("  logits: %d positions x %d vocab — diffs=%llu maxdiff=%.6e\n",
           nd, a->n_vocab, (unsigned long long)diffs, maxdiff);
    printf("  tokens: A=%d B=%d %s\n", a->n_toks, b->n_toks,
           pass ? "IDENTICAL" : "MISMATCH");
    return pass && diffs == 0;
}

static void register_cpu_backend(const char *dll_dir) {
    static const char *cpu_plugins[] = {
        "ggml-cpu-zen4.dll", "ggml-cpu-alderlake.dll",
        "ggml-cpu-icelake.dll", "ggml-cpu-sapphirerapids.dll",
        "ggml-cpu-haswell.dll", "ggml-cpu-cannonlake.dll",
        "ggml-cpu-cooperlake.dll", "ggml-cpu-skylakex.dll",
        "ggml-cpu-cascadelake.dll", "ggml-cpu-piledriver.dll",
        "ggml-cpu-ivybridge.dll", "ggml-cpu-sandybridge.dll",
        "ggml-cpu-sse42.dll", NULL
    };
    char dll_path[1024];
    int loaded = 0;
    for (int i = 0; cpu_plugins[i]; i++) {
        snprintf(dll_path, sizeof(dll_path), "%s\\%s", dll_dir, cpu_plugins[i]);
        if (ggml_backend_load(dll_path)) { loaded = 1; break; }
    }
    if (!loaded) {
        printf("  (note: CPU-only backend load failed; falling back to load-all)\n");
        ggml_backend_load_all_from_path(dll_dir);
    }
}

int main(int argc, char **argv) {
    const char *pack_path = (argc > 1) ? argv[1] : "F:\\model\\bonsai-4b-q1_0.tesspack";
    const char *gguf_path = (argc > 2) ? argv[2] : NULL;
    const char *dll_dir   = (argc > 3) ? argv[3] : "I:\\llama\\llama-v040-bin-win-vulkan-x64";
    const char *prompt    = (argc > 4) ? argv[4] : "The capital of France is";
    const char *env_ng    = getenv("TESS_NGEN");
    int n_gen = env_ng ? atoi(env_ng) : 16;
    if (n_gen < 1) n_gen = 1;
    if (n_gen > 256) n_gen = 256;
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);  /* round156: callback logs must survive a crash */

#ifdef _WIN32
    SetDllDirectoryA(dll_dir);
#endif
    llama_backend_init();
    register_cpu_backend(dll_dir);

    /* ── open .tesspack (mmap-only mode: zero malloc) ── */
    TESS_PackIndex pi;
    if (tess_pack_open_mmap(&pi, pack_path) != 0) {
        printf("FAIL: tesspack open %s\n", pack_path); return 1;
    }
    printf("Tesspack Bridge — mmap-only mode (zero malloc, page-fault driven)\n");
    printf("Pack: %s (%u capos, %.1f MB)\n", pack_path, pi.n_capos, (double)pi.file_sz / 1e6);
    {   /* time snapshot + fibo tick angle (ring72: tick t -> (t%72)*5 deg) */
        uint32_t st = bridge_time_t();
        uint16_t ang = fibo_tick_to_rail_deg(st);
        uint16_t sched = (uint16_t)((st % FIBO_RAIL_RING72) * FIBO_RAIL_DEG_STEP);
        printf("Time: TESS_TIME_T=%u t_count=%u events=%u fibo_angle=%u rail_ready=%d\n",
               st, pi.time_t_count, pi.time_event_count, ang,
               (int)rail_sync_ready(ang, sched));
        if (st > 0 && (!pi.time_data || st >= pi.time_t_count)) {
            printf("FAIL: TESS_TIME_T=%u out of range (t_count=%u)\n", st, pi.time_t_count);
            tess_pack_close(&pi); return 1;
        }
    }
    printf("RSS after mmap open: %.1f MB\n", rss_mb());

    /* ── extract embedded GGUF header (for info only) ── */
    uint64_t hdr_sz = 0;
    const uint8_t *hdr_bytes = tess_pack_get_gguf_header(&pi, &hdr_sz);
    if (hdr_bytes && hdr_sz > 0) {
        printf("Embedded GGUF header: %llu bytes\n", (unsigned long long)hdr_sz);
    } else {
        printf("NOTE: no embedded GGUF header in pack\n");
    }

    /* Write a complete GGUF file for the DLL parser.
     * The DLL's gguf_init_from_file needs the FULL file (not just the header)
     * because it reads tensor info section which references data offsets within
     * the full file. We write: header bytes + seek to original GGUF size with
     * a sparse temp file (OS only allocates the metadata, not tensor data). */
    char tmp_gguf[MAX_PATH];
    tmp_gguf[0] = '\0';

    const char *phase = getenv("TESS_PHASE");
    int run_both = (!phase || strcmp(phase, "both") == 0);

    RunResult ra; memset(&ra, 0, sizeof(ra));
    RunResult rb; memset(&rb, 0, sizeof(rb));
    double loadA_ms = 0.0, loadB_ms = 0.0;

    /* ── Phase A: baseline (only if GGUF provided) ── */
    if (gguf_path && (run_both || (phase && strcmp(phase, "plain") == 0))) {
        printf("GGUF: %s (baseline)\n", gguf_path);
        double t0 = now_ms();
        struct llama_model_params mp = llama_model_default_params();
        /* TESS_NGPU_A: same-backend GPU-vs-GPU proof (default 0 = CPU baseline) */
        const char *env_ngpu_a = getenv("TESS_NGPU_A");
        mp.n_gpu_layers = env_ngpu_a ? atoi(env_ngpu_a) : 0;
        struct llama_model *mA = llama_model_load_from_file(gguf_path, mp);
        if (!mA) { printf("FAIL: phase A model load\n"); return 1; }
        loadA_ms = now_ms() - t0;
        printf("Phase A (plain GGUF): load %.1f ms\n", loadA_ms);
        if (run_session(mA, prompt, n_gen, &ra) != 0) {
            printf("FAIL: phase A session\n"); return 1;
        }
        printf("Phase A: prompt eval %.1f ms | gen %d tok in %.1f ms = %.2f tok/s\n",
               ra.prompt_ms, ra.n_toks, ra.gen_ms,
               ra.gen_ms > 0 ? ra.n_toks * 1000.0 / ra.gen_ms : 0.0);
        llama_model_free(mA);
    }

    if (phase && strcmp(phase, "plain") == 0) {
        printf("\n(TESS_PHASE=plain — bridge skipped)\n");
        run_result_free(&ra);
        tess_pack_close(&pi);
        return 0;
    }

    /* ── Phase B: bridge from .tesspack ── */
    printf("Phase B: bridge from .tesspack\n");

    struct gguf_init_params gip = { /*.no_alloc =*/ true, /*.ctx =*/ NULL };
    struct gguf_context *meta = NULL;

    if (gguf_path) {
        meta = gguf_init_from_file(gguf_path, gip);
        if (!meta) {
            printf("FAIL: gguf_init_from_file(%s)\n", gguf_path);
            tess_pack_close(&pi); return 1;
        }
        printf("  metadata from GGUF: %s\n", gguf_path);
    } else if (hdr_bytes && hdr_sz > 0) {
        snprintf(tmp_gguf, sizeof(tmp_gguf), "%s\\tesspack_bridge_hdr.tmp",
                 getenv("TEMP") ? getenv("TEMP") : ".");
        FILE *tf = fopen(tmp_gguf, "wb");
        if (!tf) { printf("FAIL: tmp create\n"); tess_pack_close(&pi); return 1; }
        fwrite(hdr_bytes, 1, (size_t)hdr_sz, tf);
        uint64_t pad_to = hdr_sz + (1024ULL * 1024 * 1024);
        _fseeki64(tf, (long)(pad_to - 1), SEEK_SET);
        fputc(0, tf);
        fclose(tf);
        meta = gguf_init_from_file(tmp_gguf, gip);
        if (!meta) {
            printf("FAIL: gguf_init_from_file on sparse tmp (header=%llu B)\n",
                   (unsigned long long)hdr_sz);
            remove(tmp_gguf);
            tess_pack_close(&pi); return 1;
        }
        printf("  metadata from embedded header (sparse tmp)\n");
    } else {
        printf("FAIL: no GGUF and no embedded header\n");
        tess_pack_close(&pi); return 1;
    }

     /* Patch gguf_context: add output.weight with the embedding type if tied. */
    {
        int64_t idx_te = gguf_find_tensor(meta, "token_embd.weight");
        int64_t idx_ow = gguf_find_tensor(meta, "output.weight");
        if (idx_te >= 0 && idx_ow < 0) {
            /* weight-tied model: output.weight not in GGUF -> add source type */
            const int64_t *ne = gguf_get_tensor_ne(meta, idx_te);
            enum ggml_type tied_type = (enum ggml_type)gguf_get_tensor_type(meta, idx_te);
            /* count actual dims (ne[3] and ne[2] may be 1) */
            int ndims = 1;
            if (ne[1] > 1) ndims = 2;
            if (ne[2] > 1) ndims = 3;
            if (ne[3] > 1) ndims = 4;

            struct ggml_init_params gp = { .mem_size = 4096, .mem_buffer = NULL, .no_alloc = true };
            struct ggml_context *gctx = ggml_init(gp);
            struct ggml_tensor *tw;
            if (ndims == 2)
                tw = ggml_new_tensor_2d(gctx, tied_type, ne[0], ne[1]);
            else if (ndims == 3)
                tw = ggml_new_tensor_3d(gctx, tied_type, ne[0], ne[1], ne[2]);
            else if (ndims == 4)
                tw = ggml_new_tensor_4d(gctx, tied_type, ne[0], ne[1], ne[2], ne[3]);
            else
                tw = ggml_new_tensor_1d(gctx, tied_type, ne[0]);
            ggml_set_name(tw, "output.weight");
            gguf_add_tensor(meta, tw);
            printf("  [bridge] patched gguf: added output.weight as %s (%dD, [%lld,%lld,%lld])\n",
                   ggml_type_name(tied_type), ndims,
                   (long long)ne[0], (long long)ne[1], (long long)ne[2]);
            ggml_free(gctx);
        } else if (idx_ow >= 0) {
            printf("  [bridge] output.weight already in gguf (idx=%lld, type=%d)\n",
                   (long long)idx_ow, (int)gguf_get_tensor_type(meta, idx_ow));
        }
    }

    TensorHook hook; memset(&hook, 0, sizeof(hook));
    pf_mutex_init(&hook.tmap_lock);
    hook.pi = &pi;
    hook.gguf_meta = meta;

    /* mmap the original GGUF for fallback data reads */
    {
#ifdef _WIN32
        HANDLE hf = CreateFileA(gguf_path, GENERIC_READ, FILE_SHARE_READ,
                                NULL, OPEN_EXISTING, 0, NULL);
        if (hf != INVALID_HANDLE_VALUE) {
            LARGE_INTEGER fsz;
            GetFileSizeEx(hf, &fsz);
            hook.gguf_size = (uint64_t)fsz.QuadPart;
            HANDLE hm = CreateFileMappingA(hf, NULL, PAGE_READONLY, 0, 0, NULL);
            if (hm) {
                hook.gguf_mmap = (const uint8_t *)MapViewOfFile(hm, FILE_MAP_READ, 0, 0, 0);
                CloseHandle(hm);
            }
            CloseHandle(hf);
        }
#else
        struct stat st;
        if (stat(gguf_path, &st) == 0) {
            hook.gguf_size = (uint64_t)st.st_size;
            int fd = open(gguf_path, O_RDONLY);
            if (fd >= 0) {
                hook.gguf_mmap = mmap(NULL, hook.gguf_size, PROT_READ, MAP_PRIVATE, fd, 0);
                if (hook.gguf_mmap == MAP_FAILED) hook.gguf_mmap = NULL;
                close(fd);
            }
        }
#endif
        if (hook.gguf_mmap)
            printf("  [bridge] GGUF fallback: mmap'd %s (%.1f MB)\n", gguf_path, hook.gguf_size / 1e6);
    }

    /* round158: llama may request output.weight BEFORE token_embd.weight
     * (patched tied head, observed on LFM). Preload token_embd into the
     * tensor map so the tied path finds it regardless of callback order.
     * Allocation intentionally leaked (process-lifetime cache). */
    {
        int64_t te_idx = gguf_find_tensor(meta, "token_embd.weight");
        if (te_idx >= 0 && !hook.te_data) {
            enum ggml_type te_type = (enum ggml_type)gguf_get_tensor_type(meta, te_idx);
            const int64_t *te_ne = gguf_get_tensor_ne(meta, te_idx);
            uint64_t elems = 1;
            for (int d = 0; d < 4; d++) if (te_ne[d] > 0) elems *= (uint64_t)te_ne[d];
            uint32_t csz = cell_size_of(te_type);
            uint64_t cells = csz ? elems / (uint64_t)ggml_blck_size(te_type) : 0;
            size_t need = (size_t)(cells * csz);
            if (csz && need) {
                uint8_t *buf = (uint8_t *)malloc(need);
                int rc = buf ? load_pack_tensor(&hook, "token_embd.weight", csz, cells, buf) : -99;
                if (rc > 0) {
                    hook.te_data = buf; /* owned preload field (tied consumer), not a registry entry */
                    fprintf(stderr, "  [bridge] PRELOAD token_embd.weight (%zu bytes, rc=%d)\n", need, rc);
                } else {
                    fprintf(stderr, "  [bridge] PRELOAD token_embd.weight FAILED rc=%d\n", rc);
                    free(buf);
                }
            }
        }
    }

    /* TESS_GEARSHIFT=2: priority-ordered GearShift PREFETCH (synchronous).
     * TESS_GEARSHIFT=3: same order, but pf_run runs on producer thread(s)
     * (TESS_PF_WORKERS, default 4) WHILE init_from_user consumes via the
     * callback (PF gate in gs_try_route): callback waits only on a tensor a
     * producer is currently loading, claims PF_DIRECT for pending ones.
     * GearLock-side priority = loader need order (token_embd/output first,
     * then ascending blk layer; recorded on each GSEntry.priority).
     * Cost: one extra copy per tensor (unchanged). */
    static PfCtx pf_ctx;
    static void *pf_handles[8];
    static int pf_nhandles = 0;
    double pf_t0 = 0;
    int pf_mode = 0;
    {
        const char *egs = getenv("TESS_GEARSHIFT");
        int gsmode = egs ? atoi(egs) : 0;
        if (gsmode == 2 || gsmode == 3) {
            pf_mode = gsmode;
            bridge_sync_init();
            g_gs_on = 1;
            if (g_gs.n_entries == 0) gs_init(&g_gs);
            pf_t0 = now_ms();
            int64_t nt = gguf_get_n_tensors(meta);
            static int32_t order[4096];
            int n_ord = 0;
            for (int64_t i = 0; i < nt && n_ord < 4096; i++) {
                const char *nm = gguf_get_tensor_name(meta, i);
                if (!nm) continue;
                float prio = 0.5f;
                uint32_t layer = 0;
                if (strcmp(nm, "token_embd.weight") == 0 || strcmp(nm, "output.weight") == 0) prio = 1.0f;
                else if (strncmp(nm, "blk.", 4) == 0) { layer = (uint32_t)atoi(nm + 4); prio = 0.9f - layer * 0.001f; }
                if (gs_register(&g_gs, nm, layer) == 0) {
                    GSEntry *e = gs_find(&g_gs, nm);
                    if (e) e->priority = prio;
                    order[n_ord++] = (int32_t)i;
                }
            }
            /* insertion sort by priority desc (n small at load) */
            for (int a = 1; a < n_ord; a++) {
                int32_t key = order[a];
                const char *kn = gguf_get_tensor_name(meta, key);
                float kp = gs_find(&g_gs, kn) ? gs_find(&g_gs, kn)->priority : 0.0f;
                int b = a - 1;
                while (b >= 0) {
                    const char *bn = gguf_get_tensor_name(meta, order[b]);
                    float bp = gs_find(&g_gs, bn) ? gs_find(&g_gs, bn)->priority : 0.0f;
                    if (bp >= kp) break;
                    order[b + 1] = order[b]; b--;
                }
                order[b + 1] = key;
            }
            printf("  [gearshift] PREFETCH order (first 8):");
            for (int a = 0; a < n_ord && a < 8; a++)
                printf(" %s", gguf_get_tensor_name(meta, order[a]));
            printf("\n");
            memset(&pf_ctx, 0, sizeof(pf_ctx));
            pf_ctx.hook = &hook;
            pf_ctx.meta = meta;
            pf_ctx.order = order;
            pf_ctx.n_ord = n_ord;
            pf_ctx.overlap = (gsmode == 3);
            if (gsmode == 2 || gsmode == 3) { /* LAB5: slots exist in both modes */
                g_pf_names = (const char **)malloc(sizeof(char *) * (n_ord ? n_ord : 1));
                g_pf_state = (uint8_t *)calloc(n_ord ? n_ord : 1, 1);
                g_pf_sink = (void **)calloc(n_ord ? n_ord : 1, sizeof(void *));
                for (int a = 0; a < n_ord; a++)
                    g_pf_names[a] = gguf_get_tensor_name(meta, order[a]);
                g_pf_n = n_ord;
            }
            if (gsmode == 3) {
                g_pf_active = 1;
                /* N producer workers steal tensors from the same priority
                 * order (TESS_PF_WORKERS, default 4, clamp 1..8; =1 is the
                 * original single-producer mode3). */
                {
                    const char *ew = getenv("TESS_PF_WORKERS");
                    int nwork = ew ? atoi(ew) : 4;
                    if (nwork < 1) nwork = 1;
                    if (nwork > 8) nwork = 8;
                    pf_ctx.workers = nwork;
                    pf_nhandles = 0;
                    for (int w = 0; w < nwork; w++) {
                        void *h = pf_thread_start(&pf_ctx);
                        if (h) pf_handles[pf_nhandles++] = h;
                    }
                }
                if (pf_nhandles > 0) {
                    printf("  [gearshift] PREFETCH OVERLAP started (%d producer workers, mode3)\n", pf_nhandles);
                } else {
                    printf("  [gearshift] PREFETCH OVERLAP thread FAILED - running sync\n");
                    g_pf_active = 0;
                    pf_ctx.overlap = 0;
                    pf_ctx.next_idx = 0;
                    pf_run(&pf_ctx);
                }
            } else {
                pf_run(&pf_ctx);
            }
            if (gsmode == 2 || pf_nhandles == 0) {
                printf("  [gearshift] PREFETCH done entries=%d prefetched=%d skipped=%d fibo=%u/%u gate=%d gated=%u bypass=%u spins=%u in %.1f ms\n",
                       g_gs.n_entries, pf_ctx.n_pref, pf_ctx.n_skip, g_fibo_checked, g_fibo_failed,
                       fibo_gate_on(), g_fibo_gated, g_fibo_bypass, g_fibo_waitspins, now_ms() - pf_t0);
            }
            fflush(stdout);
        }
    }

    double t0 = now_ms();
    struct llama_model_params mpB = llama_model_default_params();
    /* round157: TESS_NGPU / TESS_BUFT experiment knobs.
     * buft=cpu (default): all tensors host CPU buffers, callback memcpy works.
     * buft=host: GPU device host-mapped buffers (t->data stays host-writable,
     *   compute on GPU) - no llama fork patch needed if the backend allows it.
     * buft=none: backend defaults (device buffers; callback memcpy unsafe). */
    const char *env_gpu = getenv("TESS_NGPU");
    const char *env_buft = getenv("TESS_BUFT");
    mpB.n_gpu_layers = env_gpu ? atoi(env_gpu) : 0;
    static struct llama_model_tensor_buft_override ovr[2];
    ovr[0].pattern = ".*";
    ovr[0].buft = NULL;
    ovr[1].pattern = NULL;
    if (!env_buft || strcmp(env_buft, "cpu") == 0) {
        ovr[0].buft = ggml_backend_cpu_buffer_type();
    } else if (strcmp(env_buft, "host") == 0) {
        ggml_backend_dev_t dev = ggml_backend_dev_by_type(GGML_BACKEND_DEVICE_TYPE_GPU);
        if (dev) ovr[0].buft = ggml_backend_dev_host_buffer_type(dev);
        if (!ovr[0].buft) fprintf(stderr, "[bridge] WARN: no GPU host buft, falling back to CPU\n");
        if (!ovr[0].buft) ovr[0].buft = ggml_backend_cpu_buffer_type();
    }
    if (ovr[0].buft) mpB.tensor_buft_overrides = ovr;
    fprintf(stderr, "  [bridge] params: n_gpu_layers=%d buft=%s\n", mpB.n_gpu_layers,
            env_buft ? env_buft : "cpu");

    struct llama_model *mB = llama_model_init_from_user(meta, provide_tensor,
                                                        &hook, mpB);
    if (pf_nhandles > 0) { /* mode3: producers may still fill the tail cache */
        for (int w = 0; w < pf_nhandles; w++) pf_thread_join(pf_handles[w]);
        int nwork_done = pf_nhandles;
        pf_nhandles = 0;
        g_pf_active = 0;
        printf("  [gearshift] PREFETCH OVERLAP done entries=%d prefetched=%d skipped=%d workers=%d fibo=%u/%u gate=%d gated=%u bypass=%u spins=%u producer %.1f ms\n",
               g_gs.n_entries, pf_ctx.n_pref, pf_ctx.n_skip, nwork_done, g_fibo_checked, g_fibo_failed,
               fibo_gate_on(), g_fibo_gated, g_fibo_bypass, g_fibo_waitspins, now_ms() - pf_t0);
        fflush(stdout);
    }
    if (!mB) {
        printf("FAIL: phase B model init (pack=%u zero=%u errors=%u)\n",
               hook.n_pack, hook.n_zero, hook.errors);
        gguf_free(meta); tess_pack_close(&pi); return 1;
    }
    loadB_ms = now_ms() - t0;
    printf("Phase B (bridge): load %.1f ms  RSS=%.1f MB\n", loadB_ms, rss_mb());
    printf("  callback: pack=%u tensors (%.1f MB, %.1f ms) | zero=%u | errors=%u\n",
           hook.n_pack, hook.b_pack / 1e6, hook.ms_pack,
           hook.n_zero, hook.errors);
    if (g_gs_on == 1) {
        printf("  [gearshift] routed=%u failed=%u entries=%d streamed=%u errors=%u\n",
               g_gs_routed, g_gs_failed, g_gs.n_entries, g_gs.n_streamed, g_gs.n_errors);
        gs_stats(&g_gs, stdout);
    }

    /* geo_gpu_pipeline wire-in (opt-in TESS_PIPELINE=1): after the pack has
     * served every tensor, build the DRamTile PointIndex over the pack mmap
     * (checksums over real bytes), run one spine/GearLock tick ceremony,
     * verify addressing, print stats. Additive only — never touches tokens. */
    if (getenv("TESS_PIPELINE") && atoi(getenv("TESS_PIPELINE")) > 0) {
        static GeoPipelineCtx pipe_ctx;   /* PointIndex is ~0.5MB: keep off stack */
        geo_pipeline_init(&pipe_ctx);
        uint64_t want_bytes = pi.file_sz;
        uint64_t cap_bytes = (uint64_t)GP_MAX_PIPELINE_IDX * GP_CHUNK_SZ;
        if (want_bytes > cap_bytes) want_bytes = cap_bytes;
        uint32_t n_ent = geo_pipeline_build_index(&pipe_ctx, 0,
                                                  (uint32_t)want_bytes,
                                                  pi.base, GP_CHUNK_SZ);
        uint32_t indexed_bytes = pipe_ctx.pidx.total_bytes; /* tick may rebuild */
        uint32_t bridges = geo_pipeline_tick_n(&pipe_ctx, GP_PIPE_TICKS);
        int vrc = geo_pipeline_verify(&pipe_ctx);
        GeoPipelineStats st = geo_pipeline_stats(&pipe_ctx);
        printf("  [pipeline] index entries=%u bytes=%u tick_bridges=%u verify=%s stats: bridges=%u chunks=%u errors=%u jet_strat=%d\n",
               n_ent, indexed_bytes, bridges,
               vrc == 0 ? "OK" : "FAIL", st.total_bridges, st.total_chunks,
               st.errors, st.jet_strat_last);
        if (vrc != 0)
            printf("  [pipeline] FAIL: geo_pipeline_verify rc=%d\n", vrc);
    }

    if (run_session(mB, prompt, n_gen, &rb) != 0) {
        printf("FAIL: phase B session\n"); return 1;
    }
    printf("Phase B: prompt eval %.1f ms | gen %d tok in %.1f ms = %.2f tok/s  RSS=%.1f MB\n",
           rb.prompt_ms, rb.n_toks, rb.gen_ms,
           rb.gen_ms > 0 ? rb.n_toks * 1000.0 / rb.gen_ms : 0.0, rss_mb());

    if (phase && strcmp(phase, "bridge") == 0) {
        printf("\n(TESS_PHASE=bridge — baseline not run)\n");
        run_result_free(&rb);
        llama_model_free(mB);
        /* gguf freed via model_free */
        remove(tmp_gguf);
        tess_pack_close(&pi);
        return 0;
    }

    /* ── verdict ── */
    if (ra.toks || rb.toks) {
        int equal = compare_runs(&ra, &rb);
        printf("═══════════════════════════════════════════════════════════════\n");
        printf("LOAD:  plain=%.1f ms   bridge=%.1f ms   (%+.1f ms)\n",
               loadA_ms, loadB_ms, loadB_ms - loadA_ms);
        printf("TOK/S: plain=%.2f       bridge=%.2f\n",
               ra.gen_ms > 0 ? ra.n_toks * 1000.0 / ra.gen_ms : 0.0,
               rb.gen_ms > 0 ? rb.n_toks * 1000.0 / rb.gen_ms : 0.0);
        printf("RESULT: %s\n", equal ? "PASS — bridge == plain GGUF (bitwise)"
                                     : "FAIL — models differ");
    }

    run_result_free(&ra);
    run_result_free(&rb);
    llama_model_free(mB);
    remove(tmp_gguf);
    tess_pack_close(&pi);
    return 0;
}
