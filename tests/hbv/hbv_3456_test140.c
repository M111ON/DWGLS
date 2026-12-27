/* Round140: 3456-block cycle cap test (tower-aligned: 3456%144==0, vs 4096 drift64).
 * Encodes 2 synthetic cycles of 3456 tiles each (W=256px=16 tiles_x, H=3456px=216 tile rows)
 * with hamburger_encode_image, then fetches global tiles via hbv_geo_stream139.h
 * compiled with HB_GEO_CYCLE_CAP=3456 (guard added round140) and byte-compares
 * against hamburger_decode references. Also verifies cycle 1 starts at tower 24 slot 0
 * (pure geo_capo jump from cycle-0 same-slot: +3456 = 24 towers). */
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
#define HB_GEO_CYCLE_CAP 3456u
#include "hbv_geo_stream139.h"

#define IMG_W 256
#define IMG_H 3456
#define TILE 16
#define CYC_TILES 3456u
#define BASEFMT "hbv_3456_test_c%03u.gpx5"

static void make_pixels(int *Y, int *Cg, int *Co, uint32_t seed) {
    for (int i = 0; i < IMG_W * IMG_H; i++) {
        Y[i]  = (i * 3 + (int)seed) & 0xFF;
        Cg[i] = (i * 7 + (int)seed * 3) & 0x7F;
        Co[i] = (i * 5 + (int)seed * 7) & 0x7F;
    }
}

int main(void) {
    /* alignment arithmetic first */
    printf("3456%%144=%u towers_per_cycle=%u cycle1_start_tower=%u slot=%u\n",
           3456u % 144u, 3456u / 144u, 3456u / 144u, 0u);
    /* encode both cycles */
    int *Y = malloc(sizeof(int) * IMG_W * IMG_H);
    int *Cg = malloc(sizeof(int) * IMG_W * IMG_H);
    int *Co = malloc(sizeof(int) * IMG_W * IMG_H);
    if (!Y || !Cg || !Co) { printf("ALLOC FAIL\n"); return 1; }
    for (uint32_t c = 0; c < 2; c++) {
        make_pixels(Y, Cg, Co, 0x1000u + c * 0x42u);
        HbImageIn img = { Y, Cg, Co, IMG_W, IMG_H, TILE, TILE };
        char path[64]; snprintf(path, sizeof path, BASEFMT, c);
        if (hamburger_encode_image(path, &img, 0xABCD1234u + c, 0) != HB_OK) {
            printf("ENCODE FAIL cycle %u\n", c); return 1;
        }
        printf("encoded cycle %u (%u tiles)\n", c, CYC_TILES);
    }
    free(Y); free(Cg); free(Co);
    /* references */
    uint8_t *refs[2][3456];
    memset(refs, 0, sizeof refs);
    uint32_t refn[2] = {0,0}, refsz = 0;
    for (uint32_t c = 0; c < 2; c++) {
        char path[64]; snprintf(path, sizeof path, BASEFMT, c);
        for (uint32_t i = 0; i < CYC_TILES; i++) refs[c][i] = calloc(1, HB_TILE_SZ_MAX);
        if (hamburger_decode(path, refs[c], &refn[c], &refsz) != HB_OK) { printf("REF FAIL %u\n", c); return 1; }
        printf("ref cycle %u: %u tiles\n", c, refn[c]);
    }
    if (refn[0] != CYC_TILES || refn[1] != CYC_TILES) { printf("REF COUNT MISMATCH\n"); return 1; }
    /* samples incl. cycle boundary */
    uint32_t samples[256]; int ns = 0;
    uint32_t fixed[] = {0,1,143,144,3455,3456,3457,3599,3600,6911,6910, 1728, 5184};
    for (unsigned i = 0; i < sizeof(fixed)/sizeof(fixed[0]); i++) samples[ns++] = fixed[i];
    for (uint32_t g = 0; g < 2*CYC_TILES && ns < 256; g += 137) samples[ns++] = g;
    uint8_t *out = calloc(1, HB_TILE_SZ_MAX);
    uint32_t pass = 0, fail = 0, align_bad = 0;
    for (int i = 0; i < ns; i++) {
        uint32_t g = samples[i];
        HbGeoAddr a;
        int rc = hb_geo_fetch_tile(BASEFMT, g, out, &a);
        if (rc != HB_GEO_OK) { printf("g=%u rc=%d\n", g, rc); fail++; continue; }
        if (a.cycle != g / CYC_TILES || a.local != g % CYC_TILES) { fail++; continue; }
        /* tower alignment: local%144==0 iff tower%24==0 at cycle starts */
        if (a.local == 0 && (a.tower % 24u != 0 || a.slot != 0)) align_bad++;
        if (g < CYC_TILES && geo_capo(a.slot, a.tower + 24u) != a.node + 3456u) align_bad++;
        if (memcmp(out, refs[a.cycle][a.local], a.decoded_bytes) != 0) { printf("MISMATCH g=%u\n", g); fail++; continue; }
        pass++;
    }
    printf("cap3456 sampled=%d pass=%u fail=%u align_bad=%u\n", ns, pass, fail, align_bad);
    int ok = (fail == 0 && align_bad == 0 && pass == (uint32_t)ns);
    printf(ok ? "TEST3456 PASS\n" : "TEST3456 FAIL\n");
    free(out);
    return ok ? 0 : 1;
}
