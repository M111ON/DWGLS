/* geo_frame_seek.h - Deterministic Frame Seek on 1440-step Timeline (tick/sequence, no fibo time) */

#ifndef GEO_FRAME_SEEK_H
#define GEO_FRAME_SEEK_H

#include <stdint.h>

#define FRAME_CYCLE       1440u
#define FRAME_STRIDE        37u
#define FRAME_FACE_SZ      120u
#define FRAME_EDGES         12u
#define FRAME_H_ACTIVE       9u
#define FRAME_P_STEPS        4u
#define FRAME_ICO_NODES    162u
#define FRAME_PEANO_GRID    81u

typedef struct {
    uint8_t group;
    uint8_t edge;
    uint8_t is_skip;
} FrameHilbert;

typedef struct {
    uint8_t step;
    uint8_t sub;
    uint8_t hilbert_group;
} FramePeano;

typedef struct {
    FrameHilbert h;
    FramePeano   p;
    uint16_t     enc;
    uint8_t      ico_idx;
    uint8_t      face;
    uint8_t      slot;
    uint8_t      phase;
} DualFrame;

static inline DualFrame frame_at(uint16_t enc)
{
    DualFrame f;
    f.enc  = enc;
    f.face = (uint8_t)(enc / FRAME_FACE_SZ);
    f.slot = (uint8_t)(enc % FRAME_FACE_SZ);
    f.h.group   = (uint8_t)(f.face % 3);
    f.h.edge    = (uint8_t)(enc % 3);
    f.h.is_skip = (uint8_t)((enc % FRAME_EDGES) >= FRAME_H_ACTIVE);
    f.p.step          = (uint8_t)((enc / 3) % FRAME_P_STEPS);
    f.p.sub           = (uint8_t)(enc % 3);
    f.p.hilbert_group = (uint8_t)((enc / FRAME_EDGES) % 3);
    f.ico_idx = (uint8_t)(enc % FRAME_ICO_NODES);
    f.phase   = (uint8_t)((enc / FRAME_EDGES) % 12);
    return f;
}

static inline uint16_t frame_enc(uint32_t t)
{
    return (uint16_t)((t * FRAME_STRIDE) % FRAME_CYCLE);
}

static inline uint16_t frame_next(uint16_t enc)
{
    return (uint16_t)((enc + FRAME_STRIDE) % FRAME_CYCLE);
}

static inline uint16_t frame_prev(uint16_t enc)
{
    return (uint16_t)((enc + FRAME_CYCLE - FRAME_STRIDE) % FRAME_CYCLE);
}

static inline DualFrame frame_seek(uint32_t t)
{
    return frame_at(frame_enc(t));
}

/* ── Pointer-side geo_jump (wired 2026-12-31) ───────────────────────────────
 * geo_jump belongs to the pointer, not to each container: the pointer walk
 * (this header, stride-37 king) is the ONE call site; containers ask the
 * pointer for a placement slot instead of calling geo_jump themselves.
 * frame_ptr_slot(i) = (i*37) % 20736 on the full field — same placement
 * formula as frame_enc but on the 20736 field, NOT the 1440 frame cycle.
 * With FRAME_USE_GEO_JUMP the slot comes from geo_jump(JUMP_MOD,37)
 * (vendored sid copy); without it, the explicit formula. Byte-identical. */
#define FRAME_FIELD_SLOTS 20736u /* == GEO_FULL == V6_SLOTS */
#ifdef FRAME_USE_GEO_JUMP
#define GEO_JUMP_INLINE
#include "../sid/geo_jump.h"
static inline uint32_t frame_ptr_geo_slot(uint32_t i)
{
    return geo_jump(i, JUMP_MOD, FRAME_STRIDE);
}
#endif
static inline uint32_t frame_ptr_slot(uint32_t i)
{
#ifdef FRAME_USE_GEO_JUMP
    return frame_ptr_geo_slot(i);
#else
    return (i * FRAME_STRIDE) % FRAME_FIELD_SLOTS;
#endif
}

/* ── Pointer-side lt_jump / tower ladder (wired 2026-12-31) ─────────────────
 * The intra-tower ladder (192 slots = 3 towers x 64) is a pointer walk too:
 * placement slot = tl_jump(p) = (p*37) % 192 (gcd(37,192)=1, bijection;
 * modulo is exact — 192 is not a power of two, never AND with 191).
 * Active walk = tl_next_active: local index 0..47, wraps to next tower.
 * With FRAME_USE_TOWER_LADDER both delegate to geo_tower_ladder.h;
 * without, the explicit formulas below (identical, proven by test). */
#define FRAME_TOWER_SLOTS 192u /* == TL_TOTAL */
#ifdef FRAME_USE_TOWER_LADDER
#include "geo_tower_ladder.h"
static inline uint32_t frame_ptr_tower_slot(uint32_t p) { return tl_jump(p); }
static inline uint32_t frame_ptr_tower_next(uint32_t slot) { return tl_next_active(slot); }
#else
static inline uint32_t frame_ptr_tower_slot(uint32_t p)
{
    return ((p % FRAME_TOWER_SLOTS) * FRAME_STRIDE) % FRAME_TOWER_SLOTS;
}
static inline uint32_t frame_ptr_tower_next(uint32_t slot)
{
    uint32_t tower = (slot % FRAME_TOWER_SLOTS) / 64u;
    uint32_t l = ((slot % 64u) % 48u) + 1u;
    if (l >= 48u) return ((tower + 1u) % 3u) * 64u;
    return tower * 64u + l;
}
#endif

/* ── Pointer time: temporal ring (opt-in, owner 2026-12-31) ────────────────
 * The time system belongs to the pointer: position = time on the 720 walk
 * (head advances, chunks snap to path, gaps counted). Implementation lives
 * in the hbv_bundle (geo_temporal_ring.h + geo_temporal_lut.h tables);
 * included ONLY under FRAME_USE_TEMPORAL_RING so existing includers are
 * untouched (no tables, no symbols) until a caller opts in. */
#ifdef FRAME_USE_TEMPORAL_RING
#include "../collection/geopixel/hbv_bundle/core/core/geo_temporal_ring.h"
#endif

/* ── Pointer lens: breathing scale lives with the pointer (2026-12-31) ─────
 * RULE vs LAW: the lens RATIO is a rule (runtime value, fan24 turns it,
 * caller may set any ratio); ring-24 CRT tooth decode is law (bijection).
 * Shrink/expand (the breathing lens ratio) is pointer state, not BFS state:
 * the pointer carries ONE ratio (Q16 fixed point, 65536 = home 1.0) and the
 * fan24 gear turns it. The two breathing systems are a cancelling pair:
 * expand = inverse(shrink) — apply shrink then expand and you are home.
 * fan24 adjusts the lens: a gear event's CRT tooth (dc mod 8, dx mod 3 ->
 * 0..23 on ring-24) steps the ratio by (24+tooth_signed)/24 per turn;
 * tooth 0 (home) leaves the lens untouched. Integer-only, no float. */
typedef struct { uint32_t ratio_q16; } FrameLens;

static inline FrameLens frame_lens_home(void) { FrameLens l; l.ratio_q16 = 65536u; return l; }

static inline uint32_t frame_lens_apply(uint32_t pos, const FrameLens *lens) {
    return (uint32_t)(((uint64_t)pos * lens->ratio_q16) >> 16);
}

/* reciprocal lens: the cancelling partner (expand undoes shrink).
 * Rounded reciprocal; exact cancel on ratios that divide 2^32 (2^k steps)
 * and on home-aligned positions generally. */
static inline FrameLens frame_lens_inverse(const FrameLens *lens) {
    FrameLens inv;
    if (lens->ratio_q16 == 0u) return frame_lens_home();
    inv.ratio_q16 = (uint32_t)((((uint64_t)1u << 32) + lens->ratio_q16 / 2u) / lens->ratio_q16);
    return inv;
}

/* fan24 tooth from a gear event's CRT pair (dc mod 8, dx mod 3), ring-24 */
static inline int32_t frame_fan24_tooth(uint8_t dc, uint8_t dx) {
    for (int32_t t = 0; t < 24; t++)
        if (t % 8 == dc % 8u && t % 3 == dx % 3u) return t;
    return 0;
}

/* one fan24 turn steps the lens ratio; home tooth (0) is a no-op */
static inline FrameLens frame_lens_fan24_step(const FrameLens *lens, uint8_t dc, uint8_t dx) {
    FrameLens out = *lens;
    int32_t tooth = frame_fan24_tooth(dc, dx);
    int32_t st = tooth > 12 ? tooth - 24 : tooth; /* signed turn -11..+12 */
    uint64_t num = (uint64_t)lens->ratio_q16 * (uint32_t)(24 + st);
    out.ratio_q16 = (uint32_t)((num + 12u) / 24u);
    if (out.ratio_q16 == 0u) out.ratio_q16 = 1u;
    return out;
}

static inline uint16_t frame_cpair(uint16_t enc)
{
    return (uint16_t)((enc + FRAME_CYCLE / 2u) % FRAME_CYCLE);
}

#define FRAME_MAX        120u
#define FRAME_MAX_SPAN    60u

/* deterministic linear spans (tick/sequence scale, no fibo) */
static const uint8_t FRAME_SPANS[4] = { 0, 1, 2, 3 };

typedef struct {
    uint8_t  home_frame;
    uint8_t  span;
    uint8_t  frame_lo;
    uint8_t  frame_hi;
} FrameRange;

static inline FrameRange frame_range(uint16_t enc, uint8_t entropy_class)
{
    FrameRange fr;
    fr.home_frame = (uint8_t)((enc / FRAME_EDGES) % FRAME_MAX);
    fr.span = FRAME_SPANS[entropy_class & 3];
    int lo = (int)fr.home_frame - fr.span;
    int hi = (int)fr.home_frame + fr.span;
    if (lo < 0) lo += FRAME_MAX;
    if (hi >= (int)FRAME_MAX) hi -= FRAME_MAX;
    fr.frame_lo = (uint8_t)((lo + FRAME_MAX) % FRAME_MAX);
    fr.frame_hi = (uint8_t)((hi + FRAME_MAX) % FRAME_MAX);
    return fr;
}

static inline FrameRange frame_range_adaptive(uint16_t enc, uint8_t entropy_score)
{
    FrameRange fr;
    fr.home_frame = (uint8_t)((enc / FRAME_EDGES) % FRAME_MAX);
    /* linear map: score 0..255 -> span 0..(FRAME_MAX_SPAN-1), deterministic */
    uint32_t span = ((uint32_t)entropy_score * (FRAME_MAX_SPAN - 1u)) / 255u;
    if (span >= FRAME_MAX_SPAN) span = FRAME_MAX_SPAN - 1u;
    fr.span = (uint8_t)span;
    int lo = (int)fr.home_frame - fr.span;
    int hi = (int)fr.home_frame + fr.span;
    if (lo < 0) lo += FRAME_MAX;
    if (hi >= (int)FRAME_MAX) hi -= FRAME_MAX;
    fr.frame_lo = (uint8_t)((lo + FRAME_MAX) % FRAME_MAX);
    fr.frame_hi = (uint8_t)((hi + FRAME_MAX) % FRAME_MAX);
    return fr;
}

static inline int frame_in_range(uint16_t enc, uint16_t home_enc, uint8_t entropy_class)
{
    FrameRange fr = frame_range(home_enc, entropy_class);
    uint8_t test_frame = (uint8_t)((enc / FRAME_EDGES) % FRAME_MAX);
    if (fr.span == 0) return test_frame == fr.home_frame;
    int diff = (int)test_frame - (int)fr.home_frame;
    int half = (int)(FRAME_MAX / 2);
    if (diff > half) diff -= (int)FRAME_MAX;
    if (diff < -half) diff += (int)FRAME_MAX;
    return diff >= -(int)fr.span && diff <= (int)fr.span;
}

/* Self-verification: stride-37 walk, 1440-cycle, all invariants.
 * Restored from collection/geo_frame_seek.h — required by fgls_cli.c
 * (frmd_encode guard + `fgls frame-seek-verify` command). */
static inline int geo_frame_seek_verify(void)
{
    /* [T1] stride-37 full cycle on 1440 */
    uint16_t visited[1440] = {0};
    uint16_t e = 0;
    for (uint32_t i = 0; i < FRAME_CYCLE; i++) {
        if (visited[e]) return -1;   /* duplicate */
        visited[e] = 1;
        e = frame_next(e);
    }
    if (e != 0) return -2;           /* must return to start */

    /* [T2] frame_enc / frame_at roundtrip */
    for (uint32_t t = 0; t < 1440u; t++) {
        DualFrame f = frame_seek(t);
        if (f.enc != frame_enc(t))   return -3;
        if (f.face > 11)             return -4;
        if (f.h.group > 2)           return -5;
        if (f.h.edge  > 2)           return -6;
        if (f.p.step  >= FRAME_P_STEPS) return -7;
        if (f.p.sub   > 2)           return -8;
        if (f.ico_idx >= FRAME_ICO_NODES) return -9;
    }

    /* [T3] cpair self-inverse */
    for (uint16_t enc = 0; enc < FRAME_CYCLE; enc++) {
        if (frame_cpair(frame_cpair(enc)) != enc) return -10;
    }

    /* [T4] prev(next(enc)) == enc */
    for (uint16_t enc = 0; enc < FRAME_CYCLE; enc++) {
        if (frame_prev(frame_next(enc)) != enc) return -11;
    }

    /* [T5] 9+3=12 edges: is_skip count over 12 consecutive */
    uint32_t skip_count = 0, active_count = 0;
    for (uint16_t enc = 0; enc < FRAME_EDGES; enc++) {
        DualFrame f = frame_at(enc);
        if (f.h.is_skip) skip_count++;
        else             active_count++;
    }
    if (active_count != FRAME_H_ACTIVE) return -12;  /* must be 9 */
    if (skip_count   != 3u)             return -13;  /* must be 3 */

    /* [T6] phase cycles 0..11 over 144 frames */
    for (uint16_t enc = 0; enc < 144u; enc++) {
        DualFrame f = frame_at(enc);
        if (f.phase >= 12u) return -14;
    }

    return 0;
}

#endif
