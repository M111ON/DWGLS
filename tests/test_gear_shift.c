/* test_gear_shift.c — GearShift routing layer unit tests (standalone, no llama).
 * Covers: register/stream_from byte-exact copy, DONE skip, reset+re-stream,
 * size-mismatch failure state, invalidate, priorities, stats counters. */
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include "../core/infra/gear_shift.h"

static int g_pass = 0, g_fail = 0;
#define CHECK(cond, msg) do { \
    if (cond) { g_pass++; printf("  PASS %s\n", msg); } \
    else { g_fail++; printf("  FAIL %s\n", msg); } } while (0)

typedef struct { uint8_t *dst; size_t need; } Dst;
static int dst_memcpy(const void *src, size_t sz, void *dst_ctx, void *ud) {
    Dst *d = (Dst *)dst_ctx;
    (void)ud;
    if (!d || sz != d->need) return -1;
    memcpy(d->dst, src, sz);
    return 0;
}

static GearShiftStore gs; /* static: 2048 entries */

int main(void) {
    unsigned char srcA[64], srcB[64], outA[64], outB[64];
    for (int i = 0; i < 64; i++) { srcA[i] = (unsigned char)i; srcB[i] = (unsigned char)(255 - i); }
    memset(outA, 0, sizeof(outA)); memset(outB, 0, sizeof(outB));

    gs_init(&gs);
    CHECK(gs_register(&gs, "blk.0.attn_q.weight", 0) == 0, "register blk.0");
    CHECK(gs_register(&gs, "blk.39.ffn_down_exps.weight", 39) == 0, "register blk.39");
    CHECK(gs.n_entries == 2, "n_entries==2");

    Dst da = { outA, sizeof(outA) }, db = { outB, sizeof(outB) };
    CHECK(gs_set_dest(&gs, "blk.0.attn_q.weight", dst_memcpy, &da, NULL) == 0, "set_dest A");
    CHECK(gs_set_dest(&gs, "blk.39.ffn_down_exps.weight", dst_memcpy, &db, NULL) == 0, "set_dest B");
    CHECK(gs_set_dest(&gs, "nope", dst_memcpy, &da, NULL) == -1, "set_dest missing -> -1");

    CHECK(gs_stream_from(&gs, "blk.0.attn_q.weight", srcA, sizeof(srcA)) == 0, "stream A rc=0");
    CHECK(memcmp(outA, srcA, 64) == 0, "stream A bytes exact");
    CHECK(gs_stream_from(&gs, "blk.39.ffn_down_exps.weight", srcB, sizeof(srcB)) == 0, "stream B rc=0");
    CHECK(memcmp(outB, srcB, 64) == 0, "stream B bytes exact");
    CHECK(gs.n_streamed == 2 && gs.n_errors == 0, "counters streamed=2 errors=0");

    /* DONE entries skip re-stream (return 0, dst untouched) */
    memset(outA, 0xEE, sizeof(outA));
    CHECK(gs_stream_from(&gs, "blk.0.attn_q.weight", srcB, sizeof(srcB)) == 0, "re-stream DONE rc=0 (skip)");
    CHECK(outA[0] == 0xEE, "re-stream DONE leaves dst untouched");

    /* reset + re-stream with new source */
    gs_reset_done(&gs);
    CHECK(gs_stream_from(&gs, "blk.0.attn_q.weight", srcB, sizeof(srcB)) == 0, "after reset stream rc=0");
    CHECK(memcmp(outA, srcB, 64) == 0, "after reset bytes = new src");

    /* size mismatch -> FAILED + error counter */
    {
        GSEntry *e = gs_find(&gs, "blk.39.ffn_down_exps.weight");
        CHECK(e && e->state == GS_IDLE, "B idle after reset");
        gs_reset_done(&gs);
        int rc = gs_stream_from(&gs, "blk.39.ffn_down_exps.weight", srcA, 32);
        CHECK(rc != 0, "size mismatch rc!=0");
        e = gs_find(&gs, "blk.39.ffn_down_exps.weight");
        CHECK(e && e->state == GS_FAILED, "state=FAILED after mismatch");
        CHECK(gs.n_errors == 1, "n_errors==1");
    }

    /* priorities + layer record */
    float priors[2] = { 0.25f, 0.9f };
    gs_update_priorities(&gs, priors, 2);
    CHECK(gs.entries[0].priority == 0.25f && gs.entries[1].priority == 0.9f, "priorities set");
    CHECK(gs.entries[1].layer == 39, "layer recorded");

    /* invalidate removes + shrinks */
    CHECK(gs_invalidate(&gs, "blk.0.attn_q.weight") == 0, "invalidate A");
    CHECK(gs.n_entries == 1 && gs_find(&gs, "blk.0.attn_q.weight") == NULL, "A gone, n=1");
    CHECK(gs_invalidate(&gs, "blk.0.attn_q.weight") == -1, "invalidate missing -> -1");

    gs_stats(&gs, stdout);
    printf("\nRESULT: %d PASS / %d FAIL\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
