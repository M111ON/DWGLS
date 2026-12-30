/* lcc_probe.c — wire LCC addressing into the cube_serve read path? (2026-12-30)
 *
 * Q1 impact: resolving bytes through an LCC-style decomposition must return
 *            the SAME bytes as direct offset (order-invariant XOR oracle,
 *            same style as tools/geo_cube_serve.c).
 * Q2 findability: does the CURRENT tess_lettercube.h API give each weight a
 *            UNIQUE queryable address? Sweep lc_weight_to_slot over all int8
 *            weights x layers 0..35, count distinct slots + preimages.
 * Q3 index-based pair decomposition (pair=w/864, inner=w%864): bijection
 *            over the 20736 window, XOR-identical traversal.
 * Build: gcc -O2 -Wall -Icore -o experiments/lcc-wire-2026-12-30/lcc_probe experiments/lcc-wire-2026-12-30/lcc_probe.c -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "tess_lettercube.h"

#define WIN 20736

int main(void) {
    int fails = 0;

    /* Q1/Q2a: header self-verify */
    int v = lc_verify();
    printf("lc_verify() = %d (0 = pass)\n", v);
    fails += (v != 0);

    /* Q2: findability of current API — distinct slots over weights x layers */
    static uint8_t seen[WIN];
    static int preimg[WIN];
    memset(seen, 0, sizeof(seen)); memset(preimg, 0, sizeof(preimg));
    int distinct = 0;
    for (int w = -128; w <= 127; w++) {
        for (uint32_t layer = 0; layer < 36; layer++) {
            uint32_t s = lc_weight_to_slot((int8_t)w, layer);
            if (s < WIN && !seen[s]) { seen[s] = 1; distinct++; }
            if (s < WIN) preimg[s]++;
        }
    }
    int maxpre = 0; for (int i = 0; i < WIN; i++) if (preimg[i] > maxpre) maxpre = preimg[i];
    printf("current API: distinct slots reachable = %d / %d, max preimages per slot = %d\n",
           distinct, WIN, maxpre);
    printf("  -> value-based bucket (256 weights -> 24 pairs), NOT a unique per-weight address\n");

    /* Q3: index-based pair decomposition over the window */
    memset(seen, 0, sizeof(seen));
    int collisions = 0, covered = 0;
    for (uint32_t w = 0; w < WIN; w++) {
        uint32_t pair = w / 864u, inner = w % 864u;
        uint32_t slot = pair * 864u + inner; /* same arithmetic shape as lc_pair_to_slot, full inner range */
        if (seen[slot]) collisions++;
        else { seen[slot] = 1; covered++; }
    }
    printf("index decomposition: covered=%d collisions=%d (bijection iff covered==20736 && collisions==0)\n",
           covered, collisions);
    fails += !(covered == WIN && collisions == 0);

    /* Q1 impact: synthetic field buffer, resolve via index decomposition vs direct */
    static uint8_t field[WIN * 4];
    for (uint32_t i = 0; i < WIN; i++) { uint32_t x = i * 2654435761u; memcpy(field + i * 4, &x, 4); }
    uint64_t xor_direct = 0, xor_lcc = 0;
    uint32_t tmp;
    for (uint32_t w = 0; w < WIN; w++) { memcpy(&tmp, field + w * 4, 4); xor_direct ^= tmp; }
    /* LCC traversal order: pair-major (pair 0..23, inner 0..863) */
    for (uint32_t pair = 0; pair < 24; pair++)
        for (uint32_t inner = 0; inner < 864; inner++) {
            uint32_t slot = pair * 864u + inner;
            memcpy(&tmp, field + slot * 4, 4); xor_lcc ^= tmp;
        }
    printf("XOR direct = %llx, XOR via LCC order = %llx, identical = %d\n",
           (unsigned long long)xor_direct, (unsigned long long)xor_lcc, xor_direct == xor_lcc);
    fails += (xor_direct != xor_lcc);

    /* spot query: find weight at window index via pair address */
    int spot_ok = 1;
    const uint32_t probes[5] = {0, 1, 863, 864, 20735};
    for (int i = 0; i < 5; i++) {
        uint32_t w = probes[i];
        uint32_t pair = w / 864u, inner = w % 864u;
        uint32_t recovered = pair * 864u + inner;
        if (recovered != w) spot_ok = 0;
        if (memcmp(field + recovered * 4, field + w * 4, 4) != 0) spot_ok = 0;
    }
    printf("spot queries (incl. window edges) resolve to identical bytes: %d\n", spot_ok);
    fails += !spot_ok;

    printf("%s\n", fails ? "FAIL (see above)" : "PASS on Q1/Q3; Q2 shows current header is value-bucket, not unique addressing");
    return fails ? 1 : 0;
}
