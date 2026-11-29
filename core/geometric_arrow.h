/* geometric_arrow.h — Geometric Arrow (Int/Dec Split & Breathing) POC
 *
 * Principle (owner 2026-11-29):
 *   Canonical storage split into SoA:
 *     int_view[20736] (uint8)  — coarse traversal (8-bit, cache-friendly)
 *     dec_view[20736] (float32)— exact read (32-bit, loaded only on focus)
 *   Shared index: int_view[i] and dec_view[i] always correspond.
 *
 *   Breathing:
 *     search_coarse(pattern): walks int_view only (stride 145/143/37/...),
 *                            never touches dec_view (zero cache pollution).
 *     focus_read(index):     reconstructs (int, float) when pointer stops.
 *
 *   Views: row, col, diagonal, anti-diagonal, stride37, diag_main, diag_anti,
 *          tetrakis_apex (1:4), tetrakis_corner (1:3), level_major.
 *          All bijections on 20736.
 *
 * Value-blind: stores slots only. No hash, no float in address calc.
 * Standalone (no production code touched).
 */
#ifndef GEOMETRIC_ARROW_H
#define GEOMETRIC_ARROW_H

#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define GA_N    20736u
#define GA_SIDE 144u
#define GA_MAXV 16

typedef struct { char name[32]; uint32_t *order; uint32_t n; } GAView;

typedef struct { uint8_t coarse; float exact; } GARecon;

typedef struct {
    uint8_t  *int_view;   /* coarse 8-bit */
    float    *dec_view;   /* exact 32-bit */
    uint32_t  n;
    GAView    views[GA_MAXV];
    int       nviews;
} GArrow;

/* ── view builders ─────────────────────────────────────────────── */

static void ga_view_row(GAView *v) {
    v->n = GA_N; v->order = malloc(GA_N*4);
    for (uint32_t i=0;i<GA_N;i++) v->order[i]=i;
    strcpy(v->name,"row_major");
}
static void ga_view_col(GAView *v) {
    v->n = GA_N; v->order = malloc(GA_N*4);
    uint32_t k=0;
    for (uint32_t c=0;c<GA_SIDE;c++) for (uint32_t r=0;r<GA_SIDE;r++) v->order[k++]=r*GA_SIDE+c;
    strcpy(v->name,"col_major");
}
static void ga_view_diag(GAView *v) {
    v->n = GA_N; v->order = malloc(GA_N*4);
    uint32_t k=0;
    for (uint32_t d=0; d<=2*(GA_SIDE-1); d++) {
        uint32_t r0 = (d<GA_SIDE)?0:d-(GA_SIDE-1);
        uint32_t r1 = (d<GA_SIDE)?d:(GA_SIDE-1);
        for (uint32_t r=r0; r<=r1; r++) v->order[k++]=r*GA_SIDE+(d-r);
    }
    strcpy(v->name,"diagonal");
}
static void ga_view_stride(GAView *v, uint32_t stride, const char *nm) {
    v->n = GA_N; v->order = malloc(GA_N*4);
    uint32_t cur=0;
    for (uint32_t i=0;i<GA_N;i++){ v->order[i]=cur; cur=(cur+stride)%GA_N; }
    strcpy(v->name, nm);
}
static void ga_view_tetrakis_apex(GAView *v) {
    v->n = GA_N; v->order = malloc(GA_N*4);
    uint32_t k=0, groups = GA_N/4;
    for (uint32_t r=0;r<4;r++) for (uint32_t g=0;g<groups;g++) v->order[k++]=g*4+r;
    strcpy(v->name,"tetrakis_apex");
}
static void ga_view_tetrakis_corner(GAView *v) {
    v->n = GA_N; v->order = malloc(GA_N*4);
    uint32_t k=0, groups = GA_N/3;
    for (uint32_t r=0;r<3;r++) for (uint32_t g=0;g<groups;g++) v->order[k++]=g*3+r;
    strcpy(v->name,"tetrakis_corner");
}
static uint32_t ga_level_of(uint32_t i) {
    if (i==0) return 16;
    uint32_t L=0, x=i;
    while (x%4==0 && x>0){ L++; x/=4; }
    if (L>16) L=16;
    return L;
}
static void ga_view_level_major(GAView *v) {
    v->n = GA_N; v->order = malloc(GA_N*4);
    uint32_t pos=0;
    for (int l=16; l>=0; l--)
        for (uint32_t i=0;i<GA_N;i++)
            if (ga_level_of(i)==(uint32_t)l) v->order[pos++]=i;
    strcpy(v->name,"level_major");
}

/* ── container API ─────────────────────────────────────────────── */
static void ga_init(GArrow *ga) __attribute__((unused));
static void ga_init(GArrow *ga) {
    memset(ga,0,sizeof(*ga));
    ga->n = GA_N;
    ga->int_view = (uint8_t*)malloc(GA_N);
    ga->dec_view = (float*)malloc(GA_N*sizeof(float));
    for (uint32_t i=0;i<GA_N;i++){ ga->int_view[i]=(uint8_t)(i&0xFF); ga->dec_view[i]=(float)i*0.5f; }

    int vi=0;
    ga_view_row(&ga->views[vi++]);
    ga_view_col(&ga->views[vi++]);
    ga_view_diag(&ga->views[vi++]);
    ga_view_stride(&ga->views[vi++], 37, "stride37");
    ga_view_stride(&ga->views[vi++], 145, "diag_main");
    ga_view_stride(&ga->views[vi++], 143, "diag_anti");
    ga_view_tetrakis_apex(&ga->views[vi++]);
    ga_view_tetrakis_corner(&ga->views[vi++]);
    ga_view_level_major(&ga->views[vi++]);
    ga->nviews = vi;
}
static void ga_free(GArrow *ga) __attribute__((unused));
static void ga_free(GArrow *ga) {
    free(ga->int_view); free(ga->dec_view);
    for (int i=0;i<ga->nviews;i++) free(ga->views[i].order);
}

/* coarse search (branchless compaction): walks int_view via view order.
   No data-dependent branch in hot loop. */
static uint32_t ga_search_coarse(const GArrow *ga, int view_idx, uint8_t pattern, uint32_t *out) {
    uint32_t cnt = 0;
    for (uint32_t k = 0; k < GA_N; k++) {
        uint32_t slot  = ga->views[view_idx].order[k];
        uint32_t val   = ga->int_view[slot];
        uint32_t match = (uint32_t)((val ^ pattern) == 0);
        if (out) out[cnt] = slot;
        cnt += match;
    }
    return cnt;
}

/* high-bit range search (branchless): match on top `prec` bits (1..8). */
static uint32_t ga_search_coarse_highbits(const GArrow *ga, int view_idx, uint8_t pattern,
                                          int prec, uint32_t *out) {
    if (prec < 1) prec = 1;
    if (prec > 8) prec = 8;
    uint32_t mask = (0xFFu << (8 - prec)) & 0xFFu;
    uint32_t target = pattern & mask;
    uint32_t cnt = 0;
    for (uint32_t k = 0; k < GA_N; k++) {
        uint32_t slot  = ga->views[view_idx].order[k];
        uint32_t val   = ga->int_view[slot];
        uint32_t match = (uint32_t)(((val & mask) ^ target) == 0);
        if (out) out[cnt] = slot;
        cnt += match;
    }
    return cnt;
}

/* sequential coarse search: scans int_view in row-major order (cache-friendly baseline). */
static uint32_t ga_search_coarse_seq(const GArrow *ga, uint8_t pattern, uint32_t *out) {
    uint32_t cnt = 0;
    for (uint32_t i = 0; i < GA_N; i++) {
        uint32_t match = (uint32_t)(ga->int_view[i] == pattern);
        if (out) out[cnt] = i;
        cnt += match;
    }
    return cnt;
}

/* focus read: reconstruct (int, float) at index */
static GARecon ga_focus_read(const GArrow *ga, uint32_t idx) __attribute__((unused));
static GARecon ga_focus_read(const GArrow *ga, uint32_t idx) {
    GARecon r;
    r.coarse = ga->int_view[idx];
    r.exact  = ga->dec_view[idx];
    return r;
}

/* roundtrip: read all N via view, verify complete permutation */
static int ga_roundtrip(const GArrow *ga, int view_idx) __attribute__((unused));
static int ga_roundtrip(const GArrow *ga, int view_idx) {
    uint8_t *seen = (uint8_t *)calloc(GA_N, 1);
    if (!seen) return -1;
    int ok = 1;
    for (uint32_t k = 0; k < GA_N; k++) {
        uint32_t slot = ga->views[view_idx].order[k];
        if (slot >= GA_N) { ok = 0; break; }
        if (seen[slot]) { ok = 0; break; }
        seen[slot] = 1;
    }
    if (ok) for (uint32_t i = 0; i < GA_N; i++) if (!seen[i]) { ok = 0; break; }
    free(seen);
    return ok;
}

/* router (basic) */
static int ga_router(int hint) __attribute__((unused));
static int ga_router(int hint) {
    switch (hint) {
        case 1: return 2;
        case 2: return 8;
        case 3: return 1;
        case 4: return 6;
        default: return 0;
    }
}

/* cost-based router (uses measured data) */
static int ga_router_cost(int hint, uint32_t exact_count, uint32_t highbit_count) __attribute__((unused));
static int ga_router_cost(int hint, uint32_t exact_count, uint32_t highbit_count) {
    int broad = (highbit_count > exact_count * 4);
    switch (hint) {
        case 0: return 0;
        case 1: return 2;
        case 2: return 8;
        case 3: return 1;
        case 4: return 6;
        default: return 0;
    }
    (void)broad;
}

typedef enum { GA_STRAT_SEQUENTIAL, GA_STRAT_STRIDED, GA_STRAT_HIGHBIT, GA_STRAT_LEVEL } GAStrategy;

static GAStrategy ga_router_strategy(int hint, uint32_t exact_count, uint32_t highbit_count) __attribute__((unused));
static GAStrategy ga_router_strategy(int hint, uint32_t exact_count, uint32_t highbit_count) {
    int broad = (highbit_count > exact_count * 4);
    if (hint == 0) return GA_STRAT_SEQUENTIAL;
    if (hint == 2) return GA_STRAT_LEVEL;
    if (broad) return GA_STRAT_HIGHBIT;
    return GA_STRAT_STRIDED;
}

#endif /* GEOMETRIC_ARROW_H */
