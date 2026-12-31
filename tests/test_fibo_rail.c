/* test_fibo_rail.c — fibo ring72 -> rail_sync bridge (LAB item3) */
#include <stdio.h>
#include "geo_fibo_rail.h"

/* simulate the real countdown semantics of fibo_clock_tick L1 */
static uint16_t c72_sim(uint64_t ticks) {
    uint16_t c = 72;
    for (uint64_t i = 0; i < ticks; i++) { if (--c == 0) c = 72; }
    return c;
}

int main(void) {
    int fails = 0;
    if (fibo_rail_verify() != 0) { printf("FAIL fibo_rail_verify rc=%d\n", fibo_rail_verify()); fails++; }
    for (uint64_t t = 0; t < 720; t++) {   /* 10 full turns, step by step */
        uint16_t deg = fibo_c72_to_rail_deg(c72_sim(t));
        uint16_t want = (uint16_t)((t % 72) * 5);
        if (deg != want) { printf("FAIL t=%llu c72deg=%u want=%u\n",
            (unsigned long long)t, deg, want); fails++; break; }
        if (fibo_tick_to_rail_deg(t) != deg) { printf("FAIL tick mismatch t=%llu\n",
            (unsigned long long)t); fails++; break; }
    }
    /* rail_sync fed by fibo: ready exactly at each full turn */
    for (uint64_t t = 0; t <= 144; t += 72)
        if (!fibo_rail_ready(c72_sim(t), 0)) { printf("FAIL ready t=%llu\n", (unsigned long long)t); fails++; }
    if (!fails) printf("test_fibo_rail: ALL PASS (720 ticks exact, ring72 x5deg)\n");
    return fails ? 1 : 0;
}
