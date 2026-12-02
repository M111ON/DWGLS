#include <stdio.h>
#include <stdlib.h>
#include "../core/satree_remote.h"

#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

static uint32_t A[ST_N * SR_W], B[ST_N * SR_W];
static uint64_t rs = 12345;
static uint32_t rnd(void) { rs = sr_mix(rs); return (uint32_t)(rs >> 32); }

static void put_hdr(uint8_t *b, uint32_t n, uint32_t count) {
    memset(b, 0, 64); sr_put32(b, SR_MAGIC); sr_put32(b + 4, n); sr_put32(b + 16, count);
}

int main(void) {
    /* 1. canonical probe equals the GPU experiment's INT total hash (CPU/GPU0/GPU1 all gave this) */
    CHECK(sr_probe(SR_PROBE_SEED, ST_N) == 0xdc9af84513bbb57aULL);

    /* 2. handshake */
    SrHello h, p;
    sr_hello_make(&h, ST_N);
    CHECK(sr_hello_check(&h, ST_N) == SR_OK);
    p = h; p.magic ^= 1;   CHECK(sr_hello_check(&p, ST_N) == SR_E_MAGIC);
    p = h; p.ver = 2;      CHECK(sr_hello_check(&p, ST_N) == SR_E_VER);
    p = h; p.n = 2305;     CHECK(sr_hello_check(&p, ST_N) == SR_E_N);
    p = h; p.w = 32;       CHECK(sr_hello_check(&p, ST_N) == SR_E_W);
    p = h; p.probe ^= 1;   CHECK(sr_hello_check(&p, ST_N) == SR_E_PROBE);
    CHECK(sr_hello_check(&h, 1152) == SR_E_N);   /* different table size */

    /* 3. two sides with DIFFERENT shapes build the same table */
    StShape sa, sb;
    uint16_t ra[] = {48, 48}, rb[] = {256, 9};
    CHECK(st_shape(&sa, ST_N, ra, 2) == 0 && st_shape(&sb, ST_N, rb, 2) == 0);
    uint64_t s0 = 777, s1 = 0xABCDEF01ULL;
    for (uint32_t a = 0; a < ST_N; a++) { sr_gen_cell(s0, a, A + (size_t)a * SR_W); sr_gen_cell(s0, a, B + (size_t)a * SR_W); }
    CHECK(memcmp(A, B, sizeof A) == 0);

    /* 4. sender mutates: scattered cells + a contiguous block + one whole branch of shape A (level 1) */
    StDirty da, db; st_dirty_init(&da, ST_N); st_dirty_init(&db, ST_N);
    for (int i = 0; i < 150; i++) st_mark(&da, rnd() % ST_N);
    for (uint32_t a = 1000; a < 1100; a++) st_mark(&da, a);
    uint32_t bs, bl; st_span(&sa, 500, 1, &bs, &bl);          /* 48x48: level-1 node = 48 cells */
    CHECK(bl == 48);
    for (uint32_t a = bs; a < bs + bl; a++) st_mark(&da, a);
    for (uint32_t a = 0; a < ST_N; a++) if (st_is_dirty(&da, a)) sr_gen_cell(s1, a, A + (size_t)a * SR_W);
    CHECK(memcmp(A, B, sizeof A) != 0);

    static StRange ra_[ST_N], rb_[ST_N]; static uint8_t wire[SR_HDR_BYTES + ST_N * 8];
    uint32_t nr = st_ranges(&da, ra_, ST_N);
    int wl = sr_patch_encode(wire, sizeof wire, ST_N, s1, ra_, nr);
    CHECK(wl > 0 && (uint32_t)wl == SR_HDR_BYTES + nr * 8);
    int has_branch = 0;
    for (uint32_t i = 0; i < nr; i++) if (ra_[i].start <= bs && ra_[i].start + ra_[i].len >= bs + bl) has_branch = 1;
    CHECK(has_branch);                                         /* whole changed branch = inside one range */

    uint64_t seed_in; uint32_t nr2;
    CHECK(sr_patch_decode(wire, (uint32_t)wl, ST_N, &seed_in, rb_, ST_N, &nr2) == SR_OK);
    CHECK(seed_in == s1 && nr2 == nr && memcmp(ra_, rb_, nr * sizeof(StRange)) == 0);
    uint32_t cells = sr_apply(B, ST_N, seed_in, rb_, nr2, &db);
    CHECK(cells == da.count && db.count == da.count);
    CHECK(memcmp(A, B, sizeof A) == 0);                        /* full-table equality after patch */
    CHECK(sr_apply(B, ST_N, seed_in, rb_, nr2, NULL) == cells && memcmp(A, B, sizeof A) == 0);  /* idempotent */

    /* receiver reads the same changed set through ITS shape: a 256x9 node = 9 cells; dirty cells map to nodes */
    uint32_t nodes_b = 0, last = 0xFFFFFFFFu;
    for (uint32_t a = 0; a < ST_N; a++) if (st_is_dirty(&db, a)) { uint32_t n = st_ancestor(&sb, a, 1); if (n != last) { nodes_b++; last = n; } }
    CHECK(nodes_b > 0 && nodes_b <= db.count);

    /* 5. idle patch */
    uint8_t idle[SR_HDR_BYTES];
    CHECK(sr_patch_encode(idle, sizeof idle, ST_N, 1, NULL, 0) == (int)SR_HDR_BYTES);
    CHECK(sr_patch_decode(idle, SR_HDR_BYTES, ST_N, &seed_in, rb_, ST_N, &nr2) == SR_OK && nr2 == 0);

    /* 6. hostile / broken wire input must be rejected, never crash */
    uint8_t w[64]; StRange o[8]; uint32_t c;
    CHECK(sr_patch_decode(wire, 10, ST_N, &seed_in, o, 8, &c) == SR_E_SIZE);            /* short header */
    CHECK(sr_patch_decode(wire, (uint32_t)wl - 4, ST_N, &seed_in, rb_, ST_N, &c) == SR_E_SIZE);  /* truncated */
    memcpy(w, wire, 20); w[0] ^= 1; CHECK(sr_patch_decode(w, 20, ST_N, &seed_in, o, 8, &c) == SR_E_MAGIC);
    put_hdr(w, 1152, 0);  CHECK(sr_patch_decode(w, 20, ST_N, &seed_in, o, 8, &c) == SR_E_N);
    put_hdr(w, ST_N, 3);  CHECK(sr_patch_decode(w, 20 + 24, ST_N, &seed_in, o, 2, &c) == SR_E_CAP);       /* exceeds caller max */
    put_hdr(w, ST_N, 0xFFFFFFFFu); CHECK(sr_patch_decode(w, 20, ST_N, &seed_in, o, 8, &c) == SR_E_CAP);   /* absurd count */
    put_hdr(w, ST_N, 1); sr_put32(w + 20, 5); sr_put32(w + 24, 0);        CHECK(sr_patch_decode(w, 28, ST_N, &seed_in, o, 8, &c) == SR_E_RANGE);  /* len 0 */
    put_hdr(w, ST_N, 1); sr_put32(w + 20, ST_N); sr_put32(w + 24, 1);     CHECK(sr_patch_decode(w, 28, ST_N, &seed_in, o, 8, &c) == SR_E_RANGE);  /* start==N */
    put_hdr(w, ST_N, 1); sr_put32(w + 20, 2300); sr_put32(w + 24, 10);    CHECK(sr_patch_decode(w, 28, ST_N, &seed_in, o, 8, &c) == SR_E_RANGE);  /* past end */
    put_hdr(w, ST_N, 1); sr_put32(w + 20, 0xFFFFFFF0u); sr_put32(w + 24, 0x20); CHECK(sr_patch_decode(w, 28, ST_N, &seed_in, o, 8, &c) == SR_E_RANGE); /* overflow */
    put_hdr(w, ST_N, 2); sr_put32(w + 20, 100); sr_put32(w + 24, 10); sr_put32(w + 28, 50); sr_put32(w + 32, 5);
    CHECK(sr_patch_decode(w, 36, ST_N, &seed_in, o, 8, &c) == SR_E_ORDER);            /* unsorted */
    put_hdr(w, ST_N, 2); sr_put32(w + 20, 100); sr_put32(w + 24, 10); sr_put32(w + 28, 105); sr_put32(w + 32, 5);
    CHECK(sr_patch_decode(w, 36, ST_N, &seed_in, o, 8, &c) == SR_E_ORDER);            /* overlap */
    CHECK(sr_patch_encode(w, 10, ST_N, 1, ra_, nr) == SR_E_CAP);

    printf("satree_remote: all checks passed\n");
    printf("  dirty cells %u in %u ranges | wire %d B | full table %u B | cell-list(4B each) %u B\n",
           da.count, nr, wl, (unsigned)sizeof A, da.count * 4);
    printf("  receiver (256x9) sees %u level-1 nodes touched\n", nodes_b);
    return 0;
}
