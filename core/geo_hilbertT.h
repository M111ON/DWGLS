/*
 * geo_hilbertT.h - Hilbert T orientation code (owner, 2026-12-30).
 *
 * The heading of a block is carried by a single '1' in a 4-slot one-hot
 * code [#]###, drawn as a T: bar + stem. The stem is what remains ahead
 * after the walk has passed (H rotated 90deg, bottom bar walked past ->
 * only T remains). '+' and 'X' cannot encode heading: fully symmetric,
 * every rotation looks identical (an arrow without a tip). The T's bar
 * and stem differ, so its 4 rotations are distinguishable by themselves.
 *
 * Codes (slot order is the rotation order):
 *   1000  T        stem down from top bar (head on top = north)
 *   0100  -|       U-U line on the left
 *   0010  invT     U-U line on top (owner types _|_ ; no glyph on keyboard)
 *   0001  |-       U-U line on the right
 * Exactly one '1' is ever set; the other slots are 0. Reading rule: if
 * the T head is on top, up is north. If there is no T head on top, up is
 * NOT north -- read orientation from the invisible U-U line position
 * instead. One marker exists at all times (T head or U-U line), and
 * the U-U line always sits in the slot OPPOSITE the T head.
 *
 * Crown pairing (neighbour seams, 2x2 red lines): left-to-left = left
 * pair; right-to-left = bottom pair; right-to-right = right pair;
 * no connection = the horizontal line itself (the only line in 4x4
 * that connects to nothing).
 *
 * This header encodes ONLY the orientation code and its dihedral action
 * (rotation cycle + mirror). It does not replace geo_hilbert4x4_202.h
 * block ordering; it labels the heading state a block carries.
 * Verified by tests/test_hilbertT.c (probe: hilbertT_probe.py).
 * No malloc. Pure int.
 */

#ifndef GEO_HILBERTT_H
#define GEO_HILBERTT_H

#include <stdint.h>

/* One-hot codes as 4-bit values, MSB = slot 0. */
#define HT_CODE_T    0x8u   /* 1000 */
#define HT_CODE_L    0x4u   /* 0100 */
#define HT_CODE_IT   0x2u   /* 0010 */
#define HT_CODE_R    0x1u   /* 0001 */

/* Glyph ids double as slot indices 0..3 in rotation order. */
#define HT_GLYPH_T   0u
#define HT_GLYPH_L   1u
#define HT_GLYPH_IT  2u
#define HT_GLYPH_R   3u

static const uint8_t HT_CODES[4] = { HT_CODE_T, HT_CODE_L, HT_CODE_IT, HT_CODE_R };

/* Valid iff exactly one bit set and inside the 4 slots. */
static inline int ht_valid(uint32_t code)
{
    return code != 0u && code <= 0x8u && (code & (code - 1u)) == 0u;
}

/* Slot index 0..3 of the single '1', or -1 when invalid. */
static inline int ht_index(uint32_t code)
{
    switch (code) {
    case HT_CODE_T:  return 0;
    case HT_CODE_L:  return 1;
    case HT_CODE_IT: return 2;
    case HT_CODE_R:  return 3;
    default:         return -1;
    }
}

static inline uint32_t ht_code_of_index(uint32_t idx)
{
    return HT_CODES[idx & 3u];
}

/* 90-degree rotation step: index+1 mod 4 (single '1' moves one slot).
 * rot^4 = id; no code is a fixed point of rot or rot^2. */
static inline uint32_t ht_rot90(uint32_t code)
{
    int i = ht_index(code);
    return i < 0 ? 0u : HT_CODES[(i + 1) & 3];
}

static inline uint32_t ht_rot180(uint32_t code)
{
    return ht_rot90(ht_rot90(code));
}

/* Mirror left-right, glyph view: T and inverted-T are mirror-symmetric
 * (fixed); -| and |- swap. In index arithmetic mirror is i -> -i mod 4,
 * which satisfies the dihedral relation s.r.s = r^-1 (checked in tests):
 * reflection is never confused with a rotation by the code table. */
static inline uint32_t ht_mirror(uint32_t code)
{
    int i = ht_index(code);
    return i < 0 ? 0u : HT_CODES[(4 - i) & 3];
}

/* Symmetric glyphs (mirror fixes them): T and inverted T. */
static inline int ht_mirror_symmetric(uint32_t code)
{
    int i = ht_index(code);
    return i >= 0 && (i & 1) == 0;
}

/* Opposite heading = rot180. */
static inline uint32_t ht_opposite(uint32_t code)
{
    return ht_rot180(code);
}

/* Turn from one heading to another, in rotation-order steps:
 * (to - from) & 3. 0 = straight, 1 = one rot90 step, 2 = about-turn,
 * 3 = one step back. -1 if either code is invalid.
 * Convention note: slot order follows the rotation cycle
 * 1000 -> 0100 -> 0010 -> 0001 as drawn (clockwise glyph rotation).
 * Read slots as marker sides and headings run N,E,S,W; read the STEM
 * direction instead and they run N,W,S,E. ht_turn counts steps in
 * rotation order either way — callers pick the compass convention. */
static inline int ht_turn(uint32_t from, uint32_t to)
{
    int a = ht_index(from), b = ht_index(to);
    if (a < 0 || b < 0) return -1;
    return (b - a) & 3;
}

/* Slot of the invisible U-U line: always OPPOSITE the T-head slot
 * (head at slot i -> U-U line at slot (i+2)&3). -1 if invalid. */
static inline int ht_uu_index(uint32_t code)
{
    int i = ht_index(code);
    return i < 0 ? -1 : (i + 2) & 3;
}

/* Compact storage: 2-bit index instead of the 4-bit one-hot.
 * Roundtrip is exact for valid codes, but validation power is lost:
 * every 2-bit value is a legal heading, whereas ht_valid catches
 * 0-bit and multi-bit corruption in the one-hot form. */
static inline int ht_to_index2(uint32_t code) { return ht_index(code); }
static inline uint32_t ht_from_index2(uint32_t idx) { return HT_CODES[idx & 3u]; }

/* Crown pairing (neighbour seams): classify how two adjacent blocks'
 * side lines meet. my_side/nb_side: HT_SIDE_LEFT / HT_SIDE_RIGHT /
 * HT_SIDE_NONE (no line on that side). Returns HT_CROWN_LEFT_PAIR
 * (left-to-left), HT_CROWN_BOTTOM_PAIR (right-to-left),
 * HT_CROWN_RIGHT_PAIR (right-to-right), HT_CROWN_NONE (the horizontal
 * line itself — the only 4x4 line connecting to nothing; either side
 * NONE), or -1 for the unlisted left-to-right pairing / invalid side.
 * Literal encoding of the header comment rule above. */
#define HT_SIDE_LEFT  0
#define HT_SIDE_RIGHT 1
#define HT_SIDE_NONE  2
#define HT_CROWN_LEFT_PAIR   0
#define HT_CROWN_BOTTOM_PAIR 1
#define HT_CROWN_RIGHT_PAIR  2
#define HT_CROWN_NONE        3
static inline int ht_crown_pair(int my_side, int nb_side)
{
    if (my_side < 0 || my_side > 2 || nb_side < 0 || nb_side > 2) return -1;
    if (my_side == HT_SIDE_NONE || nb_side == HT_SIDE_NONE) return HT_CROWN_NONE;
    if (my_side == HT_SIDE_LEFT && nb_side == HT_SIDE_LEFT)   return HT_CROWN_LEFT_PAIR;
    if (my_side == HT_SIDE_RIGHT && nb_side == HT_SIDE_LEFT)  return HT_CROWN_BOTTOM_PAIR;
    if (my_side == HT_SIDE_RIGHT && nb_side == HT_SIDE_RIGHT) return HT_CROWN_RIGHT_PAIR;
    return -1; /* left-to-right: not a crown pairing in the 4x4 rule */
}

/* Per-plane only: this code carries heading within ONE plane. A 3D
 * heading needs an extra plane index (which plane the T lives in);
 * the one-hot slot alone cannot express it. */

#endif /* GEO_HILBERTT_H */
