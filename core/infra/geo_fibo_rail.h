/*
 * geo_fibo_rail.h — Fibo clock ring72 -> rail_sync angle bridge
 * ═══════════════════════════════════════════════════════════════
 * geo_fibo_clock.h (hbv_bundle) runs countdown rings 17/72/144/720.
 * geo_rail_sync.h speaks degrees 0..359, ready = exact target.
 * Only ring72 maps exactly: 360/72 = 5 deg per step, no fractions.
 * (ring144 step = 2.5 deg never hits odd targets; ring17 ∤ 360.)
 *
 * Standalone on purpose: takes the raw c72 countdown value, so no
 * include of the fibo header (and its pogls_fold/thirdeye deps) is
 * needed on the infra side. c72 semantics (geo_fibo_clock.h):
 * init 72, each tick --c72, at 0 reset to 72.
 *   position = (72 - c72) % 72      angle = position * 5
 * c72=72 (init / just wrapped) -> pos 0 -> 0 deg; c72=71 -> 5 deg.
 *
 * No malloc. No float. Stateless O(1).
 * ═══════════════════════════════════════════════════════════════
 */

#ifndef GEO_FIBO_RAIL_H
#define GEO_FIBO_RAIL_H

#include <stdint.h>
#include <stdbool.h>
#include "geo_rail_sync.h"

#define FIBO_RAIL_RING72   72u
#define FIBO_RAIL_DEG_STEP 5u   /* 360 / 72, exact */

/* countdown value -> ring position 0..71 (c72=72 and c72=0 both = 0) */
static inline uint8_t fibo_c72_pos(uint16_t c72) {
    return (uint8_t)((FIBO_RAIL_RING72 - (c72 % FIBO_RAIL_RING72)) % FIBO_RAIL_RING72);
}

/* countdown value -> rail angle 0..355 */
static inline uint16_t fibo_c72_to_rail_deg(uint16_t c72) {
    return (uint16_t)(fibo_c72_pos(c72) * FIBO_RAIL_DEG_STEP);
}

/* elapsed ticks -> rail angle (same ring, forward counter) */
static inline uint16_t fibo_tick_to_rail_deg(uint64_t ticks) {
    return (uint16_t)((ticks % FIBO_RAIL_RING72) * FIBO_RAIL_DEG_STEP);
}

/* rail-sync ready/arriving checks fed straight from the fibo ring */
static inline bool fibo_rail_ready(uint16_t c72, uint16_t expected_deg) {
    return rail_sync_ready(fibo_c72_to_rail_deg(c72), expected_deg);
}
static inline bool fibo_rail_arriving(uint16_t c72, uint16_t expected_deg) {
    return rail_sync_arriving(fibo_c72_to_rail_deg(c72), expected_deg);
}

static inline int fibo_rail_verify(void) {
    if (rail_sync_verify() != 0) return -1;
    if (fibo_c72_to_rail_deg(72) != 0) return -2;    /* init/wrap */
    if (fibo_c72_to_rail_deg(0) != 0) return -3;     /* pre-reset instant */
    if (fibo_c72_to_rail_deg(71) != 5) return -4;    /* 1 tick */
    if (fibo_c72_to_rail_deg(1) != 355) return -5;   /* 71 ticks */
    for (uint32_t p = 0; p < 72; p++) {              /* every step exact */
        uint16_t c72 = (uint16_t)((72 - p) % 72); if (c72 == 0) c72 = 72;
        if (fibo_c72_to_rail_deg(c72) != (uint16_t)(p * 5)) return -6;
        if (fibo_tick_to_rail_deg(p) != (uint16_t)(p * 5)) return -7;
    }
    if (fibo_tick_to_rail_deg(72) != 0) return -8;   /* full turn wraps */
    if (!fibo_rail_ready(72, 0)) return -9;
    if (fibo_rail_ready(71, 0)) return -10;
    if (fibo_rail_ready(71, 360 % 360 + 5) != true) return -11;
    if (!fibo_rail_arriving(65, 30)) return -12;     /* pos7=35deg, dist5 < 24 */
    if (fibo_rail_arriving(72, 24)) return -13;      /* dist == THRESH: not arriving */
    return 0;
}

#endif /* GEO_FIBO_RAIL_H */
