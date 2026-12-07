/* test_ring_compat.c - which timeline rings are compatible with the 20736 capo?
 *
 * 1440 is the ico-era temporal ring (12 faces x 120); the current container is
 * 20736 = 144 x 144. Before choosing a ring for any capo-aligned timeline work,
 * prove the candidates against the field arithmetic:
 *   - stride-37 must be a bijection on R (gcd(37,R)==1, one full cycle)
 *   - R must divide 20736 to tile the capo (else it is a legacy/independent ring)
 *   - R must split into 12 faces and 3 rails (the two structures every era kept)
 *
 * Oracle: integer arithmetic only. No repo function is used as its own oracle.
 */
#include <stdio.h>
#include <stdint.h>

#define FIELD  20736u
#define STRIDE    37u
#define MAX_R   4096u

static int g_pass = 0, g_fail = 0;
#define CHECK(cond, msg) do { \
    if (cond) { g_pass++; printf("  PASS  %s\n", msg); } \
    else      { g_fail++; printf("  FAIL  %s\n", msg); } \
} while (0)

/* stride-37 walk covers every residue exactly once and returns home */
static int stride_cycle_ok(uint32_t r) {
    if (r == 0) return 0;
    static uint8_t seen[MAX_R];
    for (uint32_t i = 0; i < r; i++) seen[i] = 0;
    uint32_t e = 0;
    for (uint32_t i = 0; i < r; i++) {
        if (seen[e]) return 0;         /* repeat before covering all */
        seen[e] = 1;
        e = (e + STRIDE) % r;
    }
    return e == 0;                     /* closed the cycle */
}

int main(void) {
    const uint32_t rings[] = { 1440u, 1152u, 2304u, 1728u, 720u, 576u, 3456u };
    const uint32_t n = sizeof(rings) / sizeof(rings[0]);
    int all_stride = 1, all_12 = 1, all_3 = 1;

    printf("field=%u stride=%u\n", FIELD, STRIDE);
    printf("  R    20736%%R   R/12  R/3   capo-tiling\n");
    for (uint32_t i = 0; i < n; i++) {
        uint32_t r = rings[i];
        int cyc = stride_cycle_ok(r);
        uint32_t div = FIELD % r;
        uint32_t per_face = (r % 12u == 0) ? r / 12u : 0;
        uint32_t lane = (r % 3u == 0) ? r / 3u : 0;
        printf("  %-5u %-8u %-5u %-5u %s\n", r, div, per_face, lane,
               div == 0 ? "yes" : "no (independent)");
        if (!cyc) all_stride = 0;
        if (per_face == 0) all_12 = 0;
        if (lane == 0) all_3 = 0;
    }

    CHECK(all_stride, "stride-37 is one full cycle on every candidate ring");
    CHECK(all_12, "every candidate splits into 12 faces");
    CHECK(all_3, "every candidate splits into 3 rail lanes (R/3)");

    /* the specific facts the ring decision rests on */
    CHECK(1440u == 12u * 120u, "1440 = 12 faces x 120 (ico-era ring)");
    CHECK(FIELD % 1440u != 0, "1440 does NOT tile the 20736 capo (20736/1440 = 14.4)");
    CHECK(FIELD % 1152u == 0 && FIELD / 1152u == 18u, "1152 tiles capo x18 (1 tesseract)");
    CHECK(FIELD % 2304u == 0 && FIELD / 2304u == 9u, "2304 tiles capo x9 (2 tesseracts)");
    CHECK(FIELD % 1728u == 0 && FIELD / 1728u == 12u, "1728 tiles capo x12 (= FS_PIPES)");
    CHECK(1440u / 3u == 480u && 1152u / 3u == 384u && 2304u / 3u == 768u,
          "rail 120-degree offsets stay integer (R/3)");

    printf("──────────────────────────────\nPASS: %d  FAIL: %d\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
