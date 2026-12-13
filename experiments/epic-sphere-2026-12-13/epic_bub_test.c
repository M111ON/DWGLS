/* epic_bub_test.c - epic-sphere address <-> core/geo_bub.h presence tree
 *
 *  20736 = 81 * 256 = 3^4 * 4^4
 *    sector = 81 equal-area latitude bands   (the 3^4 half)
 *    path   = 256 azimuth cells = 4^4        (the 4^4 half = geo_bub depth 4)
 *
 *  Checks:
 *   T1 roundtrip of all 20736 (sector, path) cells
 *   T2 a leaf at depth 4 has every prefix present, and only the path is
 *      materialized: 5 non-zero nodes out of 341 reserved
 *   T3 the path digits recovered from the leaf index are the base-4 digits
 *   T4 two leaves in different quadrants cost more nodes (window, not whole row)
 *   T5 bub_valid_L accepts the single-leaf tree
 *
 * Build: gcc -O2 -std=gnu11 -I../../core -o epic_bub_test.exe epic_bub_test.c
 * Run:   ./epic_bub_test.exe
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>

#include "../../core/geo_bub.h"

#define NLAT 81u
#define NLON 256u
#define DEPTH 4u                     /* 4^4 = 256 */
#define NCELL (NLAT * NLON)          /* 20736 */
#define PI 3.14159265358979323846

static int fails = 0;

static void check(int ok, const char *what) {
    if (!ok) {
        fails++;
        printf("  FAIL %s\n", what);
    }
}

static uint32_t sector_of(double z) {
    int s = (int)floor((1.0 - z) * 0.5 * (double)NLAT);
    if (s < 0) s = 0;
    if (s > (int)NLAT - 1) s = (int)NLAT - 1;
    return (uint32_t)s;
}

static uint32_t path_of(double az) {
    int p = (int)floor(az / (2.0 * PI) * (double)NLON);
    return (uint32_t)(p & (int)(NLON - 1u));
}

static void decode(uint32_t s, uint32_t p, double *z, double *az) {
    *z = 1.0 - 2.0 * ((double)s + 0.5) / (double)NLAT;
    *az = ((double)p + 0.5) / (double)NLON * 2.0 * PI;
}

int main(void) {
    printf("address %u cells = %u sectors x 4^%u\n", NCELL, NLAT, DEPTH);

    /* T1 roundtrip */
    uint32_t bad = 0;
    for (uint32_t s = 0; s < NLAT; s++)
        for (uint32_t p = 0; p < NLON; p++) {
            double z, az;
            decode(s, p, &z, &az);
            if (az >= 2.0 * PI) az -= 2.0 * PI;
            if (sector_of(z) != s || path_of(az) != p) bad++;
        }
    check(bad == 0, "T1 roundtrip");
    printf("  T1 roundtrip %u/%u bad\n", bad, NCELL);

    /* T2/T3/T5 one leaf per path */
    uint32_t wrong_prefix = 0, wrong_nz = 0, wrong_digits = 0, bad_valid = 0;
    uint32_t reserve = bub_total(DEPTH);          /* 341 */
    uint32_t max_nz = 0;
    for (uint32_t p = 0; p < NLON; p++) {
        uint8_t L[BUB_TOTAL_MAX], M[BUB_TOTAL_MAX], dig[BUB_MAXD + 1];
        for (uint32_t i = 0; i < BUB_TOTAL_MAX; i++) L[i] = 0;
        uint8_t path[DEPTH + 1];
        for (uint32_t j = 0; j < DEPTH; j++) path[j] = (uint8_t)((p >> (2u * (DEPTH - 1u - j))) & 3u);
        path[DEPTH] = 0u;
        bub_from_path(path, DEPTH + 1u, L);
        bub_derive(L, DEPTH, M);
        /* every prefix present */
        for (uint32_t k = 0; k <= DEPTH; k++) {
            uint32_t ik = (k == 0) ? 0u : (p >> (2u * (DEPTH - k)));
            if (M[bub_off(k) + ik] == 0u) wrong_prefix++;
        }
        /* only the path is materialized */
        uint32_t nz = bub_nz(M, DEPTH);
        if (nz != DEPTH + 1u) wrong_nz++;
        if (nz > max_nz) max_nz = nz;
        /* digits recovered from the leaf index */
        uint32_t nd = bub_path_digits(DEPTH, p, 1u, dig);
        if (nd != DEPTH + 1u) wrong_digits++;
        for (uint32_t j = 0; j < DEPTH; j++)
            if (dig[j] != path[j]) wrong_digits++;
        if (!bub_valid_L(L, DEPTH)) bad_valid++;
    }
    check(wrong_prefix == 0, "T2 prefix present");
    check(wrong_nz == 0, "T2 only the path materialized");
    check(wrong_digits == 0, "T3 path digits");
    check(bad_valid == 0, "T5 valid_L");
    printf("  T2 prefixes missing %u · nz != %u: %u (max nz %u of %u reserved)\n",
           wrong_prefix, DEPTH + 1u, wrong_nz, max_nz, reserve);
    printf("  T3 digit mismatches %u · T5 invalid %u\n", wrong_digits, bad_valid);

    /* T4 two leaves in different quadrants */
    {
        uint8_t L[BUB_TOTAL_MAX], M[BUB_TOTAL_MAX];
        for (uint32_t i = 0; i < BUB_TOTAL_MAX; i++) L[i] = 0;
        uint8_t a[DEPTH + 1] = {0, 0, 0, 0, 0};
        uint8_t b[DEPTH + 1] = {3, 3, 3, 3, 0};   /* path 0 vs path 255 */
        bub_from_path(a, DEPTH + 1u, L);
        bub_from_path(b, DEPTH + 1u, L);
        bub_derive(L, DEPTH, M);
        uint32_t nz = bub_nz(M, DEPTH);
        check(nz == 9u, "T4 two paths share only the root");
        printf("  T4 two distant leaves: nz %u (5 + 5 - shared root 1 = 9)\n", nz);
    }

    /* T6 the whole 81 x 341 field: reserved vs a seeker window */
    printf("  T6 field reserved %u cells (81 sectors x %u) · one seeker commits %u\n",
           NLAT * reserve, reserve, DEPTH + 1u);

    printf("%s\n", fails ? "FAIL" : "PASS");
    return fails ? 1 : 0;
}
