/* stack144_mural143_capo_check.c - round143 C-side check of the mural stamps.
 * Uses the real sid/geo_jump.h (not a Python restatement): for every tile g of
 * the 784x1092 wall (28x39 tiles), the seed a decoder reads back from the
 * 4 colour cells is slot = g % 144 (stack144 2 bits/digit, MSB first).
 * Check 1: geo_capo(slot, tower) == g, tower = (g % 20736) / 144.
 * Check 2: geo_jump(slot, JUMP_CAPO, tower) == g (the patched router case).
 * Every 144-tile layer wraps exactly 7 times (1092 = 7*144 + 84).
 */
#define GEO_JUMP_INLINE
#include <stdio.h>
#include <stdint.h>
#include "geo_jump.h"

#define WALL_TILES 1092u
int main(void) {
    uint32_t bad_capo = 0, bad_router = 0, wraps = 0, rem = WALL_TILES % GEO_TOWER;
    for (uint32_t g = 0; g < WALL_TILES; g++) {
        uint32_t seed = g % GEO_TOWER;
        uint32_t slot = (seed >> 6) * 64u + ((seed >> 4) & 3u) * 16u + ((seed >> 2) & 3u) * 4u + (seed & 3u);
        uint32_t node = g % GEO_FULL;
        uint32_t tower = node / GEO_TOWER;
        if (geo_capo(slot, tower) != node) bad_capo++;
        if (geo_jump(slot, JUMP_CAPO, tower) != node) bad_router++;
        if (g && seed == 0) wraps++;
    }
    printf("wall_tiles=%u geo_tower=%u geo_full=%u wall_wraps=%u rem=%u bad_capo=%u bad_router=%u\n",
           WALL_TILES, GEO_TOWER, GEO_FULL, wraps, rem, bad_capo, bad_router);
    printf("%s\n", (bad_capo == 0 && bad_router == 0) ? "MURAL143_CAPO PASS" : "MURAL143_CAPO FAIL");
    return (bad_capo || bad_router) ? 1 : 0;
}
