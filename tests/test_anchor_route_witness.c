/* tests/test_anchor_route_witness.c — P0: LetterFold integrity witness for
 * anchor routes (anch_route_witness / anch_verify_route / strict check).
 *
 * BUILD: gcc -O2 -Wall -I. -Icore -o build/test_anchor_route_witness tests/test_anchor_route_witness.c -lm
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>

#include "anchor_route.h"

static int g_pass = 0, g_fail = 0;
static void check(int ok, const char *name) {
    if (ok) { g_pass++; printf("  ok %s\n", name); }
    else    { g_fail++; printf("  FAIL %s\n", name); }
}

int main(void) {
    printf("test_anchor_route_witness (P0)\n");

    /* route of bucket indices (K=9) */
    int route[6] = { 0, 3, 1, 7, 2, 5 };
    uint64_t w = anch_route_witness(route, 6);
    check(w != 0, "witness nonzero");
    check(anch_verify_route(route, 6, w) == 1, "verify ok on original");
    /* tamper */
    route[2] = 99;
    check(anch_verify_route(route, 6, w) == 0, "tampered route detected");
    route[2] = 1;
    /* reorder */
    int r2[6] = { 5, 2, 7, 1, 3, 0 };
    check(anch_route_witness(r2, 6) != w, "reordered route -> different witness");
    /* empty */
    check(anch_route_witness(NULL, 0) == 0, "null/empty -> 0");
    check(anch_verify_route(NULL, 0, 0) == 1, "empty verify with 0 expected ok");
    /* strict: build a route whose folds follow the 6-cycle */
    int cyc[6] = { 0, 1, 2, 3, 4, 5 };  /* folds 0..5 */
    check(anch_route_strict_check(cyc, 6) == 1, "cycle walk accepted");
    int bad[3] = { 0, 2, 4 };
    check(anch_route_strict_check(bad, 3) == 0, "non-transition rejected");
    check(anch_route_strict_check(NULL, 0) == 1, "empty strict accepted");

    printf("%d passed, %d failed\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
