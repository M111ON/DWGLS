/* test_tring_temporal.c — hbv_bundle tring addr + temporal ring usable?
 * tring_addr: tile encode bounds/zones + built-in roundtrip verify.
 * temporal ring: init/tick/valid-next/snap/gap over the 720 walk.
 * BUILD: gcc -O2 -Wall tests/test_tring_temporal.c -o /tmp/tring
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include "../collection/geopixel/hbv_bundle/geo_tring_addr.h"
#include "../collection/geopixel/hbv_bundle/core/core/geo_temporal_ring.h"

static int fails = 0;
#define CHECK(c, msg) do { if (!(c)) { printf("FAIL: %s\n", msg); fails++; } } while (0)

int main(void) {
    /* tring_addr: zones + bounds */
    TringAddr a = tring_encode(3, 5, 0);
    TringAddr r = tring_encode(3, 5, 2);
    printf("tring live addr=%u zone=%u pid=%u | residual addr=%u zone=%u\n",
           a.addr, a.zone, a.pattern_id, r.addr, r.zone);
    CHECK(a.addr < TRING_LIVE_N, "live zone bound");
    CHECK(r.addr >= TRING_LIVE_N && r.addr < TRING_TOTAL, "residual zone routed +3456");
    uint32_t rt = tring_roundtrip_verify();
    printf("tring_roundtrip_verify=%u\n", rt);

    /* temporal ring: 720 walk, head=position=time */
    static TRingCtx ring;
    tring_init(&ring);
    CHECK(ring.head == 0, "head starts 0");
    uint32_t enc1 = GEO_WALK[1], enc5 = GEO_WALK[5];
    CHECK(tring_is_valid_next(&ring, enc1) == 1, "enc1 is valid next");
    CHECK(tring_verify_next(&ring, enc1) == 1 && ring.head == 1, "verify_next snaps head to 1");
    CHECK(tring_is_valid_next(&ring, enc5) == 0, "enc5 disorder detected (not next)");
    int gap = tring_snap(&ring, enc5);
    printf("snap to pos5: gap=%d missing=%u head=%u\n", gap, ring.missing, ring.head);
    CHECK(gap == 4 && ring.head == 5 && ring.missing == 4, "snap over gap counted");
    uint16_t fg = tring_first_gap(&ring);
    printf("first_gap=%u (expect 6)\n", fg);
    CHECK(fg == 6, "first gap after snapped head");
    tring_assign(&ring, 6, 777u);
    CHECK(ring.slots[6].present == 1 && ring.slots[6].chunk_id == 777u, "assign chunk");
    CHECK(tring_tick(&ring) == 6, "tick advances by one");

    /* chiral pair: deterministic partner position, stays in ring */
    uint16_t pp = tring_pair_pos(enc1);
    printf("pair_pos(enc1)=%u\n", pp);
    CHECK(pp < TEMPORAL_WALK_LEN, "pair pos in ring");

    printf(fails ? "FAILURES=%d\n" : "ALL PASS\n", fails);
    return fails != 0;
}
