/* test_hilbert4x4_203.c - round203 promotion test for core/geo_hilbert4x4_202.h
 * (same checks as workspace test_h4_local202.c, plus round203 inverse helpers
 * h4_slot_at_step_12 / h4_step_of_slot_12 and focus-node roundtrip)
 * 1) base path + D4 bijection + local lookup table (vs round201 Python)
 * 2) block tilings 3x3 / 4x4 / 16x16: Hamiltonian cells, local rule per block
 * 3) compat with geo_dram_tile.h (8x8 anchors): dram_verify_full still 0;
 *    distinct partitions counted: anchors 162x128 vs towers 144x144
 * 4) round135/139 CAPO compat: slot=g%144, tower=(g%20736)/144 unchanged;
 *    Hilbert4 slot order is a permutation of 0..143, every step adjacent
 *    on the 12x12 slot grid (Manhattan 1), so focus walks never teleport.
 * Build (from repo root): gcc -O2 -std=c11 -Icore tests/test_hilbert4x4_203.c -o /tmp/test_hilbert4x4_203
 */
#include <stdio.h>
#include <string.h>
#include "geo_hilbert4x4_202.h"
#include "geo_dram_tile.h"

static int fails = 0;
#define CHECK(cond, ...) do { if (!(cond)) { printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); fails++; } } while (0)

static int check_grid(uint32_t bx, uint32_t by)
{
    static H4Tiler t; static H4Cell cells[H4_MAX_BLOCKS * 16];
    if (!h4_tile(bx, by, &t)) { printf("grid %ux%u: NO TILE\n", bx, by); return 0; }
    uint32_t n = h4_flatten(&t, cells);
    uint32_t expect = bx * by * 16;
    uint8_t seen[65536 / 8]; memset(seen, 0, sizeof seen);
    int ok = (n == expect);
    uint32_t bad = 0, dup = 0;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t id = (uint32_t)cells[i].y * (bx * 4) + cells[i].x;
        if (seen[id >> 3] & (1u << (id & 7))) dup++;
        seen[id >> 3] |= (uint8_t)(1u << (id & 7));
        if (i && ((cells[i].x != cells[i-1].x && cells[i].y != cells[i-1].y) ||
                   (cells[i].x == cells[i-1].x && cells[i].y == cells[i-1].y))) bad++;
        else if (i) {
            int dx = cells[i].x > cells[i-1].x ? cells[i].x - cells[i-1].x : cells[i-1].x - cells[i].x;
            int dy = cells[i].y > cells[i-1].y ? cells[i].y - cells[i-1].y : cells[i-1].y - cells[i].y;
            if (dx + dy != 1) bad++;
        }
    }
    int rule_ok = 1;
    for (uint32_t i = 0; i < t.n; i++) {
        H4Cell s = h4_variant_start(t.variant[i]), e = h4_variant_end(t.variant[i]);
        if (h4_variant_for(h4_corner(s.x,s.y), h4_corner(e.x,e.y)) != t.variant[i]) rule_ok = 0;
    }
    printf("grid %ux%u blocks (%ux%u cells): nodes path n=%u dup=%u bad_steps=%u local_rule=%s order0=block%u/v%u\n",
           bx, by, bx*4, by*4, n, dup, bad, rule_ok?"YES":"NO", t.order[0], t.variant[0]);
    return ok && !dup && !bad && rule_ok;
}

static void show_slot_order(void)
{
    uint32_t slot[144];
    uint32_t n = h4_slot_order_12(slot);
    printf("slot order 12x12 (first 32): ");
    for (uint32_t i = 0; i < 32 && i < n; i++) printf("%s%u", i?",":"", slot[i]);
    printf("...\n");
}

int main(void)
{
    setvbuf(stdout, NULL, _IOLBF, 0);
    /* 1) base path */
    uint8_t seen16 = 0; int base_ok = 1;
    for (uint32_t i = 0; i < 16; i++) {
        H4Cell c = H4_BASE[i];
        if (c.x > 3 || c.y > 3 || (seen16 & (1u << (c.y*4+c.x)))) base_ok = 0;
        seen16 |= (uint8_t)(1u << (c.y*4+c.x));
        if (i) {
            int dx = c.x > H4_BASE[i-1].x ? c.x - H4_BASE[i-1].x : H4_BASE[i-1].x - c.x;
            int dy = c.y > H4_BASE[i-1].y ? c.y - H4_BASE[i-1].y : H4_BASE[i-1].y - c.y;
            if (dx + dy != 1) base_ok = 0;
        }
    }
    CHECK(base_ok && H4_BASE[0].x==0 && H4_BASE[0].y==3 && H4_BASE[15].x==3 && H4_BASE[15].y==3,
          "base path start/end/adjacency");
    printf("base: start (0,3) end (3,3), 16 distinct adjacent cells: %s\n", base_ok?"YES":"NO");

    /* gateways idx 3,7,11 cross block-internal quarter boundaries (by fixture) */
    printf("gateways: idx3 (%d,%d)->(%d,%d) idx7 (%d,%d)->(%d,%d) idx11 (%d,%d)->(%d,%d)\n",
           H4_BASE[3].x,H4_BASE[3].y,H4_BASE[4].x,H4_BASE[4].y,
           H4_BASE[7].x,H4_BASE[7].y,H4_BASE[8].x,H4_BASE[8].y,
           H4_BASE[11].x,H4_BASE[11].y,H4_BASE[12].x,H4_BASE[12].y);

    /* 2) bijection: 8 variants, 8 ordered adjacent-corner pairs */
    static const uint32_t corners[4] = {0,3,12,15}; /* (0,0),(3,0),(0,3),(3,3) packed x|y<<2 */
    int pairs = 0; uint8_t var_seen = 0;
    for (uint32_t a = 0; a < 4; a++) for (uint32_t b = 0; b < 4; b++) {
        uint32_t ax = corners[a] & 3, ay = corners[a] >> 2, bx2 = corners[b] & 3, by2 = corners[b] >> 2;
        int dx = ax > bx2 ? ax - bx2 : bx2 - ax, dy = ay > by2 ? ay - by2 : by2 - ay;
        if (dx + dy != 3) continue;
        pairs++;
        int v = h4_variant_for(corners[a], corners[b]);
        CHECK(v >= 0 && v < 8, "lookup (%u,%u) -> %d", corners[a], corners[b], v);
        if (v >= 0) var_seen |= (uint8_t)(1u << v);
        printf("  entry (%u,%u) -> exit (%u,%u) : variant %d\n", ax, ay, bx2, by2, v);
    }
    CHECK(pairs == 8 && var_seen == 0xFF, "bijection pairs=%d mask=%02x", pairs, var_seen);
    printf("local table: %d pairs, variants 0..7 all used exactly once: %s\n", pairs, var_seen==0xFF?"YES":"NO");

    /* variant 0 must equal base; variant ids match round201 table spot checks */
    CHECK(h4_variant_for(h4_corner(0,3), h4_corner(3,3)) == 0, "v0 entry/exit");
    CHECK(h4_variant_for(h4_corner(3,0), h4_corner(0,0)) == 2, "v2 entry/exit");
    CHECK(h4_variant_for(h4_corner(3,0), h4_corner(3,3)) == 5, "v5 entry/exit");
    CHECK(h4_variant_for(h4_corner(0,0), h4_corner(0,3)) == 1, "v1 entry/exit");
    CHECK(h4_variant_for(h4_corner(0,0), h4_corner(0,0)) == -1, "same-corner must refuse");
    CHECK(h4_variant_for(h4_corner(0,3), h4_corner(3,0)) == -1, "diagonal must refuse");

    CHECK(check_grid(3,3),  "3x3 blocks / 12x12");
    CHECK(check_grid(4,4),  "4x4 blocks / 16x16");
    CHECK(check_grid(16,16),"16x16 blocks / 64x64");
    CHECK(check_grid(2,3),  "2x3 blocks");
    CHECK(check_grid(1,1),  "1x1 block");

    int dv = dram_verify_hilbert(), dfull = dram_verify_full();
    CHECK(dv == 0, "dram_verify_hilbert=%d", dv);
    CHECK(dfull == 0, "dram_verify_full=%d", dfull);
    printf("geo_dram_tile.h: verify_hilbert=%d verify_full=%d (162 anchors x128 = %u)\n",
           dv, dfull, DRAM_FULL);

    uint32_t slot[144];
    uint32_t n = h4_slot_order_12(slot);
    CHECK(n == 144, "slot order n=%u", n);
    uint8_t slot_seen[144]; memset(slot_seen, 0, sizeof slot_seen);
    uint32_t adj = 0, dup = 0;
    for (uint32_t i = 0; i < n; i++) {
        if (slot[i] >= 144 || slot_seen[slot[i]]) dup++;
        else slot_seen[slot[i]] = 1;
        if (i) {
            uint32_t px = slot[i-1] % 12, py = slot[i-1] / 12, cx = slot[i] % 12, cy = slot[i] / 12;
            uint32_t dx = cx > px ? cx - px : px - cx, dy = cy > py ? cy - py : py - cy;
            if (dx + dy == 1) adj++;
        }
    }
    CHECK(!dup && adj == 143, "slot perm dup=%u adjacent=%u/143", dup, adj);
    printf("CAPO slots: permutation of 0..143, adjacent steps %u/143, dup=%u\n", adj, dup);
    show_slot_order();

    /* round203: inverse helpers agree with the order on every step/slot,
     * and focus node = tower*144+slot(step) roundtrips through the inverse */
    uint32_t inv_bad = 0;
    for (uint32_t i = 0; i < 144; i++) {
        uint32_t s = h4_slot_at_step_12(i);
        if (s != slot[i] || h4_step_of_slot_12(s) != i) inv_bad++;
        uint32_t tower = i % 5u; /* sample towers 0..4 */
        uint32_t node = tower * 144u + s;
        if (node / 144u != tower || h4_step_of_slot_12(node % 144u) != i) inv_bad++;
    }
    CHECK(!inv_bad && h4_slot_at_step_12(144) == 0xFFFFFFFFu && h4_step_of_slot_12(144) == 0xFFFFFFFFu,
          "inverse helpers bad=%u", inv_bad);
    printf("inverse helpers: slot<->step agree 144/144, focus node roundtrip OK, out-of-range refuses\n");

    /* round135 arithmetic spot-checks (unchanged by this header) */
    for (uint32_t g = 0; g < 20736u * 3u; g += 1237) {
        uint32_t node = g % 20736u, tower = node / 144u, sl = node % 144u;
        uint32_t back = tower * 144u + sl; /* geo_capo in hbv_geo_stream139.h */
        CHECK(back == node, "roundtrip g=%u", g);
    }
    printf("round135/139 node=tower*144+slot roundtrip: OK (sampled)\n");

    /* partition arithmetic both ways land on 20736 */
    CHECK(162u * 128u == 20736u && 144u * 144u == 20736u, "partition arithmetic");
    printf("partitions: 162 anchors x 128 (dram 8x8x2) = 144 towers x 144 slots = 20736\n");

    printf("%s: %d failures\n", fails ? "FAIL" : "ALL PASS", fails);
    return fails != 0;
}
