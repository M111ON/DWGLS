#include <stdio.h>
#include <stdlib.h>
#include "../core/satree.h"

#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

static uint16_t cur[ST_MAXD];
static uint32_t n_shapes = 0, n_verified = 0, stride_k = 17;
static int bad = 0;

static int verify(const StShape *s) {
    uint16_t c[ST_MAXD];
    static uint8_t seen[ST_N];
    memset(seen, 0, sizeof seen);
    for (uint32_t a = 0; a < s->n; a++) {
        st_decode(s, a, c);
        for (int i = 0; i < s->d; i++) if (c[i] >= s->radix[i]) return -1;
        uint32_t b = st_encode(s, c);
        if (b != a || seen[b]) return -2;
        seen[b] = 1;
        /* ancestor span must contain the leaf, at every level */
        for (int lv = 0; lv <= s->d; lv++) {
            uint32_t st, ln; st_span(s, a, lv, &st, &ln);
            if (a < st || a >= st + ln) return -3;
        }
    }
    return 0;
}

static void gen(uint32_t rem, int depth) {
    if (rem == 1) {
        if (depth < 1) return;
        n_shapes++;
        if (n_shapes % stride_k == 0) {
            StShape s;
            if (st_shape(&s, ST_N, cur, depth) != 0 || verify(&s) != 0) bad++;
            n_verified++;
        }
        return;
    }
    if (depth >= ST_MAXD) return;
    for (uint32_t f = 2; f <= rem; f++)
        if (rem % f == 0) { cur[depth] = (uint16_t)f; gen(rem / f, depth + 1); }
}

int main(void) {
    StShape a, b, s;
    /* the shapes named by the designer: all describe the same 2304 cells */
    uint16_t r48[]  = {48, 48}, r2569[] = {256, 9}, r5764[] = {576, 4}, r7683[] = {768, 3}, r4[] = {4,4,4,4,3,3}, rm[] = {2,3,2,3,2,2,2,2,2,2};
    CHECK(st_shape(&a, ST_N, r48, 2) == 0 && verify(&a) == 0);
    CHECK(st_shape(&a, ST_N, r2569, 2) == 0 && verify(&a) == 0);
    CHECK(st_shape(&a, ST_N, r5764, 2) == 0 && verify(&a) == 0);
    CHECK(st_shape(&a, ST_N, r7683, 2) == 0 && verify(&a) == 0);
    CHECK(st_shape(&a, ST_N, r4, 6) == 0 && verify(&a) == 0);
    CHECK(st_shape(&a, ST_N, rm, 10) == 0 && verify(&a) == 0);

    /* invalid shapes rejected */
    uint16_t bad1[] = {48, 47}, bad2[] = {1, 2304}, bad3[] = {5, 7};
    CHECK(st_shape(&s, ST_N, bad1, 2) < 0 && st_shape(&s, ST_N, bad2, 2) < 0 && st_shape(&s, ST_N, bad3, 2) < 0);

    /* the 20736 field: 128x162 = 144x144, and 20736 = 9 x 2304 */
    uint16_t f1[] = {128, 162}, f2[] = {144, 144};
    CHECK(st_shape(&a, 20736, f1, 2) == 0 && st_shape(&b, 20736, f2, 2) == 0);
    CHECK(20736u == 9u * ST_N);

    /* cross-shape: both sides read the same address; coords differ, address identical */
    CHECK(st_shape(&a, ST_N, r48, 2) == 0 && st_shape(&b, ST_N, r2569, 2) == 0);
    for (uint32_t addr = 0; addr < ST_N; addr++) {
        uint16_t ca[ST_MAXD], cb[ST_MAXD], back[ST_MAXD];
        st_decode(&a, addr, ca);
        st_convert(&a, ca, &b, cb);
        CHECK(st_encode(&b, cb) == addr);
        st_convert(&b, cb, &a, back);
        CHECK(back[0] == ca[0] && back[1] == ca[1]);
    }
    /* worked example from the discussion: leaf 713 */
    { uint16_t c[ST_MAXD]; StShape q; uint16_t rq[] = {4,4,4,4,3,3};
      st_shape(&q, ST_N, rq, 6); st_decode(&q, 713, c);
      CHECK(st_encode(&q, c) == 713);
      printf("leaf 713 in 4,4,4,4,3,3 -> %u,%u,%u,%u,%u,%u\n", c[0], c[1], c[2], c[3], c[4], c[5]); }

    /* sampled sweep over EVERY ordered factorization of 2304 */
    gen(ST_N, 0);
    printf("ordered factorizations (depth<=%d): %u, verified %u, bad %d\n", ST_MAXD, n_shapes, n_verified, bad);
    CHECK(bad == 0 && n_verified > 100);

    /* dirty bitmap -> ranges */
    StDirty d; StRange rg[ST_N]; uint8_t ref[ST_N] = {0};
    st_dirty_init(&d, ST_N); srand(7);
    for (int i = 0; i < 300; i++) { uint32_t x = (uint32_t)rand() % ST_N; ref[x] = 1; st_mark(&d, x); }
    for (uint32_t x = 100; x < 164; x++) { ref[x] = 1; st_mark(&d, x); }      /* a solid run */
    uint32_t k = st_ranges(&d, rg, ST_N), covered = 0, last_end = 0;
    for (uint32_t i = 0; i < k; i++) {
        CHECK(rg[i].len >= 1 && (i == 0 || rg[i].start > last_end));         /* sorted, maximal (gap >= 1) */
        for (uint32_t j = 0; j < rg[i].len; j++) { CHECK(ref[rg[i].start + j]); covered++; }
        last_end = rg[i].start + rg[i].len;
    }
    uint32_t want = 0; for (uint32_t x = 0; x < ST_N; x++) want += ref[x];
    CHECK(covered == want && d.count == want);
    st_clear(&d); CHECK(d.count == 0 && st_ranges(&d, rg, ST_N) == 0);
    printf("dirty ranges: %u marked cells -> %u ranges\n", want, k);

    printf("satree: all tests passed\n");
    return 0;
}
