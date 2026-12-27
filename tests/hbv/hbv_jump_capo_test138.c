/* Round138 test of the PROPOSED (not applied to D:/FGLS_new) JUMP_CAPO wiring patch.
   Compiled against hbv_138_patch/geo_jump.h (workspace copy). Original header:
   JUMP_CAPO fell through to default (node+1) in geo_jump/geo_jump_r. */
#define GEO_JUMP_INLINE
#include <stdio.h>
#include <stdint.h>
#include "geo_jump.h"

static uint32_t capo_ref(uint32_t node, uint32_t key) { return GEO_WRAP(node + (uint64_t)key * GEO_TOWER); }

int main(void) {
    uint32_t fail = 0, capo_fail = 0, total = 0;
    /* exhaustive-ish: all slots x tower keys sampled + wrap edges */
    uint32_t keys[] = {0,1,2,3,27,28,56,68,143,144,145,1000};
    for (unsigned ki = 0; ki < sizeof(keys)/sizeof(keys[0]); ki++) {
        for (uint32_t slot = 0; slot < GEO_TOWER; slot++) {
            uint32_t node = slot;
            uint32_t want = capo_ref(node, keys[ki]);
            total++;
            if (geo_jump(node, JUMP_CAPO, keys[ki]) != want) capo_fail++;
            GeoJumpRouter r = { JUMP_CAPO, keys[ki], 0, 0 };
            if (geo_jump_r(node, &r) != want) capo_fail++;
            if (geo_capo(node, keys[ki]) != want) capo_fail++;
        }
    }
    /* arbitrary nodes across field vs geo_capo */
    for (uint32_t node = 0; node < GEO_FULL; node += 97) {
        for (unsigned ki = 0; ki < sizeof(keys)/sizeof(keys[0]); ki++) {
            total++;
            if (geo_jump(node, JUMP_CAPO, keys[ki]) != geo_capo(node, keys[ki])) capo_fail++;
        }
    }
    /* regression spot-checks on untouched types */
    if (geo_jump(12345, JUMP_MOD, 5) != GEO_WRAP(12345u * 5u)) fail++;
    if (geo_jump(20735, (GeoJumpType)99, 0) != 0u) fail++; /* default node+1 wraps */
    if (geo_clock_tick(0) != 0u || geo_pentagon_id(0) != 1u) fail++;
    printf("capo_cases=%u capo_fail=%u regression_fail=%u\n", total, capo_fail, fail);
    printf("example: geo_jump(64,JUMP_CAPO,28)=%u geo_capo=%u (tower28 slot64)\n",
           geo_jump(64, JUMP_CAPO, 28), geo_capo(64, 28));
    /* owner ladder checks: 768/6=128, 768*4.5=3456, 3456/24=144, 2304/192=12, 27648=20736+6912=20736+2304*3 */
    printf("ladder: 768/6=%u 3456/24=%u 2304/192=%u field27648-eq=%d 3456%%144=%u 2304=144*16=%d residual6912/144=%u towers\n",
           768/6, 3456/24, 2304/192, (27648 == 20736 + 2304*3), 3456%144, (2304 == 144*16), 6912/144);
    int ok = (capo_fail == 0 && fail == 0);
    printf(ok ? "JUMP_CAPO PATCH TEST PASS\n" : "JUMP_CAPO PATCH TEST FAIL\n");
    return ok ? 0 : 1;
}
