/* satree.h — structural address tree for Saturn sync (2026-12-02)
 *
 * One flat address space [0,N) (default N = 2304 = 2^8 * 3^2). A "shape" is
 * any list of radices whose product == N; it is just a way to READ an address
 * as mixed-radix coordinates. addr <-> coords is a bijection, so a leaf address
 * alone IS the whole root path, and two sides may use different shapes
 * (48x48, 256x9, 576x4, 768x3, 4^k..., mixed) yet talk in plain linear addresses.
 * Sync messages = sorted (start,len) ranges of dirty addresses. No hashes.
 *
 * Pure C, no CUDA dependency. Header-only.
 */
#ifndef SATREE_H
#define SATREE_H
#include <stdint.h>
#include <string.h>

#define ST_N     2304u
#define ST_MAXD  12
#define ST_MAXW  ((ST_N + 63) / 64)

typedef struct {
    uint32_t n;                 /* address space size */
    uint8_t  d;                 /* depth (number of radices) */
    uint16_t radix[ST_MAXD];    /* most-significant first */
    uint32_t stride[ST_MAXD];   /* stride[i] = product(radix[i+1..d-1]) */
} StShape;

/* returns 0 ok, <0 invalid (product != n, radix<2, depth bad) */
static inline int st_shape(StShape *s, uint32_t n, const uint16_t *radix, int d) {
    if (!s || !radix || d < 1 || d > ST_MAXD) return -1;
    uint64_t p = 1;
    for (int i = 0; i < d; i++) { if (radix[i] < 2) return -2; p *= radix[i]; if (p > n) return -3; }
    if (p != n) return -3;
    s->n = n; s->d = (uint8_t)d;
    uint32_t st = 1;
    for (int i = d - 1; i >= 0; i--) { s->radix[i] = radix[i]; s->stride[i] = st; st *= radix[i]; }
    return 0;
}

static inline void st_decode(const StShape *s, uint32_t addr, uint16_t *c) {
    for (int i = 0; i < s->d; i++) { c[i] = (uint16_t)((addr / s->stride[i]) % s->radix[i]); }
}
static inline uint32_t st_encode(const StShape *s, const uint16_t *c) {
    uint32_t a = 0;
    for (int i = 0; i < s->d; i++) a += c[i] * s->stride[i];
    return a;
}
/* node id of the ancestor that keeps the first `level` digits (0 = root, d = leaf) */
static inline uint32_t st_ancestor(const StShape *s, uint32_t addr, int level) {
    if (level >= s->d) return addr;
    uint32_t span = s->stride[level] * s->radix[level];   /* leaves under one node at `level` */
    return addr / span;
}
/* contiguous leaf range covered by that ancestor */
static inline void st_span(const StShape *s, uint32_t addr, int level, uint32_t *start, uint32_t *len) {
    if (level >= s->d) { *start = addr; *len = 1; return; }
    uint32_t span = s->stride[level] * s->radix[level];
    *start = (addr / span) * span; *len = span;
}
/* read the same address through another shape (identity on addr, new coords) */
static inline void st_convert(const StShape *from, const uint16_t *cf, const StShape *to, uint16_t *ct) {
    st_decode(to, st_encode(from, cf), ct);
}

/* ---- dirty bitmap + range extraction ---- */
typedef struct { uint64_t w[ST_MAXW]; uint32_t n, count; } StDirty;

static inline void st_dirty_init(StDirty *x, uint32_t n) { memset(x, 0, sizeof *x); x->n = n; }
static inline void st_mark(StDirty *x, uint32_t addr) {
    if (addr >= x->n) return;
    uint64_t m = 1ULL << (addr & 63);
    if (!(x->w[addr >> 6] & m)) { x->w[addr >> 6] |= m; x->count++; }
}
static inline int st_is_dirty(const StDirty *x, uint32_t addr) {
    return addr < x->n && ((x->w[addr >> 6] >> (addr & 63)) & 1);
}
static inline void st_clear(StDirty *x) { memset(x->w, 0, sizeof x->w); x->count = 0; }

typedef struct { uint32_t start, len; } StRange;
/* sorted, non-overlapping, maximal runs; returns count (<= max) */
static inline uint32_t st_ranges(const StDirty *x, StRange *out, uint32_t max) {
    uint32_t k = 0, i = 0;
    while (i < x->n && k < max) {
        if (!st_is_dirty(x, i)) { i++; continue; }
        uint32_t j = i;
        while (j < x->n && st_is_dirty(x, j)) j++;
        out[k].start = i; out[k].len = j - i; k++; i = j;
    }
    return k;
}

#endif
