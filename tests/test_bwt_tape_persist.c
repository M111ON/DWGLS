/* test_bwt_tape_persist.c — tantrix tape saved beside the image loads in a
 * "fresh" tape (new process stand-in) and still gates: clean verifies,
 * tampered tape file is refused at load or fails verify.
 * BUILD: gcc -O2 -Wall -Icore tests/test_bwt_tape_persist.c -o /tmp/bwtp
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include "../core/bfs_wangate.h"

static int fails = 0;
#define CHECK(c, msg) do { if (!(c)) { printf("FAIL: %s\n", msg); fails++; } } while (0)

static BreathingFS fs;
static int8_t wdata[500], rdata[500];

int main(void) {
    const char *path = "bwt_tape_test.tape";
    for (int i = 0; i < 500; i++) wdata[i] = (int8_t)((i * 37 + 11) & 0xFF);
    bfs_init(&fs);
    CHECK(bfs_write(&fs, "f", wdata, 500) == 0, "write");

    BWTape t1; bwt_init(&t1);
    CHECK(bwt_seal(&fs, &t1, "f") == 4, "seal 4");
    CHECK(bwt_tape_save(&t1, path) == 0, "tape save");

    /* fresh process stand-in: brand-new tape, load from disk only */
    BWTape t2; bwt_init(&t2);
    CHECK(bwt_tape_load(&t2, path) == 0, "tape load");
    CHECK(memcmp(t2.tiles, t1.tiles, BWT_N) == 0 && memcmp(t2.has, t1.has, BWT_N) == 0, "tape identical");
    CHECK(bwt_verify(&fs, &t2, "f") == 0, "cross-process verify clean");
    uint32_t actual = 0;
    CHECK(bwt_read(&fs, &t2, "f", rdata, sizeof(rdata), &actual) == 0
          && actual == 500 && memcmp(rdata, wdata, 500) == 0, "cross-process gated read exact");

    /* tamper the tape file: flip a tile byte -> load ok but verify must refuse */
    {
        FILE *f = fopen(path, "r+b");
        CHECK(f != NULL, "open tape");
        const BFSFileEntry *e = bwt_find(&fs, "f");
        long off = 4L + (long)(e->home_block + 1); /* tiles region, a used block */
        fseek(f, off, SEEK_SET);
        int c = fgetc(f); fseek(f, off, SEEK_SET); fputc(c ^ 0x0C, f); /* flip exit bits */ fclose(f);
        BWTape t3; bwt_init(&t3);
        CHECK(bwt_tape_load(&t3, path) == 0, "tampered tape loads (bytes)");
        int v = bwt_verify(&fs, &t3, "f");
        printf("tampered-tape verify rc=%d (expect nonzero)\n", v);
        CHECK(v != 0, "tampered tape refused at verify");
    }

    /* missing tape file -> load fails honestly */
    { BWTape t4; bwt_init(&t4); CHECK(bwt_tape_load(&t4, "bwt_no_such.tape") == -1, "missing tape"); }

    /* gate policy is a RULE: DROP refuses, WARN_READ reads through + reports */
    {
        const BFSFileEntry *e = bwt_find(&fs, "f");
        uint32_t bi = e->home_block;
        fs.block_encoded[bi][0] ^= 0xFF;
        uint32_t act = 0; int gate = 0;
        int rc_drop = bwt_read(&fs, &t1, "f", rdata, sizeof(rdata), &act);
        int rc_warn = bwt_read_policy(&fs, &t1, "f", rdata, sizeof(rdata), &act,
                                      BWT_WARN_READ, &gate);
        printf("policy: DROP rc=%d, WARN rc=%d gate=%d (expect -11 / bfs-internal-refusal / -1)\n", rc_drop, rc_warn, gate);
        CHECK(rc_drop == -11, "DROP refuses tamper");
        /* WARN passes the tantrix gate (gate=-1 reported) but bfs_read's own
         * internal verify still refuses the flipped byte: two layers. */
        CHECK(rc_warn < 0 && rc_warn != -11 && gate == -1, "WARN reports gate, bfs layer still refuses");
        fs.block_encoded[bi][0] ^= 0xFF;
        CHECK(bwt_verify(&fs, &t1, "f") == 0, "clean again");
    }

    remove(path);
    printf(fails ? "FAILURES=%d\n" : "ALL PASS\n", fails);
    return fails != 0;
}
