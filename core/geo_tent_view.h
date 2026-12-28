#pragma once
#ifndef GEO_TENT_VIEW_H
#define GEO_TENT_VIEW_H
/*
 * geo_tent_view.h — owner point-focus view (rounds158-163, 2026-12-28).
 *
 * Rule: the field never moves and is never mutated by viewing.
 * A pointer stands somewhere; only there is the view 1:1.
 * Every cell keeps its address (pinned), but its VIEW SIZE shrinks
 * with distance from the pointer:  size = max(0, peak - dist).
 * Distance 0 -> size peak (full), dist >= peak -> size 0 (present
 * at its address, nothing to read). Decimals are a DERIVED view
 * (size/peak as a fraction), never stored: store stays integers.
 *
 * Conservation: for an interior pointer (support fully inside the
 * 1-D range) the tent sum is exactly peak*peak, invariant while
 * the pointer moves at rate 1. Changing the lens (peak) rescales
 * the whole view instantly; the stored field is untouched.
 *
 * Extensibility: callers supply dist() (1-D index, grid Manhattan,
 * ring, ...) so new views plug in without touching this math.
 */
#include <stdint.h>
#include <stddef.h>

typedef struct {
    uint32_t peak;   /* lens height; 0 = blind (no cell visible) */
} GeoTentLens;

/* size of one cell at distance d from the pointer. */
static inline uint32_t geo_tent_size(uint32_t peak, uint32_t dist)
{
    return dist < peak ? (peak - dist) : 0u;
}

/* derived decimal view as an exact fraction num/den = size/peak.
 * den==0 (blind lens) -> 0/1. No float, no codec, store untouched. */
static inline void geo_tent_frac(uint32_t peak, uint32_t dist,
                                 uint32_t *num, uint32_t *den)
{
    if (!peak) { *num = 0; *den = 1; return; }
    *num = geo_tent_size(peak, dist);
    *den = peak;
}

static inline uint32_t geo_tent_dist1d(uint32_t idx, uint32_t ptr)
{
    return idx > ptr ? idx - ptr : ptr - idx;
}

/* grid distance: Manhattan on a w-wide row-major grid. */
static inline uint32_t geo_tent_dist_grid(uint32_t idx, uint32_t ptr, uint32_t w)
{
    uint32_t x0 = w ? idx % w : idx, y0 = w ? idx / w : 0;
    uint32_t x1 = w ? ptr % w : ptr, y1 = w ? ptr / w : 0;
    uint32_t dx = x0 > x1 ? x0 - x1 : x1 - x0;
    uint32_t dy = y0 > y1 ? y0 - y1 : y1 - y0;
    return dx + dy;
}

/* active support: cells with size>0 in a 1-D range [0,n). */
static inline uint32_t geo_tent_active1d(uint32_t n, uint32_t ptr,
                                         uint32_t peak)
{
    uint32_t c = 0;
    for (uint32_t i = 0; i < n; i++)
        if (geo_tent_size(peak, geo_tent_dist1d(i, ptr))) c++;
    return c;
}

/* tent sum over [0,n). Equals peak*peak when the support
 * [ptr-peak+1, ptr+peak-1] lies fully inside the range. */
static inline uint64_t geo_tent_sum1d(uint32_t n, uint32_t ptr,
                                      uint32_t peak)
{
    uint64_t s = 0;
    for (uint32_t i = 0; i < n; i++)
        s += geo_tent_size(peak, geo_tent_dist1d(i, ptr));
    return s;
}

/* scaled integer view of a stored word: floor(stored*size/peak).
 * This is the only "encoding" a viewer applies; the stored word
 * itself is never rewritten (owner round160-163). peak==0 -> 0. */
static inline uint32_t geo_tent_scale_u32(uint32_t stored, uint32_t peak,
                                          uint32_t dist)
{
    if (!peak) return 0;
    uint32_t sz = geo_tent_size(peak, dist);
    return (uint32_t)(((uint64_t)stored * sz) / peak);
}

#endif /* GEO_TENT_VIEW_H */
