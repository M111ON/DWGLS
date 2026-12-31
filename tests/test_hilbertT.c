/* test_hilbertT.c - promotion test for core/geo_hilbertT.h +
 * core/geo_triangle_roll.h (owner designs 2026-12-30, probes:
 * hilbertT_probe.py, triangle_rolling_probe.py, triangle_3d_net_probe.py).
 *
 * 1) T code: one-hot set complete, rotation 4-cycle, mirror involution
 *    matching glyph symmetry, dihedral s.r.s = r^-1, glyph<->code table.
 * 2) Triangle 3D: octa skeleton derived (12 midpoint pairs at half-edge
 *    distance), corner faces exactly one 0 (12), central faces 000 (4),
 *    zero edges parallel to opposite face segment (mid-segment theorem).
 * 3) Rolling: 6 steps close the hexagon (heading+face return), face
 *    flips every roll, centre heading multiset {h,h,h+2,h+2,h+4,h+4}.
 * 4) Gear addition: shared-edge sums in {0,2}; 2 iff both sides assign 1.
 * 5) Extras: ht_turn step counts, U-U opposite slot, 2-bit index
 *    roundtrip, crown pairing (4 named cases + invalid).
 * Build (from repo root): gcc -O2 -std=c11 -Icore tests/test_hilbertT.c -o build/test_hilbertT
 */
#include <stdio.h>
#include <string.h>
#include "geo_hilbertT.h"
#include "geo_triangle_roll.h"

static int fails = 0;
#define CHECK(cond, ...) do { if (!(cond)) { printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); fails++; } } while (0)

static int popcount4(uint32_t x) { int n = 0; while (x) { n += (int)(x & 1u); x >>= 1; } return n; }

int main(void)
{
    setvbuf(stdout, NULL, _IOLBF, 0);

    /* ---- 1) Hilbert T code ---- */
    int valid_ok = 1;
    for (uint32_t c = 0; c < 16u; c++) {
        int expect = (c == 0x8u || c == 0x4u || c == 0x2u || c == 0x1u);
        if (ht_valid(c) != expect) valid_ok = 0;
        if (expect && popcount4(c) != 1) valid_ok = 0;
    }
    CHECK(valid_ok, "T one-hot validity over all 4-bit values");
    printf("T one-hot: exactly {1000,0100,0010,0001} valid: %s\n", valid_ok ? "YES" : "NO");

    /* rotation 4-cycle through all codes, back to start */
    uint32_t orbit[4];
    orbit[0] = HT_CODE_T;
    for (int i = 1; i < 4; i++) orbit[i] = ht_rot90(orbit[i - 1]);
    int cyc = ht_rot90(orbit[3]) == HT_CODE_T;
    uint32_t seen = 0;
    for (int i = 0; i < 4; i++) seen |= orbit[i];
    cyc &= (seen == 0xFu);
    for (int i = 0; i < 4; i++) {
        if (ht_rot90(HT_CODES[i]) == HT_CODES[i]) cyc = 0;
        if (ht_rot180(HT_CODES[i]) == HT_CODES[i]) cyc = 0;
        if (ht_rot180(HT_CODES[i]) != HT_CODES[(i + 2) & 3]) cyc = 0;
        if (ht_code_of_index(ht_index(HT_CODES[i])) != HT_CODES[i]) cyc = 0;
    }
    CHECK(cyc, "T rotation 4-cycle + rot180 opposite");
    printf("T rotation: T->-|->invT->|-->T cycle, no fixed points: %s\n", cyc ? "YES" : "NO");

    /* mirror: T/invT fixed, -| <-> |- swap; involution; dihedral srs=r^-1 */
    int mir = ht_mirror(HT_CODE_T) == HT_CODE_T
           && ht_mirror(HT_CODE_IT) == HT_CODE_IT
           && ht_mirror(HT_CODE_L) == HT_CODE_R
           && ht_mirror(HT_CODE_R) == HT_CODE_L
           && ht_mirror_symmetric(HT_CODE_T) && ht_mirror_symmetric(HT_CODE_IT)
           && !ht_mirror_symmetric(HT_CODE_L) && !ht_mirror_symmetric(HT_CODE_R);
    for (int i = 0; i < 4; i++) {
        uint32_t c = HT_CODES[i];
        if (ht_mirror(ht_mirror(c)) != c) mir = 0;
        if (ht_mirror(ht_rot90(ht_mirror(c))) != ht_rot90(ht_rot90(ht_rot90(c)))) mir = 0;
    }
    CHECK(mir, "T mirror glyph symmetry + dihedral relation");
    printf("T mirror: fixes T/invT, swaps -|/|- , srs=r^-1: %s\n", mir ? "YES" : "NO");

    /* ---- 2) Triangle 3D structural zero set ---- */
    /* big tetra regular: all pairs dist2 == 32 (doubled coords) */
    int reg = 1;
    for (uint32_t i = 0; i < 4u; i++)
        for (uint32_t j = i + 1u; j < 4u; j++)
            if (tr3_dist2(TR3_VERT[i], TR3_VERT[j]) != 32) reg = 0;
    CHECK(reg, "tetra vertices regular (dist2=32 all pairs)");
    printf("tetra: regular edge sqrt32 (doubled scale): %s\n", reg ? "YES" : "NO");

    /* octa skeleton: midpoint pairs at dist2==8 must number 12 */
    uint32_t octa_n = 0;
    for (uint32_t i = 0; i < 6u; i++)
        for (uint32_t j = i + 1u; j < 6u; j++)
            if (tr3_is_octa_edge(tr3_midpoint(i), tr3_midpoint(j))) octa_n++;
    CHECK(octa_n == 12, "octa skeleton count=%u (want 12)", octa_n);
    printf("octa skeleton: %u edges derived from midpoints: %s\n", octa_n, octa_n == 12 ? "YES" : "NO");

    /* corner faces: exactly one 0 each (12 faces); central faces: 000 (4) */
    int corner_ok = 1, central_ok = 1;
    for (uint32_t f = 0; f < 4u; f++) {
        for (uint32_t k = 0; k < 3u; k++) {
            Tr3Pt tri[3];
            tr3_corner_tri(f, k, tri);
            uint32_t p = tr3_pattern3(tri);
            int zeros = (p & 4u ? 0 : 1) + (p & 2u ? 0 : 1) + (p & 1u ? 0 : 1);
            if (zeros != 1) corner_ok = 0;
        }
        Tr3Pt cen[3];
        tr3_central_tri(f, cen);
        if (tr3_pattern3(cen) != 0u) central_ok = 0;
        /* zero edges are exactly the octa edges of this face: the inner
         * edge (midpoints pair) of each corner tri. Verify by edge value:
         * corner tri edge between its two midpoints must be 0. */
        for (uint32_t k = 0; k < 3u; k++) {
            Tr3Pt tri[3];
            tr3_corner_tri(f, k, tri);
            if (tr3_edge_value(tri[1], tri[2]) != 0) corner_ok = 0;
            if (tr3_edge_value(tri[0], tri[1]) != 1) corner_ok = 0;
            if (tr3_edge_value(tri[2], tri[0]) != 1) corner_ok = 0;
        }
    }
    CHECK(corner_ok, "corner faces exactly one 0 (inner edge) x12");
    CHECK(central_ok, "central octa faces 000 x4");
    printf("faces: corner 12x one-0, central 4x 000 (octa faces): %s/%s\n",
           corner_ok ? "YES" : "NO", central_ok ? "YES" : "NO");

    /* ---- 3) Rolling state machine ---- */
    {
        Tr3Roll s = {0, 0};
        uint8_t heads[6], faces[6];
        for (int i = 0; i < 6; i++) {
            tr3_roll_step(&s);
            heads[i] = s.heading; faces[i] = s.face;
        }
        int closed = (s.heading == 0 && s.face == 0);
        int flips = 1;
        for (int i = 1; i < 6; i++) if (faces[i] == faces[i - 1]) flips = 0;
        /* heading multiset after steps: {0,0,2,2,4,4} up to rotation start */
        int cnt[6] = {0,0,0,0,0,0};
        for (int i = 0; i < 6; i++) cnt[heads[i]]++;
        int shape = 1, nz = 0;
        for (int i = 0; i < 6; i++) { if (cnt[i] == 2) nz++; else if (cnt[i] != 0) shape = 0; }
        shape &= (nz == 3);
        /* exact sequence from start {0,0}; turn diffs are 0,2,0,2,0 */
        static const uint8_t want[6] = {2, 2, 4, 4, 0, 0};
        int seq = memcmp(heads, want, sizeof want) == 0;
        /* direct sequence check (not a discarded loop): every step's
         * heading delta (mod 6) must be one of 0/2 in pattern 0,2,0,2 */
        int diffok = 1;
        for (int i = 1; i < 6; i++) {
            uint8_t d = (uint8_t)((heads[i] + 6 - heads[i - 1]) % 6);
            uint8_t wd = (i % 2 == 1) ? 0u : 2u;   /* i=1:0, 2:2, 3:0, 4:2, 5:0 */
            if (d != wd) diffok = 0;
        }
        CHECK(closed && flips && shape && seq && diffok, "rolling 6 steps close hexagon");
        printf("rolling: closed=%d face-flips-every-roll=%d heading shape(3x2)=%d heads=%d %d %d %d %d %d\n",
               closed, flips, shape, heads[0], heads[1], heads[2], heads[3], heads[4], heads[5]);
    }

    /* ---- 4) Gear addition on shared edges ---- */
    {
        /* every subdivided edge: sum of the two incident face values.
         * Inner (octa) edges: 0+0=0 single-counted by both faces;
         * seam/dihedral edges are not summed here (face-internal check):
         * verify edge values are only {0,1} and sums over a corner tri
         * edge pair along the face = pattern sum in {2} (one 0, two 1s). */
        int ok = 1;
        for (uint32_t f = 0; f < 4u && ok; f++) {
            for (uint32_t k = 0; k < 3u; k++) {
                Tr3Pt tri[3];
                tr3_corner_tri(f, k, tri);
                int sum = tr3_edge_value(tri[0], tri[1]) + tr3_edge_value(tri[1], tri[2])
                        + tr3_edge_value(tri[2], tri[0]);
                if (sum != 2) ok = 0;
            }
        }
        /* real seams via tr3_seam_sum: each side read from ITS OWN face,
         * shared endpoints must match reversed. 12 corner|central seams
         * sum 0, 12 corner|corner (different big faces) seams sum 2;
         * every seam found exactly once across all face pairs. */
        Tr3Pt face[16][3];
        for (uint32_t f = 0; f < 4u; f++) {
            for (uint32_t k = 0; k < 3u; k++) tr3_corner_tri(f, k, face[f * 3u + k]);
            tr3_central_tri(f, face[12u + f]);
        }
        int inner = 0, half = 0, seams = 0;
        for (int a = 0; a < 16; a++)
            for (int ea = 0; ea < 3; ea++) {
                for (int b = a + 1; b < 16; b++)
                    for (int eb = 0; eb < 3; eb++) {
                        int sum = tr3_seam_sum(face[a], (uint32_t)ea, face[b], (uint32_t)eb);
                        if (sum < 0) continue;
                        seams++;   /* unordered: a<b counts each seam once */
                        /* both readings from own faces must agree here */
                        if (tr3_face_edge_value(face[a], (uint32_t)ea) !=
                            tr3_face_edge_value(face[b], (uint32_t)eb)) ok = 0;
                        if (sum == 0 && a < 12 && b >= 12) inner++;
                        else if (sum == 2 && b < 12 && a / 3 != b / 3) half++;
                        else { ok = 0; printf("  seam? a=%d ea=%d b=%d eb=%d sum=%d\n", a, ea, b, eb, sum); }
                    }
            }
        ok &= (inner == 12 && half == 12 && seams == 24);
        CHECK(ok, "gear addition: corner pattern sum 2; seams 0 (octa) / 2 (half-edge)");
        printf("gear: pattern sums + seam values (0 octa / 2 half): %s (inner=%d half=%d seams=%d)\n",
               ok ? "YES" : "NO", inner, half, seams);
    }

    /* ---- 5) ht_turn / U-U opposite / 2-bit index / crown pairing ---- */
    {
        int ok = 1;
        for (int i = 0; i < 4; i++)
            for (int j = 0; j < 4; j++) {
                if (ht_turn(HT_CODES[i], HT_CODES[j]) != ((j - i) & 3)) ok = 0;
                if (ht_uu_index(HT_CODES[i]) != ((i + 2) & 3)) ok = 0;
            }
        if (ht_turn(0u, HT_CODE_T) != -1 || ht_turn(HT_CODE_T, 0x3u) != -1) ok = 0;
        if (ht_turn(HT_CODE_T, HT_CODE_T) != 0) ok = 0;
        if (ht_turn(HT_CODE_T, HT_CODE_L) != 1) ok = 0;   /* one rot90 step */
        if (ht_turn(HT_CODE_T, HT_CODE_IT) != 2) ok = 0;  /* about-turn */
        if (ht_turn(HT_CODE_T, HT_CODE_R) != 3) ok = 0;   /* one step back */
        if (ht_uu_index(HT_CODE_T) != 2) ok = 0;          /* head top -> U-U at bottom slot */
        if (ht_uu_index(0u) != -1) ok = 0;
        /* 2-bit index roundtrip over all valid codes */
        for (int i = 0; i < 4; i++)
            if (ht_from_index2((uint32_t)ht_to_index2(HT_CODES[i])) != HT_CODES[i]) ok = 0;
        if (ht_to_index2(0u) != -1) ok = 0;
        /* crown pairing: the four named cases + unlisted/invalid */
        if (ht_crown_pair(HT_SIDE_LEFT, HT_SIDE_LEFT) != HT_CROWN_LEFT_PAIR) ok = 0;
        if (ht_crown_pair(HT_SIDE_RIGHT, HT_SIDE_LEFT) != HT_CROWN_BOTTOM_PAIR) ok = 0;
        if (ht_crown_pair(HT_SIDE_RIGHT, HT_SIDE_RIGHT) != HT_CROWN_RIGHT_PAIR) ok = 0;
        if (ht_crown_pair(HT_SIDE_NONE, HT_SIDE_LEFT) != HT_CROWN_NONE) ok = 0;
        if (ht_crown_pair(HT_SIDE_RIGHT, HT_SIDE_NONE) != HT_CROWN_NONE) ok = 0;
        if (ht_crown_pair(HT_SIDE_LEFT, HT_SIDE_RIGHT) != -1) ok = 0;
        if (ht_crown_pair(9, HT_SIDE_LEFT) != -1 || ht_crown_pair(HT_SIDE_LEFT, -1) != -1) ok = 0;
        CHECK(ok, "ht_turn/U-U/index2/crown pairing");
        printf("extras: turn diffs, U-U opposite slot, 2-bit roundtrip, crown 4 cases: %s\n", ok ? "YES" : "NO");
    }

    printf("%s: %d failures\n", fails ? "FAIL" : "ALL PASS", fails);
    return fails != 0;
}
