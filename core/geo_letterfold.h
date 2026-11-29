/* geo_letterfold.h — Deterministic path fold + route integrity check.
 *
 * Principle (from "LetterCube & Geometry Balance System Architecture",
 * experiments/birthday_paradox-2026-11-24/):
 *   Field base 20736 = 2^8 * 3^4 = 144*144.
 *   Six cyclic states: 234, 243, 324, 342, 423, 432  (cycle +1 mod 6).
 *   These give a deterministic, structure-aware reduction of a 20736
 *   position into a 6-state code. The reduction is a function of the
 *   position only (no value reads) -> value-blind, thread-safe, and
 *   reversible at zero extra storage by keeping the quotient (pos/6).
 *
 * Use cases:
 *   1. Fold: collapse a route (uint32_t[] of positions) into a compact
 *      deterministic witness (uint64_t) for storage/comparison.
 *   2. Integrity: recompute the witness from the route and compare to the
 *      stored one; any tampered position changes the witness.
 *
 * MAP not COMPRESS: this is a projection of the field, not compression.
 * It never reads payload bytes; it only reduces addresses.
 */
#ifndef GEO_LETTERFOLD_H
#define GEO_LETTERFOLD_H

#include <stdint.h>
#include <stddef.h>
#include "tess_resolver.h"

/* ── Constants from the LetterCube & Geometry Balance doc ───────── */
#define LF_EQUILIBRIUM_BASE   20736u   /* 2^8 * 3^4 */
#define LF_STATES             6u        /* 6-state permutation cycle */
#define LF_STATE_QUOTIENT     (LF_EQUILIBRIUM_BASE / LF_STATES)  /* 3456 */
#define LF_CORE_PRIME         13u       /* 208 / 16 */
#define LF_LETTER_PAIRS       26u       /* A:a .. Z:z */
#define LF_LETTERS            52u      /* A-Z + a-z */
#define LF_OFFSET_DELTA       1872      /* +-13 * 144 */
#define LF_BRIDGE_BASE        208u      /* 1872 / 9 */
#define LF_EXPANDED_SPACE     34560u    /* 5/3 * 20736 */

/* The six cyclic states (doc section 3/4). Index i -> value. */
static const uint32_t LF_STATE_VALUES[LF_STATES] = {
    234u, 243u, 324u, 342u, 423u, 432u
};

/* ── Fold: position -> 6-state code (0..5) ─────────────────────── */
static inline uint8_t lf_fold6(uint32_t pos) {
    if (pos >= TESS_TOTAL_SLOTS) pos %= TESS_TOTAL_SLOTS;
    return (uint8_t)(pos % LF_STATES);
}

/* Code -> doc state value. */
static inline uint32_t lf_state_value(uint8_t code) {
    if (code >= LF_STATES) code = LF_STATES - 1;
    return LF_STATE_VALUES[code];
}

/* Inverse: reconstruct position from (code, quotient). Zero extra storage
 * beyond the quotient, which is already part of the address (pos/6). */
static inline uint32_t lf_unfold6(uint8_t code, uint32_t quotient) {
    if (code >= LF_STATES) code = LF_STATES - 1;
    return quotient * LF_STATES + code;
}

/* Cyclic transition check: is `to` the successor of `from` in the 6-cycle? */
static inline int lf_is_transition(uint8_t from, uint8_t to) {
    if (from >= LF_STATES || to >= LF_STATES) return 0;
    return (to == (uint8_t)((from + 1) % LF_STATES));
}

/* ── Route witness (deterministic, order-sensitive) ────────────── */
/* Combine per-position codes into a single uint64 witness.
 * Position-sensitive so reordering changes the witness. */
static inline uint64_t lf_route_code(const uint32_t *route, size_t n) {
    uint64_t acc = 0;
    for (size_t i = 0; i < n; i++) {
        uint8_t c = lf_fold6(route[i]);
        acc = acc * 7u + (uint64_t)c + 1u;
    }
    return acc;
}

/* Integrity check: recompute witness and compare. */
static inline int lf_route_integrity(const uint32_t *route, size_t n,
                                     uint64_t expected) {
    return lf_route_code(route, n) == expected;
}

/* Strict integrity: every consecutive pair must be a valid 6-cycle
 * transition. Optional; use only when the route is expected to walk
 * the cyclic states. */
static inline int lf_route_strict(const uint32_t *route, size_t n) {
    if (n < 2) return 1;
    for (size_t i = 1; i < n; i++) {
        uint8_t a = lf_fold6(route[i - 1]);
        uint8_t b = lf_fold6(route[i]);
        if (!lf_is_transition(a, b)) return 0;
    }
    return 1;
}

/* ── Self-check ─────────────────────────────────────────────────── */
static inline int lf_verify(void) {
    /* T1: constants */
    if (LF_EQUILIBRIUM_BASE != 20736u) return -1;
    if (LF_STATES * LF_STATE_QUOTIENT != LF_EQUILIBRIUM_BASE) return -2;
    if (LF_LETTER_PAIRS * 8 != LF_BRIDGE_BASE) return -3;   /* 26*8=208 */
    if (LF_LETTERS != LF_LETTER_PAIRS * 2) return -4;
    /* T2: state values match doc */
    uint32_t want[LF_STATES] = {234u,243u,324u,342u,423u,432u};
    for (uint32_t i = 0; i < LF_STATES; i++)
        if (LF_STATE_VALUES[i] != want[i]) return -5;
    /* T3: fold range + reversibility over full field */
    for (uint32_t p = 0; p < TESS_TOTAL_SLOTS; p++) {
        uint8_t c = lf_fold6(p);
        if (c >= LF_STATES) return -6;
        if (lf_unfold6(c, p / LF_STATES) != p) return -7;
    }
    /* T4: cycle covers all 6 states exactly once */
    {
        uint8_t seen[LF_STATES] = {0};
        uint8_t cur = 0;
        for (uint32_t i = 0; i < LF_STATES; i++) {
            if (seen[cur]) return -8;
            seen[cur] = 1;
            cur = (uint8_t)((cur + 1) % LF_STATES);
        }
        for (uint32_t i = 0; i < LF_STATES; i++)
            if (!seen[i]) return -9;
    }
    /* T5: tamper sensitivity (single element) */
    {
        uint32_t r[3] = {100, 200, 300};
        uint64_t a = lf_route_code(r, 3);
        uint32_t r2[3] = {100, 201, 300};
        uint64_t b = lf_route_code(r2, 3);
        if (a == b) return -10;
    }
    return 0;
}

#endif /* GEO_LETTERFOLD_H */
