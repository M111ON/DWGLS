/* multi_view_container.h — Multi-View Container (exploration POC)
 *
 * Principle (owner 2026-11-29):
 *   Store data ONCE in a square (canonical, 20736 slots).
 *   Views (triangle, diagonal, pyramid, stride) are READ ORDERS over the square.
 *   A view never exceeds the square's bounds -> no repack needed when switching views.
 *   MoE-style: router selects the view (expert) best for the access pattern.
 *
 * Value-blind: stores uint32 slots only; no payload meaning inspected.
 * Standalone (no production code touched). N = 20736 = 144^2.
 */
#ifndef MULTI_VIEW_CONTAINER_H
#define MULTI_VIEW_CONTAINER_H

#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define MV_N          20736u
#define MV_SIDE       144u
#define MV_MAX_VIEWS  8

typedef struct {
    char     name[32];
    uint32_t *order;   /* traversal order: order[k] = canonical slot visited at step k */
    uint32_t  n;       /* == MV_N */
} MVView;

typedef struct {
    uint32_t *data;          /* canonical storage: data[i] = block i (value-blind slots) */
    uint32_t  n;
    MVView    views[MV_MAX_VIEWS];
    int       nviews;
} MVContainer;

/* ── view builders ─────────────────────────────────────────────── */

/* VIEW 0: row-major (identity) */
static void mv_build_row_major(MVView *v) {
    v->n = MV_N;
    v->order = (uint32_t *)malloc(MV_N * sizeof(uint32_t));
    for (uint32_t i = 0; i < MV_N; i++) v->order[i] = i;
    strcpy(v->name, "row_major");
}

/* VIEW 1: column-major (transpose) */
static void mv_build_col_major(MVView *v) {
    v->n = MV_N;
    v->order = (uint32_t *)malloc(MV_N * sizeof(uint32_t));
    uint32_t k = 0;
    for (uint32_t c = 0; c < MV_SIDE; c++)
        for (uint32_t r = 0; r < MV_SIDE; r++)
            v->order[k++] = r * MV_SIDE + c;
    strcpy(v->name, "col_major");
}

/* VIEW 2: diagonal (anti-diagonal traversal: r+c increasing) */
static void mv_build_diagonal(MVView *v) {
    v->n = MV_N;
    v->order = (uint32_t *)malloc(MV_N * sizeof(uint32_t));
    uint32_t k = 0;
    for (uint32_t d = 0; d <= 2 * (MV_SIDE - 1); d++) {
        uint32_t r0 = (d < MV_SIDE) ? 0 : d - (MV_SIDE - 1);
        uint32_t r1 = (d < MV_SIDE) ? d : (MV_SIDE - 1);
        for (uint32_t r = r0; r <= r1; r++) {
            uint32_t c = d - r;
            v->order[k++] = r * MV_SIDE + c;
        }
    }
    strcpy(v->name, "diagonal");
}

/* VIEW 3: stride-37 (modular multiplication traversal) */
static void mv_build_stride37(MVView *v) {
    v->n = MV_N;
    v->order = (uint32_t *)malloc(MV_N * sizeof(uint32_t));
    /* visit: 0, 37, 74, ... mod N  (single orbit since gcd(37,N)=1) */
    uint32_t cur = 0;
    for (uint32_t i = 0; i < MV_N; i++) {
        v->order[i] = cur;
        cur = (cur + 37) % MV_N;
    }
    strcpy(v->name, "stride37");
}

/* VIEW 4: level-major (pyramid41: top level first, within level index order) */
static uint32_t mv_level_of(uint32_t i) {
    /* trailing zeros in base 4 */
    if (i == 0) return 16; /* top level for 0 */
    uint32_t L = 0;
    uint32_t x = i;
    while (x % 4 == 0 && x > 0) { L++; x /= 4; }
    if (L > 16) L = 16;
    return L;
}
static void mv_build_level_major(MVView *v) {
    v->n = MV_N;
    v->order = (uint32_t *)malloc(MV_N * sizeof(uint32_t));
    /* sort slots by (-level, slot) */
    /* simple: bucket by level */
    uint32_t counts[17] = {0};
    for (uint32_t i = 0; i < MV_N; i++) counts[mv_level_of(i)]++;
    /* prefix sums to get offsets */
    uint32_t off[18] = {0};
    for (int l = 16; l >= 0; l--) off[l] = off[l + 1] + counts[l + 1]; /* not used directly */
    /* rebuild: fill from highest level down */
    uint32_t pos = 0;
    for (int l = 16; l >= 0; l--) {
        for (uint32_t i = 0; i < MV_N; i++) {
            if (mv_level_of(i) == (uint32_t)l) {
                v->order[pos++] = i;
            }
        }
    }
    strcpy(v->name, "level_major");
}

/* VIEW: tetrakis_apex (1:4 reduction: promoted r=0 first, then r=1,2,3) */
static void mv_build_tetrakis_apex(MVView *v) {
    v->n = MV_N; v->order = (uint32_t *)malloc(MV_N * sizeof(uint32_t));
    uint32_t k = 0, groups = MV_N / 4;
    for (uint32_t r = 0; r < 4; r++)
        for (uint32_t g = 0; g < groups; g++)
            v->order[k++] = g * 4 + r;
    strcpy(v->name, "tetrakis_apex");
}

/* VIEW: tetrakis_corner (1:3 reduction: promoted r=0 first, then r=1,2) */
static void mv_build_tetrakis_corner(MVView *v) {
    v->n = MV_N; v->order = (uint32_t *)malloc(MV_N * sizeof(uint32_t));
    uint32_t k = 0, groups = MV_N / 3;
    for (uint32_t r = 0; r < 3; r++)
        for (uint32_t g = 0; g < groups; g++)
            v->order[k++] = g * 3 + r;
    strcpy(v->name, "tetrakis_corner");
}

/* ── container API ─────────────────────────────────────────────── */

static void mv_init(MVContainer *mv) {
    memset(mv, 0, sizeof(*mv));
    mv->n = MV_N;
    mv->data = (uint32_t *)malloc(MV_N * sizeof(uint32_t));
    for (uint32_t i = 0; i < MV_N; i++) mv->data[i] = i; /* canonical: slot i = block i */

    mv_build_row_major(&mv->views[mv->nviews++]);
    mv_build_col_major(&mv->views[mv->nviews++]);
    mv_build_diagonal(&mv->views[mv->nviews++]);
    mv_build_stride37(&mv->views[mv->nviews++]);
    mv_build_level_major(&mv->views[mv->nviews++]);
    mv_build_tetrakis_apex(&mv->views[mv->nviews++]);
    mv_build_tetrakis_corner(&mv->views[mv->nviews++]);
}

static void mv_free(MVContainer *mv) {
    free(mv->data);
    for (int i = 0; i < mv->nviews; i++) free(mv->views[i].order);
}

/* read step k via view v: returns canonical data at view's k-th slot */
static uint32_t mv_read(const MVContainer *mv, int view_idx, uint32_t k) {
    return mv->data[mv->views[view_idx].order[k]];
}

/* roundtrip: read all N via view, reconstruct canonical, verify match */
static int mv_roundtrip(const MVContainer *mv, int view_idx) {
    /* reconstruct: for each k, canonical[order[k]] = read(k) */
    /* since data[i]=i, read(k)=order[k]; verify by checking all order[k] in range + no dup */
    uint8_t *seen = (uint8_t *)calloc(MV_N, 1);
    if (!seen) return -1;
    int ok = 1;
    for (uint32_t k = 0; k < MV_N; k++) {
        uint32_t slot = mv->views[view_idx].order[k];
        if (slot >= MV_N) { ok = 0; break; }
        if (seen[slot]) { ok = 0; break; } /* duplicate */
        seen[slot] = 1;
        /* verify read matches canonical */
        if (mv_read(mv, view_idx, k) != mv->data[slot]) { ok = 0; break; }
    }
    /* verify all slots covered */
    if (ok) {
        for (uint32_t i = 0; i < MV_N; i++) if (!seen[i]) { ok = 0; break; }
    }
    free(seen);
    return ok;
}

/* ── router (MoE-style, rule-based) ───────────────────────────── */
/* hint: 0=sequential, 1=diagonal, 2=hierarchical, 3=random */
static int mv_router(const MVContainer *mv, int hint) {
    switch (hint) {
        case 1: return 2; /* diagonal view */
        case 2: return 4; /* level_major view */
        case 3: return 1; /* col_major (spread) */
        default: return 0; /* row_major */
    }
}

/* pages touched (34 B cell, 4 KB page) for a set of canonical slots */
static uint32_t mv_pages_for_slots(const uint32_t *slots, uint32_t nslots) {
    /* use a simple set via sorted unique (nslots small here) */
    /* for large nslots, use bitmap */
    static uint8_t pg[ (MV_N * 34 + 4095) / 4096 + 1 ];
    memset(pg, 0, sizeof(pg));
    uint32_t cnt = 0;
    for (uint32_t i = 0; i < nslots; i++) {
        uint32_t a = slots[i] * 34;
        uint32_t p0 = a / 4096;
        uint32_t p1 = (a + 33) / 4096;
        if (!pg[p0]) { pg[p0] = 1; cnt++; }
        if (p1 != p0 && !pg[p1]) { pg[p1] = 1; cnt++; }
    }
    return cnt;
}

#endif /* MULTI_VIEW_CONTAINER_H */
