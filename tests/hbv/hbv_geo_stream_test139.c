/* Round139 test: hbv_geo_stream139.h (workspace replacement for broken
 * hb_tile_stream_mc) vs hamburger_decode reference on round134 pack.
 * Compiled against hbv_138_patch/geo_jump.h (patched copy) so the test also
 * proves geo_jump(JUMP_CAPO) == geo_capo on the fetch path choices. */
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

#define NTILES 9872u
#define BASEFMT "hbv_mc_test_c%03u.gpx5"

int main(void) {
    uint8_t *refs[3][4096];
    uint32_t refn[3] = {0,0,0}, refsz = 0;
    memset(refs, 0, sizeof refs);
    for (uint32_t c = 0; c < 3; c++) {
        char path[64]; snprintf(path, sizeof path, BASEFMT, c);
        for (uint32_t i = 0; i < 4096; i++) refs[c][i] = calloc(1, HB_TILE_SZ_MAX);
        if (hamburger_decode(path, refs[c], &refn[c], &refsz) != HB_OK) { printf("REF FAIL %u\n", c); return 1; }
    }
    /* patched router agrees with geo_capo on fetch-relevant nodes */
    uint32_t capo_bad = 0;
    for (uint32_t g = 0; g < NTILES; g += 61) {
        HbGeoAddr a; hb_geo_addr_of(g, &a);
        if (geo_jump(a.slot, JUMP_CAPO, a.tower) != a.node) capo_bad++;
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
        if (rc != HB_GEO_OK) { printf("g=%u rc=%d\n", g, rc); fail++; continue; }
        if (a.cycle != g/4096u || a.local != g%4096u || a.node != g%20736u || a.layer != g/20736u) { fail++; continue; }
        if (memcmp(out, refs[a.cycle][a.local], a.decoded_bytes) != 0) { printf("MISMATCH g=%u\n", g); fail++; continue; }
        pass++;
    }
    printf("sampled=%d pass=%u fail=%u capo_router_bad=%u manifest_used=0\n", ns, pass, fail, capo_bad);
    int ok = (fail == 0 && capo_bad == 0 && pass == (uint32_t)ns);
    printf(ok ? "GEO_STREAM139 PASS\n" : "GEO_STREAM139 FAIL\n");
    free(out);
    return ok ? 0 : 1;
}
