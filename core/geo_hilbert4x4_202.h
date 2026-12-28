/*
 * geo_hilbert4x4_202.h - round202 prototype, promoted to DWGLS core round203
 * (owner approved 2026-12-28). Canonical copy is this core/ file; the agent
 * workspace keeps the round202 original as provenance only.
 *
 * Owner rule (round200, verified round201): the Hilbert unit is ONLY 4x4
 * (getPseudoHilbertPath from attachments/space_filling_curves_engine.html).
 * Larger grids are arrays of 4x4 blocks.  Block orientation is LOCAL:
 * the neighbour's exit across the touching edge fixes this block's entry
 * corner; the chosen exit corner fixes the D4 variant through the table
 * (entry corner, exit corner) -> variant.  No global direction is stored.
 *
 * This header is the C form of hilbert4x4_local201.py: same base path, same
 * transform order (rot90 k times first, then mirror x), same variant ids.
 * It does NOT replace geo_dram_tile.h addressing (162 anchors x 8x8x2);
 * it orders the 144 CAPO slots of one tower as a 12x12 grid (3x3 blocks),
 * which is the round135/139 decomposition node = tower*144 + slot.
 *
 * No malloc. Fixed tables only.
 */

#ifndef GEO_HILBERT4X4_202_H
#define GEO_HILBERT4X4_202_H

#include <stdint.h>
#include <stddef.h>

#define H4_N        4u    /* unit grid is 4x4, only */
#define H4_CELLS    16u   /* cells per 4x4 block */
#define H4_VARIANTS 8u    /* D4 orbit of the base path */
#define H4_MAX_BLOCKS 256u /* tiler cap: 16x16 blocks = 64x64 cells */

typedef struct { uint8_t x, y; } H4Cell;

/* Base path: getPseudoHilbertPath(), start (0,3) -> end (3,3),
 * gateways at segment idx 3, 7, 11. Not standard Hilbert order 2. */
static const H4Cell H4_BASE[H4_CELLS] = {
    {0,3},{1,3},{1,2},{0,2},
    {0,1},{0,0},{1,0},{1,1},
    {2,1},{2,0},{3,0},{3,1},
    {3,2},{2,2},{2,3},{3,3}
};

/* D4 transform identical to the Python probe: t&3 = rot90 steps
 * (x,y) -> (3-y, x); t&4 = mirror x -> 3-x applied after rotation. */
static inline H4Cell h4_tf(H4Cell c, uint32_t t)
{
    uint32_t k = t & 3u;
    while (k--) { uint8_t nx = (uint8_t)(3u - c.y); c.y = c.x; c.x = nx; }
    if (t & 4u) c.x = (uint8_t)(3u - c.x);
    return c;
}

static inline H4Cell h4_variant_cell(uint32_t variant, uint32_t idx)
{
    return h4_tf(H4_BASE[idx], variant & 7u);
}

static inline H4Cell h4_variant_start(uint32_t variant) { return h4_tf(H4_BASE[0], variant & 7u); }
static inline H4Cell h4_variant_end(uint32_t variant)   { return h4_tf(H4_BASE[H4_CELLS-1], variant & 7u); }

/* Corner packed as x | (y<<2). Corners are the only entry/exit cells. */
static inline uint32_t h4_corner(uint32_t x, uint32_t y) { return (x & 3u) | ((y & 3u) << 2); }

/* Local orientation lookup: (entry corner, exit corner) -> variant 0..7,
 * or -1 when the pair is not an ordered adjacent-corner pair.
 * The glasses/neighbour rule: entry corner comes from the neighbour exit
 * across the shared edge; exit corner is the side we leave by. */
static inline int h4_variant_for(uint32_t entry_corner, uint32_t exit_corner)
{
    for (uint32_t v = 0; v < H4_VARIANTS; v++) {
        H4Cell s = h4_variant_start(v), e = h4_variant_end(v);
        if (h4_corner(s.x, s.y) == entry_corner && h4_corner(e.x, e.y) == exit_corner)
            return (int)v;
    }
    return -1;
}

/* --- Block tiler: local-transition DFS, same rule as the Python probe. --- */
typedef struct {
    uint32_t bx, by;
    uint8_t visited[H4_MAX_BLOCKS];
    uint32_t order[H4_MAX_BLOCKS];   /* block ids in visit order */
    uint8_t  variant[H4_MAX_BLOCKS]; /* variant per position in order */
    uint32_t n;
} H4Tiler;

static int h4_tile_dfs(H4Tiler *t, uint32_t bid, uint32_t ex, uint32_t ey);
static int h4_tile_try(H4Tiler *t, uint32_t bid, uint32_t variant)
{
    uint32_t ox = (bid % t->bx) * H4_N, oy = (bid / t->bx) * H4_N;
    H4Cell e = h4_variant_end(variant);
    t->visited[bid] = 1;
    t->order[t->n] = bid;
    t->variant[t->n] = (uint8_t)variant;
    t->n++;
    if (h4_tile_dfs(t, bid, ox + e.x, oy + e.y)) return 1;
    t->n--; t->visited[bid] = 0;
    return 0;
}
static int h4_tile_dfs(H4Tiler *t, uint32_t bid, uint32_t ex, uint32_t ey)
{
    static const int8_t DX[4] = {1,-1,0,0}, DY[4] = {0,0,-1,1};
    if (t->n == t->bx * t->by) return 1;
    for (int d = 0; d < 4; d++) {
        int nx = (int)ex + DX[d], ny = (int)ey + DY[d];
        if (nx < 0 || ny < 0 || nx >= (int)(t->bx * H4_N) || ny >= (int)(t->by * H4_N)) continue;
        uint32_t nb = ((uint32_t)ny / H4_N) * t->bx + ((uint32_t)nx / H4_N);
        if (nb == bid || t->visited[nb]) continue;
        uint32_t entry = h4_corner((uint32_t)nx % H4_N, (uint32_t)ny % H4_N);
        for (uint32_t v = 0; v < H4_VARIANTS; v++) {
            H4Cell s = h4_variant_start(v);
            if (h4_corner(s.x, s.y) != entry) continue;
            /* local rule: entry corner is forced by the neighbour exit;
             * variant must also satisfy the table for (entry, its exit). */
            H4Cell e = h4_variant_end(v);
            if (h4_variant_for(entry, h4_corner(e.x, e.y)) != (int)v) continue;
            if (h4_tile_try(t, nb, v)) return 1;
        }
    }
    return 0;
}

/* Tile a bx-by array of 4x4 blocks. Returns 1 on success (order/variant filled),
 * 0 when no Hamiltonian block path exists within the caps. */
static inline int h4_tile(uint32_t bx, uint32_t by, H4Tiler *t)
{
    if (!t || bx == 0 || by == 0 || bx * by > H4_MAX_BLOCKS) return 0;
    for (uint32_t i = 0; i < H4_MAX_BLOCKS; i++) { t->visited[i] = 0; t->order[i] = 0; t->variant[i] = 0; }
    t->bx = bx; t->by = by; t->n = 0;
    for (uint32_t v = 0; v < H4_VARIANTS; v++)
        if (h4_tile_try(t, 0, v)) return 1;
    return 0;
}

/* Flatten a tiled grid to global cells: out[i] = global (x,y) of path cell i.
 * Returns total cells (bx*by*16). */
static inline uint32_t h4_flatten(const H4Tiler *t, H4Cell *out_cells)
{
    uint32_t n = 0;
    for (uint32_t i = 0; i < t->n; i++) {
        uint32_t bid = t->order[i];
        uint32_t ox = (bid % t->bx) * H4_N, oy = (bid / t->bx) * H4_N;
        for (uint32_t c = 0; c < H4_CELLS; c++) {
            H4Cell lc = h4_variant_cell(t->variant[i], c);
            out_cells[n].x = (uint8_t)(ox + lc.x);
            out_cells[n].y = (uint8_t)(oy + lc.y);
            n++;
        }
    }
    return n;
}

/* CAPO-slot order within one tower: slot = y*12+x on the 12x12 slot grid
 * (3x3 blocks of 4x4). out_slot[i] = slot visited at path step i.
 * Returns 144 on success, 0 on failure. This is an ORDER over the existing
 * slot ids (round135/139: node = tower*144 + slot); it changes no address. */
static inline uint32_t h4_slot_order_12(uint32_t out_slot[144])
{
    H4Tiler t;
    if (!h4_tile(3, 3, &t)) return 0;
    H4Cell cells[144];
    uint32_t n = h4_flatten(&t, cells);
    for (uint32_t i = 0; i < n; i++)
        out_slot[i] = (uint32_t)cells[i].y * 12u + cells[i].x;
    return n;
}

/* Focus-traversal helpers (round203): step (0..143 along the Hilbert4
 * slot order) <-> slot id. Inverse by linear scan over the same order,
 * so the two can never disagree. Returns 0xFFFFFFFFu out of range /
 * on tile failure. Node arithmetic is unchanged: node = tower*144+slot. */
static inline uint32_t h4_slot_at_step_12(uint32_t step)
{
    uint32_t order[144];
    if (step >= 144u || h4_slot_order_12(order) != 144u) return 0xFFFFFFFFu;
    return order[step];
}
static inline uint32_t h4_step_of_slot_12(uint32_t slot)
{
    uint32_t order[144];
    if (slot >= 144u || h4_slot_order_12(order) != 144u) return 0xFFFFFFFFu;
    for (uint32_t i = 0; i < 144u; i++) if (order[i] == slot) return i;
    return 0xFFFFFFFFu;
}

#endif /* GEO_HILBERT4X4_202_H */
