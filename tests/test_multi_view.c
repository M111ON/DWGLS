/* test_multi_view.c — Test Multi-View Container (POC).
 *
 * Build: gcc -O2 -Wall -I core -o build/test_multi_view tests/test_multi_view.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "multi_view_container.h"

#define CHECK(cond, msg) do { \
    if (cond) { printf("  PASS: %s\n", msg); passes++; } \
    else { printf("  FAIL: %s\n", msg); fails++; } \
} while(0)

int main(void) {
    int passes = 0, fails = 0;
    MVContainer mv;
    mv_init(&mv);

    printf("=== Multi-View Container (N=%u, views=%d) ===\n", mv.n, mv.nviews);
    for (int i = 0; i < mv.nviews; i++)
        printf("  view %d: %s\n", i, mv.views[i].name);

    /* T1: roundtrip for every view */
    for (int vi = 0; vi < mv.nviews; vi++) {
        char msg[64];
        snprintf(msg, sizeof(msg), "roundtrip view %d (%s)", vi, mv.views[vi].name);
        CHECK(mv_roundtrip(&mv, vi) == 1, msg);
    }

    /* T2: router selects a valid view for each hint */
    for (int h = 0; h < 4; h++) {
        int vi = mv_router(&mv, h);
        char msg[64];
        snprintf(msg, sizeof(msg), "router hint %d -> view %d (valid)", h, vi);
        CHECK(vi >= 0 && vi < mv.nviews, msg);
    }

    /* T3: read via router-selected view matches canonical */
    {
        int vi = mv_router(&mv, 0);
        /* read first 5 slots via selected view */
        int ok = 1;
        for (uint32_t k = 0; k < 5; k++) {
            uint32_t slot = mv.views[vi].order[k];
            if (mv_read(&mv, vi, k) != mv.data[slot]) ok = 0;
        }
        CHECK(ok, "read via router-selected view matches canonical");
    }

    /* T4: pages touched for descent (cell + ancestors) under row_major */
    {
        /* descent set for slot 1000: ancestors in 1:4 pyramid */
        uint32_t slots[8];
        uint32_t i = 1000;
        int nsl = 0;
        for (int L = 0; L < 5; L++) {
            uint32_t div = 1;
            for (int t = 0; t < L; t++) div *= 4;
            uint32_t anc = (i / div) * div;
            /* avoid duplicates */
            int dup = 0;
            for (int s = 0; s < nsl; s++) if (slots[s] == anc) { dup = 1; break; }
            if (!dup) slots[nsl++] = anc;
            if (anc == 0) break;
        }
        uint32_t pg = mv_pages_for_slots(slots, nsl);
        printf("  descent slots for 1000: ");
        for (int s = 0; s < nsl; s++) printf("%u ", slots[s]);
        printf("-> pages=%u\n", pg);
        CHECK(pg > 0, "pages touched computed");
    }

    /* T5: no view exceeds bounds (all order[k] < N) — already in roundtrip, explicit here */
    {
        int ok = 1;
        for (int vi = 0; vi < mv.nviews; vi++)
            for (uint32_t k = 0; k < MV_N; k++)
                if (mv.views[vi].order[k] >= MV_N) { ok = 0; break; }
        CHECK(ok, "all views stay within square bounds");
    }

    mv_free(&mv);
    printf("\n=== Results: %d PASS, %d FAIL ===\n", passes, fails);
    return fails > 0 ? 1 : 0;
}