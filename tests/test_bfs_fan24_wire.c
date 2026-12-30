/* test_bfs_fan24_wire.c — fan24 gear log is wired into BreathingFS:
 * push full-field scale moves through bfs_gear_push (8-bit events),
 * reconstruct the whole chain backward from the reader's current scale,
 * and from a mid-chain entry point (enter anywhere, lossless).
 * BUILD: gcc -O2 -Wall -Icore tests/test_bfs_fan24_wire.c -o /tmp/fan24wire
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include "breathing_fs.h"

int main(void) {
    BreathingFS fs; memset(&fs, 0, sizeof(fs));
    /* breathing_fs.h carries fg_log (FGXLog); init its header like the fs does */
    fgx_log_init(&fs.fg_log);

    const uint32_t seq[] = {0u, 100u, 5000u, 20735u, 42u, 1000u};
    for (uint32_t i = 1; i < sizeof(seq) / sizeof(seq[0]); i++) {
        int rc = bfs_gear_push(&fs.fg_log, seq[i - 1], seq[i]);
        if (rc != 0) { printf("T0 push %u->%u rc=%d\n", seq[i-1], seq[i], rc); return 1; }
    }
    printf("events=%u bytes=%u rim=%d\n", bfs_gear_count(&fs.fg_log),
           bfs_gear_bytes(&fs.fg_log), bfs_gear_is_rim(&fs.fg_log));

    uint32_t out[8];
    uint32_t n = bfs_gear_reconstruct(&fs.fg_log, seq[5], out, 8);
    int ok = (n == 6u);
    for (uint32_t i = 0; ok && i < 6u; i++) if (out[i] != seq[i]) ok = 0;
    printf("T1 full reconstruct from current: n=%u match=%d\n", n, ok ? 1 : 0);
    if (!ok) return 1;

    /* enter anywhere: the log's backward walk is relative — starting from a
     * mid-chain value yields the same prefix chain (first 3 entries). */
    FGXLog g2; fgx_log_init(&g2);
    if (bfs_gear_push(&g2, seq[0], seq[1]) || bfs_gear_push(&g2, seq[1], seq[2])) return 1;
    n = bfs_gear_reconstruct(&g2, seq[2], out, 8);
    ok = (n == 3u && out[0] == seq[0] && out[1] == seq[1] && out[2] == seq[2]);
    printf("T2 mid-entry reconstruct: n=%u match=%d\n", n, ok ? 1 : 0);
    if (!ok) return 1;

    /* home tooth (delta 0) emits nothing, honestly refused */
    int rc = bfs_gear_push(&fs.fg_log, 42u, 42u);
    printf("T3 home-tooth push rc=%d (expect -2), events still %u\n", rc, bfs_gear_count(&fs.fg_log));
    if (rc != -2) return 1;

    /* RIM mode: all moves multiples of 24 */
    FGXLog g3; fgx_log_init(&g3);
    if (bfs_gear_push(&g3, 0u, 24u) || bfs_gear_push(&g3, 24u, 96u)) return 1;
    printf("T4 rim log is_rim=%d (expect 1)\n", bfs_gear_is_rim(&g3));
    if (!bfs_gear_is_rim(&g3)) return 1;

    /* T5: pointer lens is driven by fan24 on seeker moves, home at go_home */
    {
        BreathingFS fs2; bfs_init(&fs2);
        fs2.seeker.home_pos = 10000u; fs2.seeker.current_pos = 10000u;
        bfs_move_seeker(&fs2, 0.3); /* space 6220 -> current wraps to 3780, delta tooth != 0 */
        printf("T5 after move: current=%u lens_ratio=%u (expect != 65536)\n",
               fs2.seeker.current_pos, fs2.ptr_lens.ratio_q16);
        if (fs2.ptr_lens.ratio_q16 == 65536u) return 1;
        bfs_go_home(&fs2);
        printf("T5 after go_home: current=%u lens_ratio=%u (expect 10000 / 65536)\n",
               fs2.seeker.current_pos, fs2.ptr_lens.ratio_q16);
        if (fs2.ptr_lens.ratio_q16 != 65536u || fs2.seeker.current_pos != 10000u) return 1;
        bfs_destroy(&fs2);
    }

    /* T6: delta_log cap is a RULE — gear + lens are not gated by it;
     * gear overflow at FG_LOG_CAP is counted, not silently dropped. */
    {
        BreathingFS fs3; bfs_init(&fs3);
        fs3.seeker.home_pos = 10000u; fs3.seeker.current_pos = 10000u;
        fs3.delta_count = BFS_DELTA_LOG_CAP; /* raw log full */
        bfs_move_seeker(&fs3, 0.3);
        printf("T6 delta-full move: lens=%u (expect != 65536), delta_count=%u (expect %u)\n",
               fs3.ptr_lens.ratio_q16, fs3.delta_count, (uint32_t)BFS_DELTA_LOG_CAP);
        if (fs3.ptr_lens.ratio_q16 == 65536u || fs3.delta_count != BFS_DELTA_LOG_CAP) return 1;
        for (uint32_t i = 0; i < 300u; i++) bfs_gear_push(&fs3.fg_log, i, i + 1u);
        uint32_t before = fs3.gear_overflow_count;
        fs3.seeker.home_pos = 10000u; fs3.seeker.current_pos = 10000u;
        bfs_move_seeker(&fs3, 0.3);
        printf("T6 gear overflow: before=%u after=%u (expect after=before+1)\n",
               before, fs3.gear_overflow_count);
        if (fs3.gear_overflow_count != before + 1u) return 1;
        bfs_destroy(&fs3);
    }

    printf("ALL PASS\n");
    return 0;
}
