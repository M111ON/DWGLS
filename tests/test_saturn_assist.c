#include <stdio.h>
#include "../core/saturn_assist.h"

#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

int main(int argc, char **argv) {
    int dev = argc > 1 ? atoi(argv[1]) : 1;
    SaAssist a;
    /* 64 slots x 1KB, 8-slot sync window */
    CHECK(sa_init(&a, dev, 64 * 1024, 1024, 8 * 1024) == SA_OK);
    CHECK(a.n_slots == 64 && a.sync_n == 8);

    uint8_t buf[1024], out[1024]; char nm[32];
    for (int i = 0; i < 1024; i++) buf[i] = (uint8_t)(i * 13 + 7);

    /* roundtrip, overwrite, oversize, miss */
    CHECK(sa_put(&a, "w0", buf, 1024) == SA_OK);
    CHECK(sa_get(&a, "w0", out, 1024) == 1024 && memcmp(buf, out, 1024) == 0);
    buf[0] ^= 0xFF;
    CHECK(sa_put(&a, "w0", buf, 1024) == SA_OK && a.used == 1);
    CHECK(sa_get(&a, "w0", out, 1024) == 1024 && out[0] == buf[0]);
    CHECK(sa_put(&a, "big", buf, 2048) == SA_ERR_SIZE);
    CHECK(sa_get(&a, "nope", out, 1024) == SA_ERR_MISS);

    /* ring overflow keeps used <= cap */
    for (int i = 0; i < 200; i++) {
        sprintf(nm, "k%d", i); buf[1] = (uint8_t)i;
        CHECK(sa_put(&a, nm, buf, 1024) == SA_OK && a.used <= a.n_slots);
    }
    CHECK(sa_verify(&a) == 0);
    CHECK(sa_get(&a, "k199", out, 1024) == 1024 && out[1] == 199);
    CHECK(sa_get(&a, "k0", out, 1024) == SA_ERR_MISS);

    /* full snapshot, trash, recover */
    CHECK(sa_snapshot(&a) == SA_OK && a.dirty.count == 0);
    char wname[SA_NAME_MAX]; uint32_t wlen = 0; int wi = -1;
    for (uint32_t i = 0; i < a.sync_n; i++) if (a.len[i]) { wi = (int)i; break; }
    CHECK(wi >= 0);
    strcpy(wname, a.name[wi]); wlen = a.len[wi];
    CHECK(sa_get(&a, wname, out, 1024) == wlen);
    uint8_t before[1024]; memcpy(before, out, 1024);
    memset(buf, 0xAA, 1024);
    for (int i = 0; i < 64; i++) { sprintf(nm, "z%d", i); sa_put(&a, nm, buf, 1024); }
    CHECK(sa_recover(&a) == SA_OK && sa_verify(&a) == 0 && a.dirty.count == 0);
    CHECK(sa_get(&a, wname, out, 1024) == wlen && memcmp(before, out, wlen) == 0);
    CHECK(sa_get(&a, "z63", out, 1024) == SA_ERR_MISS);

    /* ---- incremental sync via satree dirty ranges ---- */
    SaAssist b;
    CHECK(sa_init(&b, dev, 64 * 1024, 1024, 8 * 1024) == SA_OK);
    StRange rg[ST_N]; uint8_t p[1024];
    memset(p, 0x11, 1024);
    CHECK(sa_sync_dirty(&b) == 0);                                   /* nothing written yet */
    for (int i = 0; i < 3; i++) { sprintf(nm, "a%d", i); p[0] = (uint8_t)i; CHECK(sa_put(&b, nm, p, 1024) == SA_OK); }
    CHECK(sa_dirty_ranges(&b, rg, ST_N) == 1 && rg[0].start == 0 && rg[0].len == 3);   /* 3 contiguous = 1 range */
    CHECK(sa_sync_dirty(&b) == 3 * 1024 && b.dirty.count == 0);      /* only 3 KB moved, not the 8 KB window */
    CHECK(sa_sync_dirty(&b) == 0);                                   /* idle sync is free */
    p[0] = 0x77; CHECK(sa_put(&b, "a1", p, 1024) == SA_OK);          /* overwrite one slot */
    CHECK(sa_dirty_ranges(&b, rg, ST_N) == 1 && rg[0].start == 1 && rg[0].len == 1);
    CHECK(sa_sync_dirty(&b) == 1024);
    for (int i = 3; i < 20; i++) { sprintf(nm, "a%d", i); p[0] = (uint8_t)i; CHECK(sa_put(&b, nm, p, 1024) == SA_OK); }
    CHECK(sa_sync_dirty(&b) == 5 * 1024);                            /* slots 3..7 only; 8..19 are carry, untracked */
    /* damage VRAM, recover from the incrementally-built mirror */
    memset(p, 0xEE, 1024);
    for (int i = 0; i < 64; i++) { sprintf(nm, "t%d", i); sa_put(&b, nm, p, 1024); }
    CHECK(sa_recover(&b) == SA_OK && sa_verify(&b) == 0);
    CHECK(sa_get(&b, "a1", out, 1024) == 1024 && out[0] == 0x77 && out[1] == 0x11);
    CHECK(sa_get(&b, "a2", out, 1024) == 1024 && out[0] == 2);
    CHECK(sa_get(&b, "a7", out, 1024) == 1024 && out[0] == 7);
    CHECK(sa_get(&b, "a19", out, 1024) == SA_ERR_MISS);              /* carry dropped by design */
    CHECK(sa_get(&b, "t63", out, 1024) == SA_ERR_MISS);

    sa_free(&a); sa_free(&b);
    printf("saturn_assist: all tests passed (incl. incremental sync)\n");
    return 0;
}
