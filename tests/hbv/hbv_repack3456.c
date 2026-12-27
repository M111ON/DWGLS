/* Round141: REAL repack of round134 pack (9872 tiles, cycles 4096/4096/1680)
 * into 3456-tile cycles (3456/3456/2960) without touching the codec:
 * decode every tile from the old pack (global order), rebuild Y/Cg/Co planes
 * per new cycle (tile data = interleaved i16le Y,Cg,Co per encode_image),
 * hamburger_encode_image per cycle, then verify:
 *  (1) hamburger_decode of new cycles == old refs (1536B/tile payload)
 *  (2) geo_fetch with HB_GEO_CYCLE_CAP=3456 sampled byte-identical vs old refs
 * Old pack files are read-only inputs; outputs: hbv_mc3456_c%03u.gpx5 */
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

#define NTILES 9872u
#define TILE_PAYLOAD 1536u   /* 16x16 px x 3 planes x i16le */
#define OLDFMT "hbv_mc_test_c%03u.gpx5"
#define NEWFMT "hbv_mc3456_c%03u.gpx5"

static int16_t rd16(const uint8_t *p) { return (int16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8)); }

int main(void) {
    /* load global refs from old pack */
    uint8_t **refs = calloc(NTILES, sizeof(uint8_t *));
    for (uint32_t i = 0; i < NTILES; i++) refs[i] = calloc(1, HB_TILE_SZ_MAX);
    uint32_t off = 0;
    for (uint32_t c = 0; c < 3; c++) {
        char path[64]; snprintf(path, sizeof path, OLDFMT, c);
        uint32_t n = 0, tsz = 0;
        if (hamburger_decode(path, refs + off, &n, &tsz) != HB_OK) { printf("REF FAIL cycle %u\n", c); return 1; }
        printf("old cycle %u: %u tiles\n", c, n);
        off += n;
    }
    if (off != NTILES) { printf("TOTAL MISMATCH %u\n", off); return 1; }

    /* cycle shapes (tiles_x x tiles_y): 3456=64x54, 3456=64x54, 2960=74x40 */
    static const uint32_t cyc_tiles[3] = {3456u, 3456u, 2960u};
    static const int cyc_tx[3] = {64, 64, 74};
    static const int cyc_ty[3] = {54, 54, 40};
    uint32_t g0 = 0;
    for (uint32_t c = 0; c < 3; c++) {
        int W = cyc_tx[c] * 16, H = cyc_ty[c] * 16;
        int *Y = malloc(sizeof(int) * W * H), *Cg = malloc(sizeof(int) * W * H), *Co = malloc(sizeof(int) * W * H);
        if (!Y || !Cg || !Co) { printf("ALLOC FAIL\n"); return 1; }
        for (uint32_t ti = 0; ti < cyc_tiles[c]; ti++) {
            const uint8_t *t = refs[g0 + ti];
            int tx = (int)(ti % (uint32_t)cyc_tx[c]), ty = (int)(ti / (uint32_t)cyc_tx[c]);
            for (int y = 0; y < 16; y++) for (int x = 0; x < 16; x++) {
                uint32_t o = ((uint32_t)y * 16u + (uint32_t)x) * 6u;
                int idx = (ty * 16 + y) * W + (tx * 16 + x);
                Y[idx] = rd16(t + o); Cg[idx] = rd16(t + o + 2); Co[idx] = rd16(t + o + 4);
            }
        }
        HbImageIn img = { Y, Cg, Co, W, H, 16, 16 };
        char path[64]; snprintf(path, sizeof path, NEWFMT, c);
        int r = hamburger_encode_image(path, &img, 0x34560000u + c, 0);
        printf("new cycle %u (%u tiles, %dx%d): encode=%d -> %s\n", c, cyc_tiles[c], W, H, r, path);
        free(Y); free(Cg); free(Co);
        if (r != HB_OK) return 1;
        g0 += cyc_tiles[c];
    }

    /* (1) decode new cycles back, compare payload vs old refs */
    uint32_t dec_bad = 0;
    g0 = 0;
    for (uint32_t c = 0; c < 3; c++) {
        uint8_t **got = calloc(cyc_tiles[c], sizeof(uint8_t *));
        for (uint32_t i = 0; i < cyc_tiles[c]; i++) got[i] = calloc(1, HB_TILE_SZ_MAX);
        char path[64]; snprintf(path, sizeof path, NEWFMT, c);
        uint32_t n = 0, tsz = 0;
        if (hamburger_decode(path, got, &n, &tsz) != HB_OK || n != cyc_tiles[c]) { printf("DEC FAIL cycle %u n=%u\n", c, n); return 1; }
        for (uint32_t i = 0; i < n; i++)
            if (memcmp(got[i], refs[g0 + i], TILE_PAYLOAD) != 0) dec_bad++;
        for (uint32_t i = 0; i < cyc_tiles[c]; i++) free(got[i]);
        free(got);
        g0 += cyc_tiles[c];
    }
    printf("decode-compare bad=%u/%u\n", dec_bad, NTILES);

    /* (2) geo_fetch cap3456 sampled (incl. cycle boundaries) vs old refs */
    uint32_t samples[256]; int ns = 0;
    uint32_t fixed[] = {0,1,143,144,3455,3456,3457,3600,6911,6912,6913,9871,9870,2960,5920};
    for (unsigned i = 0; i < sizeof(fixed)/sizeof(fixed[0]); i++) samples[ns++] = fixed[i];
    for (uint32_t g = 0; g < NTILES && ns < 256; g += 41) samples[ns++] = g;
    uint8_t *out = calloc(1, HB_TILE_SZ_MAX);
    uint32_t pass = 0, fail = 0, align_bad = 0;
    for (int i = 0; i < ns; i++) {
        uint32_t g = samples[i];
        HbGeoAddr a;
        if (hb_geo_fetch_tile(NEWFMT, g, out, &a) != HB_GEO_OK) { fail++; continue; }
        if (a.cycle != g / 3456u || a.local != g % 3456u) { fail++; continue; }
        if (a.local == 0 && (a.tower % 24u != 0 || a.slot != 0)) align_bad++;
        if (memcmp(out, refs[g], TILE_PAYLOAD) != 0) { fail++; continue; }
        pass++;
    }
    printf("geo3456 sampled=%d pass=%u fail=%u align_bad=%u\n", ns, pass, fail, align_bad);
    int ok = (dec_bad == 0 && fail == 0 && align_bad == 0 && pass == (uint32_t)ns);
    printf(ok ? "REPACK3456 PASS\n" : "REPACK3456 FAIL\n");
    free(out);
    return ok ? 0 : 1;
}
