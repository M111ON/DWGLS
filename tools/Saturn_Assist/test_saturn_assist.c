#include <stdio.h>
#include "saturn_assist.h"

#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

int main(int argc, char **argv) {
    int dev = argc > 1 ? atoi(argv[1]) : 0;      /* spare GPU */
    SaAssist a;
    /* tiny: 64 slots x 1KB, 8-slot sync window */
    CHECK(sa_init(&a, dev, 64 * 1024, 1024, 8 * 1024) == SA_OK);
    CHECK(a.n_slots == 64 && a.sync_n == 8);

    uint8_t buf[1024], out[1024];
    char nm[32];
    for (int i = 0; i < 1024; i++) buf[i] = (uint8_t)(i * 13 + 7);

    /* roundtrip + overwrite */
    CHECK(sa_put(&a, "w0", buf, 1024) == SA_OK);
    CHECK(sa_get(&a, "w0", out, 1024) == 1024 && memcmp(buf, out, 1024) == 0);
    buf[0] ^= 0xFF;
    CHECK(sa_put(&a, "w0", buf, 1024) == SA_OK && a.used == 1);
    CHECK(sa_get(&a, "w0", out, 1024) == 1024 && out[0] == buf[0]);

    /* oversize rejected, miss reported */
    CHECK(sa_put(&a, "big", buf, 2048) == SA_ERR_SIZE);
    CHECK(sa_get(&a, "nope", out, 1024) == SA_ERR_MISS);

    /* overflow ring: used never exceeds cap, oldest evicted */
    for (int i = 0; i < 200; i++) {
        sprintf(nm, "k%d", i);
        buf[1] = (uint8_t)i;
        CHECK(sa_put(&a, nm, buf, 1024) == SA_OK);
        CHECK(a.used <= a.n_slots);
    }
    CHECK(sa_verify(&a) == 0);
    CHECK(sa_get(&a, "k199", out, 1024) == 1024 && out[1] == 199);
    CHECK(sa_get(&a, "k0", out, 1024) == SA_ERR_MISS);

    /* snapshot -> trash -> recover: window kept, carry dropped */
    CHECK(sa_snapshot(&a) == SA_OK);
    char wname[SA_NAME_MAX]; uint32_t wlen = 0; int wi = -1;
    for (uint32_t i = 0; i < a.sync_n; i++) if (a.len[i]) { wi = (int)i; break; }
    CHECK(wi >= 0);
    strcpy(wname, a.name[wi]); wlen = a.len[wi];
    CHECK(sa_get(&a, wname, out, 1024) == wlen);
    uint8_t before[1024]; memcpy(before, out, 1024);

    memset(buf, 0xAA, 1024);
    for (int i = 0; i < 64; i++) { sprintf(nm, "z%d", i); sa_put(&a, nm, buf, 1024); }
    CHECK(sa_recover(&a) == SA_OK);
    CHECK(sa_verify(&a) == 0);
    CHECK(sa_get(&a, wname, out, 1024) == wlen && memcmp(before, out, wlen) == 0);
    CHECK(sa_get(&a, "z63", out, 1024) == SA_ERR_MISS);

    sa_free(&a);
    printf("saturn_assist: all tests passed\n");
    return 0;
}
