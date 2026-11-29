/* test_letterfold.c — Deterministic path fold + route integrity check.
 *
 * Verifies the LetterCube & Geometry Balance principle mapped into DWGLS:
 *   1. Constants match the doc (20736, 6 states, 26 pairs, 13 prime, ...).
 *   2. lf_fold6 is deterministic and in range [0,5] over the full field.
 *   3. Reversibility at zero extra storage (unfold6(fold6(p), p/6) == p).
 *   4. State values match doc {234,243,324,342,423,432}.
 *   5. The 6-state cycle is a single cycle covering all 6 states.
 *   6. lf_route_code is deterministic and order-sensitive.
 *   7. Tamper detection: one changed position changes the witness.
 *   8. lf_route_integrity recompute-and-compare.
 *   9. lf_route_strict accepts valid cycle walks, rejects others.
 *  10. Empty/single-element edge cases.
 *
 * Build: gcc -O2 -Wall -Icore -o build/test_letterfold tests/test_letterfold.c -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "tess_resolver.h"
#include "geo_letterfold.h"

static int pass = 0, fail = 0;
#define CHECK(cond, msg) do { \
    if (cond) { pass++; } \
    else { fail++; printf("  FAIL: %s\n", msg); } \
} while(0)

int main(void) {
    printf("=== LetterFold (deterministic path fold + route integrity) ===\n\n");

    /* Test 1: constants match doc */
    printf("Test 1: Constants match doc\n");
    {
        CHECK(LF_EQUILIBRIUM_BASE == 20736u, "base = 20736");
        CHECK(LF_STATES == 6u, "6 states");
        CHECK(LF_STATE_QUOTIENT == 3456u, "quotient = 3456");
        CHECK(LF_CORE_PRIME == 13u, "core prime = 13");
        CHECK(LF_LETTER_PAIRS == 26u, "26 letter pairs");
        CHECK(LF_LETTERS == 52u, "52 letters");
        CHECK(LF_OFFSET_DELTA == 1872, "offset delta = 1872");
        CHECK(LF_BRIDGE_BASE == 208u, "bridge base = 208");
        CHECK(LF_EXPANDED_SPACE == 34560u, "expanded space = 34560");
        CHECK(LF_STATES * LF_STATE_QUOTIENT == LF_EQUILIBRIUM_BASE, "6*3456=20736");
        CHECK(LF_LETTER_PAIRS * 8u == LF_BRIDGE_BASE, "26*8=208");
    }

    /* Test 2: state values match doc */
    printf("\nTest 2: State values match doc {234,243,324,342,423,432}\n");
    {
        uint32_t want[6] = {234u,243u,324u,342u,423u,432u};
        int ok = 1;
        for (int i = 0; i < 6; i++) if (LF_STATE_VALUES[i] != want[i]) { ok = 0; break; }
        CHECK(ok, "LF_STATE_VALUES == doc values");
        for (int i = 0; i < 6; i++)
            CHECK(lf_state_value((uint8_t)i) == want[i], "lf_state_value roundtrip");
    }

    /* Test 3: fold6 deterministic + in range over full field */
    printf("\nTest 3: lf_fold6 deterministic + range (full 20736)\n");
    {
        int ok = 1;
        for (uint32_t p = 0; p < TESS_TOTAL_SLOTS; p++) {
            uint8_t c1 = lf_fold6(p);
            uint8_t c2 = lf_fold6(p);
            if (c1 != c2) { ok = 0; break; }
            if (c1 >= LF_STATES) { ok = 0; break; }
        }
        CHECK(ok, "fold6 deterministic + in [0,5] for all 20736");
    }

    /* Test 4: reversibility at zero extra storage */
    printf("\nTest 4: Reversibility (unfold6(fold6(p), p/6) == p)\n");
    {
        int ok = 1;
        for (uint32_t p = 0; p < TESS_TOTAL_SLOTS; p++) {
            uint8_t c = lf_fold6(p);
            uint32_t q = p / LF_STATES;
            if (lf_unfold6(c, q) != p) { ok = 0; break; }
        }
        CHECK(ok, "all 20736 positions reversible");
    }

    /* Test 5: 6-cycle is a single cycle covering all states */
    printf("\nTest 5: 6-state cycle (single cycle, all 6 states)\n");
    {
        uint8_t seen[LF_STATES] = {0};
        uint8_t cur = 0;
        int ok = 1;
        for (int i = 0; i < (int)LF_STATES; i++) {
            if (seen[cur]) { ok = 0; break; }
            seen[cur] = 1;
            if (!lf_is_transition(cur, (uint8_t)((cur + 1) % LF_STATES))) { ok = 0; break; }
            cur = (uint8_t)((cur + 1) % LF_STATES);
        }
        if (ok) for (int i = 0; i < (int)LF_STATES; i++) if (!seen[i]) { ok = 0; break; }
        CHECK(ok, "single 6-cycle covers all states");
        /* successor of last wraps to first */
        CHECK(lf_is_transition(5, 0) == 1, "5->0 wrap transition");
        CHECK(lf_is_transition(0, 2) == 0, "0->2 not a transition");
    }

    /* Test 6: route code determinism */
    printf("\nTest 6: lf_route_code deterministic\n");
    {
        uint32_t r[5] = {0, 1000, 20735, 42, 9999};
        uint64_t a = lf_route_code(r, 5);
        uint64_t b = lf_route_code(r, 5);
        CHECK(a == b, "same route -> same code");
        CHECK(a != 0, "code nonzero");
    }

    /* Test 7: tamper detection */
    printf("\nTest 7: Tamper detection (one position changed)\n");
    {
        uint32_t r[4] = {10, 20, 30, 40};
        uint64_t base = lf_route_code(r, 4);
        int detected = 0;
        for (int idx = 0; idx < 4; idx++) {
            uint32_t r2[4] = {10, 20, 30, 40};
            r2[idx] += 1;  /* tamper */
            if (lf_route_code(r2, 4) != base) detected++;
        }
        CHECK(detected == 4, "all 4 single-position tampers detected");
    }

    /* Test 8: order sensitivity */
    printf("\nTest 8: Order sensitivity\n");
    {
        uint32_t r1[3] = {1, 2, 3};
        uint32_t r2[3] = {3, 2, 1};
        CHECK(lf_route_code(r1, 3) != lf_route_code(r2, 3), "reordered route -> different code");
    }

    /* Test 9: lf_route_integrity recompute-and-compare */
    printf("\nTest 9: lf_route_integrity\n");
    {
        uint32_t r[3] = {5, 5, 5};
        uint64_t w = lf_route_code(r, 3);
        CHECK(lf_route_integrity(r, 3, w) == 1, "matching witness -> ok");
        uint32_t r2[3] = {5, 6, 5};
        CHECK(lf_route_integrity(r2, 3, w) == 0, "tampered -> mismatch");
    }

    /* Test 10: lf_route_strict cycle check */
    printf("\nTest 10: lf_route_strict (6-cycle walk)\n");
    {
        /* Build a route whose folds follow the cycle: 0->1->2->3->4->5 */
        /* positions with fold6 == i: pick pos = i (since i < 6) */
        uint32_t r[6] = {0, 1, 2, 3, 4, 5};  /* folds 0,1,2,3,4,5 */
        CHECK(lf_route_strict(r, 6) == 1, "cycle walk 0->1->2->3->4->5 accepted");
        uint32_t r2[3] = {0, 2, 4};  /* 0->2 skip (not transition) */
        CHECK(lf_route_strict(r2, 3) == 0, "non-transition 0->2 rejected");
        /* edge cases */
        CHECK(lf_route_strict(NULL, 0) == 1, "empty route accepted");
        uint32_t r3[1] = {7};
        CHECK(lf_route_strict(r3, 1) == 1, "single element accepted");
    }

    /* Test 11: lf_verify self-check */
    printf("\nTest 11: lf_verify (all checks)\n");
    {
        CHECK(lf_verify() == 0, "lf_verify() == 0");
    }

    /* Test 12: edge cases for fold6 (out of range input) */
    printf("\nTest 12: fold6 out-of-range input wraps\n");
    {
        CHECK(lf_fold6(20736) == lf_fold6(0), "20736 wraps to 0");
        CHECK(lf_fold6(20737) == lf_fold6(1), "20737 wraps to 1");
    }

    /* Test 13: real route (stride-37 walk over the field) integrity */
    printf("\nTest 13: Real route (stride-37 walk) integrity + tamper\n");
    {
        #define N 64
        uint32_t route[N];
        uint32_t pos = 0;
        for (int i = 0; i < N; i++) {
            route[i] = pos;
            pos = (pos + 37) % TESS_TOTAL_SLOTS;
        }
        uint64_t w = lf_route_code(route, N);
        CHECK(w != 0, "real route witness nonzero");
        CHECK(lf_route_integrity(route, N, w) == 1, "real route integrity ok");
        route[N/2] ^= 1;
        CHECK(lf_route_integrity(route, N, w) == 0, "tampered real route detected");
        route[N/2] ^= 1;
        for (int i = 0; i < N/2; i++) {
            uint32_t t = route[i]; route[i] = route[N-1-i]; route[N-1-i] = t;
        }
        CHECK(lf_route_code(route, N) != w, "reordered real route -> different witness");
        #undef N
    }

    printf("\n=== Results: %d PASS, %d FAIL ===\n", pass, fail);
    return fail > 0 ? 1 : 0;
}
