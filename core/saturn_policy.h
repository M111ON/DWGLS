/* saturn_policy.h — auto sync policy over SaAssist (2026-12-02)
 *
 * Wrapper only: does NOT touch saturn_assist.h. Caller owns the SaAssist and
 * calls sp_tick() from its own loop (no threads, same contract as SaAssist).
 *  - sync when dirty slots >= dirty_max  OR  interval_ms elapsed with dirty>0
 *  - fail LOUDLY: faulted / sync error -> SP_FAULTED (sticky), stderr or callback
 *  - sp_recover reports what the recovery threw away (carry slots, unsynced window writes)
 */
#ifndef SATURN_POLICY_H
#define SATURN_POLICY_H

#include <stdio.h>
#include "saturn_assist.h"
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
static inline uint64_t sp_now_ms(void) {   /* QPC: works on any mingw/msvc target */
    LARGE_INTEGER f, c; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&c);
    return (uint64_t)(c.QuadPart / (f.QuadPart / 1000));
}
#else
#include <time.h>
static inline uint64_t sp_now_ms(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000u + (uint64_t)t.tv_nsec / 1000000u;
}
#endif

enum { SP_OK = 0, SP_SYNCED = 1, SP_FAULTED = -100 };

typedef void (*SpFaultCb)(void *ctx, int rc);

typedef struct {
    SaAssist *a;
    uint32_t  dirty_max;      /* 0 = threshold trigger off */
    uint32_t  interval_ms;    /* 0 = timer trigger off */
    uint64_t  last_ms;
    uint64_t  n_sync, n_fault, bytes_total;
    int       fault_rc;       /* first failure, sticky until sp_recover OK */
    SpFaultCb cb;  void *ctx; /* NULL cb -> message on stderr */
} SaPolicy;

typedef struct {
    uint32_t carry_dropped;   /* named entries beyond the window, lost by recover */
    uint32_t dirty_lost;      /* window slots written since last sync, rolled back */
    int      rc;              /* result of sa_recover */
} SpRecover;

static inline int sp_init(SaPolicy *p, SaAssist *a, uint32_t dirty_max, uint32_t interval_ms) {
    if (!p || !a || a->magic != SA_MAGIC) return SA_ERR_ARG;
    if (!a->sync_n) return SA_ERR_NOMIRROR;           /* nothing to sync into */
    memset(p, 0, sizeof *p);
    p->a = a; p->dirty_max = dirty_max; p->interval_ms = interval_ms;
    p->last_ms = sp_now_ms();
    return SA_OK;
}

/* measured default (bench/saturn_policy_result.txt): ~7% write cost, 4x less data than full snapshot,
 * exposure capped at 512 slots; timer bounds staleness when writes are slow */
#define SP_DEF_DIRTY 512u
#define SP_DEF_MS    100u
static inline int sp_init_default(SaPolicy *p, SaAssist *a) { return sp_init(p, a, SP_DEF_DIRTY, SP_DEF_MS); }

/* O(1): st_mark keeps `count` of distinct marked slots (was a range scan per tick, ~2-3 us) */
static inline uint32_t sp_dirty_count(const SaAssist *a) {
    return (uint32_t)a->dirty.count;
}

static inline int sp_report(SaPolicy *p, int rc) {
    p->n_fault++;
    if (!p->fault_rc) p->fault_rc = rc;
    if (p->cb) p->cb(p->ctx, rc);
    else fprintf(stderr, "[saturn_policy] FAULT rc=%d dev=%d (call sp_recover)\n", rc, p->a->dev);
    return SP_FAULTED;
}

/* force a sync now */
static inline int sp_sync(SaPolicy *p) {
    if (!p || !p->a) return SA_ERR_ARG;
    if (p->a->faulted) return sp_report(p, SA_ERR_CUDA);
    int64_t b = sa_sync_dirty(p->a);
    if (b < 0) return sp_report(p, (int)b);
    p->n_sync++; p->bytes_total += (uint64_t)b; p->last_ms = sp_now_ms();
    return SP_SYNCED;
}

/* cheap; call as often as you like. SP_OK = nothing due, SP_SYNCED, SP_FAULTED */
static inline int sp_tick(SaPolicy *p) {
    if (!p || !p->a) return SA_ERR_ARG;
    if (p->a->faulted) return sp_report(p, SA_ERR_CUDA);
    uint32_t d = sp_dirty_count(p->a);
    if (!d) return SP_OK;
    int due = (p->dirty_max && d >= p->dirty_max) ||
              (p->interval_ms && sp_now_ms() - p->last_ms >= p->interval_ms);
    return due ? sp_sync(p) : SP_OK;
}

static inline int sp_recover(SaPolicy *p, SpRecover *rep) {
    if (!p || !p->a) return SA_ERR_ARG;
    SaAssist *a = p->a;
    SpRecover r = {0, 0, 0};
    for (uint32_t i = a->sync_n; i < a->n_slots; i++) if (a->len[i]) r.carry_dropped++;
    r.dirty_lost = sp_dirty_count(a);
    r.rc = sa_recover(a);
    if (rep) *rep = r;
    if (r.rc == SA_OK) { p->fault_rc = 0; p->last_ms = sp_now_ms(); }
    return r.rc;
}

#endif
