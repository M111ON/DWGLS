/* test_scale_meet.c — two independent scalers meeting at 1:1.
 *
 * Owner's open question (2026-12-07): if scaling lives at the pointer, two parties
 * each zoom on their own — what happens when they meet at ratio 1:1?
 *
 * Owner's clarification: scaling actually travels through the FAN24 GEAR
 * (core/fan24_gear.h), not through the shape. The gear never compares an absolute
 * W: it stores Δ = (to - from + 144) % 144 = 24q + r as {q:3b|dc:3b|dx:2b} and the
 * reader reconstructs backwards from its OWN current w (enter-anywhere, lossless).
 * So the gear carries q = rim turns, which is what an absolute W cannot express.
 *
 * THIS FILE measures the scale_bridge ring view only (s = 2^(-W/12), W = teeth
 * mod 144), to show the alias the gear avoids. It is NOT the gear's meeting rule.
 *
 * BUILD: gcc -std=c11 -Icore -o build/test_scale_meet tests/test_scale_meet.c -lm
 */
#include <stdio.h>
#include <math.h>
#include "scale_bridge.h"

static int fails = 0;
static void P(const char *name, int cond, const char *detail) {
    printf("  [%s] %s%s%s\n", cond ? "PASS" : "FAIL", name,
           detail && *detail ? "  " : "", detail ? detail : "");
    if (!cond) fails++;
}

int main(void) {
    char buf[256];

    /* T1 — the ring is a bijection: any tooth maps to a scale and back. */
    {
        int ok = 1;
        for (uint32_t w = 0; w < SBR_RING; w++)
            if (sbr_scale_to_ring(sbr_w_to_scale(w)) != w) ok = 0;
        P("T1 ring W<->s roundtrip over all 144 teeth", ok, "");
    }

    /* T2 — two parties 12 octaves apart both land on the same tooth. */
    {
        double s_home = exp2(-0.0 / 12.0);      /* teeth 0    -> s = 1.0      */
        double s_deep = exp2(-144.0 / 12.0);    /* teeth 144  -> s = 2^-12    */
        uint32_t w_home = sbr_scale_to_ring(s_home);
        uint32_t w_deep = sbr_scale_to_ring(s_deep);
        snprintf(buf, sizeof buf, "w_home=%u w_deep=%u  s_home/s_deep=%.0f",
                 w_home, w_deep, s_home / s_deep);
        P("T2 teeth 0 and teeth 144 share one tooth (alias)", w_home == 0 && w_deep == 0, buf);

        snprintf(buf, sizeof buf, "ring dW=%u (says 1:1) vs true ratio %.0f:1",
                 sbr_step_teeth(w_deep, w_home), s_home / s_deep);
        P("T2 ring distance says 1:1 while true ratio is 4096:1",
          sbr_step_teeth(w_deep, w_home) == 0 && fabs(s_home / s_deep - 4096.0) < 1e-6, buf);
    }

    /* T3 — same continuous teeth => exactly the same scale, ratio is 1.0 bit-exact. */
    {
        int64_t tA = -24, tB = -24;
        double a = exp2((double)tA / 12.0), b = exp2((double)tB / 12.0);
        snprintf(buf, sizeof buf, "sA=%.17g sB=%.17g", a, b);
        P("T3 equal teeth => ratio exactly 1.0", a == b, buf);
    }

    /* T4 — ring step ratio: 12 teeth = one octave = 1/2, 24 = 1/4. */
    {
        snprintf(buf, sizeof buf, "dW12=%.17g dW24=%.17g",
                 sbr_step_ratio(0, 12), sbr_step_ratio(0, 24));
        P("T4 dW=12 -> 0.5, dW=24 -> 0.25",
          fabs(sbr_step_ratio(0, 12) - 0.5) < 1e-15 &&
          fabs(sbr_step_ratio(0, 24) - 0.25) < 1e-15, buf);
    }

    /* T5 — hyperbolic is a predicate on the pointer's scale, not a container state. */
    {
        P("T5 hyper boundary s=0.5 (W=12) not hyper, s=0.49 (W=13) hyper",
          !sbr_is_hyperbolic_scale(0.5) && sbr_is_hyperbolic_scale(0.49) &&
          !sbr_w_is_hyperbolic(12) && sbr_w_is_hyperbolic(13), "");
    }

    /* T6 — triangle axes shift the boundary by +6 teeth (from geo_box_axes). */
    {
        GBA_Address sq = gba_make(0, 13, 0);   /* xyz axis: W=13 -> hyper */
        GBA_Address tri = gba_make(3, 13, 0);  /* ijk axis: W=13 -> not yet */
        snprintf(buf, sizeof buf, "xyz13=%d tri13=%d",
                 sbr_gba_is_hyperbolic(sq), sbr_gba_is_hyperbolic(tri));
        P("T6 triangle axis boundary is W+6",
          sbr_gba_is_hyperbolic(sq) && !sbr_gba_is_hyperbolic(tri), buf);
    }

    /* T7 — the meeting rule that is actually sound: compare continuous teeth. */
    {
        int64_t tA = -36, tB = -36;            /* both 3 octaves in */
        int same_teeth = (tA == tB);
        uint32_t wA = sbr_scale_to_ring(exp2((double)tA / 12.0));
        uint32_t wB = sbr_scale_to_ring(exp2((double)tB / 12.0));
        snprintf(buf, sizeof buf, "wA=%u wB=%u", wA, wB);
        P("T7 teeth equality implies tooth equality (sound direction)",
          same_teeth && wA == wB, buf);
    }

    printf("\n%s (%d fail%s)\n", fails ? "FAIL" : "PASS", fails, fails == 1 ? "" : "s");
    return fails ? 1 : 0;
}