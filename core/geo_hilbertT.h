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
 * instead. One marker exists at all times (T head or U-U line).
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

#endif /* GEO_HILBERTT_H */
