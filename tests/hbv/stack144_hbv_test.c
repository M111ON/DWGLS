/* stack144 real-use test: HBV geo_fetch path (round139 layer) with the
 * 144-cell slot routed through the stack144 encoding (seed=slot, 4 stacked
 * base-4 digits packed into 1 byte = 8 bits).
 * Path under test: g -> hb_geo_addr_of -> slot in [0,144)
 *   -> stack_encode(slot) -> 1 packed byte -> stack_decode -> slot'
 *   -> geo_capo(slot', tower) must rebuild node exactly
 *   -> hb_geo_fetch_tile(g) bytes must match hamburger_decode reference.
 * Checks: (1) encode/decode + CAPO rebuild on ALL 9872 tiles,
 *         (2) byte-identical fetch on the round139 sample set (176).
 */
#define GEO_JUMP_INLINE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "geo_jump.h"
#include "gpx5_container.h"
#include "fibo_shell_walk.h"
#include "hamburger_classify.h"
#include "hamburger_pipe.h"
#include "hamburger_encode.h"
#include "hbv_geo_stream139.h"

/* --- stack144: seed=n, 4 stacked base-4 digits, packed 2 bits each --- */
static inline uint8_t stack_encode(uint32_t n) { /* n in [0,144) */
    return (uint8_t)(((n / 64u) % 4u) << 6 | ((n / 16u) % 4u) << 4 |
                     ((n / 4u) % 4u) << 2 | (n % 4u));
}
static inline uint32_t stack_decode(uint8_t b) {
    return (uint32_t)(b >> 6) * 64u + (uint32_t)((b >> 4) & 3u) * 16u +
           (uint32_t)((b >> 2) & 3u) * 4u + (uint32_t)(b & 3u);
}

#define NTILES 9872u
#define BASEFMT "hbv_mc_test_c%03u.gpx5"

int main(void) {
    /* (1) full-range address path: every tile, no sampling */
    uint32_t rt_bad = 0, capo_bad = 0;
    for (uint32_t g = 0; g < NTILES; g++) {
        HbGeoAddr a;
        if (hb_geo_addr_of(g, &a) != HB_GEO_OK) { rt_bad++; continue; }
        uint32_t slot2 = stack_decode(stack_encode(a.slot));
        if (slot2 != a.slot) rt_bad++;
        if (geo_capo(slot2, a.tower) != a.node) capo_bad++;
    }
    printf("full-range: n=%u stack_roundtrip_bad=%u capo_rebuild_bad=%u\n",
           NTILES, rt_bad, capo_bad);

    /* (2) sampled fetch through the stack-routed slot, byte-identical */
    uint8_t *refs[3][4096];
    uint32_t refn[3] = {0,0,0}, refsz = 0;
    memset(refs, 0, sizeof refs);
    for (uint32_t c = 0; c < 3; c++) {
        char path[64]; snprintf(path, sizeof path, BASEFMT, c);
        for (uint32_t i = 0; i < 4096; i++) refs[c][i] = calloc(1, HB_TILE_SZ_MAX);
        if (hamburger_decode(path, refs[c], &refn[c], &refsz) != HB_OK) { printf("REF FAIL %u\n", c); return 1; }
    }
    uint32_t samples[512]; int ns = 0;
    uint32_t fixed[] = {0,1,2,143,144,145,4095,4096,4097,8191,8192,8193,9871,9870};
    for (unsigned i = 0; i < sizeof(fixed)/sizeof(fixed[0]); i++) samples[ns++] = fixed[i];
    for (uint32_t g = 0; g < NTILES && ns < 512; g += 61) samples[ns++] = g;
    uint8_t *out = calloc(1, HB_TILE_SZ_MAX);
    uint32_t pass = 0, fail = 0;
    for (int i = 0; i < ns; i++) {
        uint32_t g = samples[i];
        HbGeoAddr a;
        int rc = hb_geo_fetch_tile(BASEFMT, g, out, &a);
        if (rc != HB_GEO_OK) { fail++; continue; }
        uint32_t slot2 = stack_decode(stack_encode(a.slot)); /* real path: slot via stack byte */
        if (geo_capo(slot2, a.tower) != a.node) { fail++; continue; }
        if (memcmp(out, refs[a.cycle][a.local], a.decoded_bytes) != 0) { fail++; continue; }
        pass++;
    }
    printf("sampled=%d pass=%u fail=%u slot_record=1byte(packed) vs 4byte_int manifest_used=0\n",
           ns, pass, fail);
    int ok = (rt_bad == 0 && capo_bad == 0 && fail == 0 && pass == (uint32_t)ns);
    printf(ok ? "STACK144_HBV PASS\n" : "STACK144_HBV FAIL\n");
    free(out);
    return ok ? 0 : 1;
}
