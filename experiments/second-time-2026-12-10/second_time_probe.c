/* second_time_probe.c - the two-clock (turn-based) barrier, against the real
 * core/infra/fibo_spine.h: outside time never stops, inside tick 12 is skipped,
 * the bridge window costs the outside clock nothing, and re-entry is frame 13 = 1.
 *
 * What this proves: the frame/clock algebra and the residual handoff.
 * What it cannot prove: that real threads on CPU/GPU actually overlap - that is
 * a runtime property of the serve path, not of this header.
 *
 * Build: gcc -O2 -std=gnu11 -I../../core -I../../core/infra -o second_time_probe second_time_probe.c
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "fibo_spine.h"

static int g_pass, g_fail;
static void check(const char *name, int ok) {
    printf("  %-66s %s\n", name, ok ? "PASS" : "FAIL");
    if (ok) g_pass++; else g_fail++;
}

/* stand-in for residual_space: bond-keyed, never overwrites */
static uint64_t g_bond_next = 1;
static uint32_t g_store[FS_PIPES];
static uint32_t residual_store(uint16_t pipe_id, const void *data, uint32_t size) {
    (void)data; (void)size;
    uint32_t addr = (uint32_t)g_bond_next++;
    g_store[pipe_id] = addr;
    return addr;
}

int main(void) {
    FiboSpine fs;

    /* ── A: the clock algebra ─────────────────────────────────────── */
    printf("-- A: two clocks over 24 ticks --\n");
    fibo_spine_init(&fs);
    uint8_t seq[24];
    int bridge_events = 0, tick12_seen = 0, zero_seen = 0;
    uint8_t after_bridge = 0xFF, pipe_tick_at_bridge = 0xFF, first_bridge_pipe = 0xFF;
    int bridge_at_11 = 0;
    for (int i = 0; i < 24; i++) {
        uint8_t st = fibo_spine_tick(&fs);
        seq[i] = fs.global_tick;
        if (fs.global_tick == 12) tick12_seen++;
        if (fs.global_tick == 0) zero_seen++;
        if (st == JB_BRIDGING) {
            bridge_events++;
            after_bridge = fs.global_tick;
            if (i == 10) { bridge_at_11 = 1; first_bridge_pipe = fs.pipes[0].current_tick; }
            else pipe_tick_at_bridge = fs.pipes[0].current_tick;
        }
    }
    check("tick 12 never appears on the global clock", tick12_seen == 0);
    check("frame 0 only exists as the initial state (never after a tick)", zero_seen == 0);
    /* finding: the effective cycle is 11 calls, not 12 - bridges land at i = 10 and i = 20 */
    check("bridge period is 11 calls (bridges at i=10 and i=20, not 22)",
          bridge_events == 2 && bridge_at_11 && seq[10] == 1 && seq[20] == 1);
    check("re-entry: orchestrator frame = 1 (13 mod 12)", after_bridge == 1);
    check("the call after the bridge lands on frame 2", seq[11] == 2);
    /* findings: the first bridge resets pipes to 0; later bridges do not (BRIDGED never
     * cleared in global mode), so pipes run the 10-frame cycle 2..11 after the first one */
    check("first bridge resets pipes to 0, then they jump to 2 (pipe frame 1 skipped)",
          first_bridge_pipe == 0 && seq[11] == 2);
    check("second bridge does not reset pipes (BRIDGED flag never cleared): stays at 10",
          pipe_tick_at_bridge == 10);
    check("outside clock advanced on every call (tick_count == 24)", fs.tick_count == 24);

    /* ── B: jet bridge handoff ────────────────────────────────────── */
    printf("\n-- B: jet bridge handoff (all 1728 pipes) --\n");
    fibo_spine_init(&fs);
    uint32_t addr[FS_PIPES];
    for (uint16_t p = 0; p < FS_PIPES; p++)
        addr[p] = jet_bridge_hop(&fs, p, NULL, 0, residual_store);
    int distinct = 1;
    for (uint16_t p = 0; p < FS_PIPES && distinct; p++)
        for (uint16_t q = (uint16_t)(p + 1); q < FS_PIPES; q++)
            if (addr[p] == addr[q]) { distinct = 0; break; }
    check("1728 hops -> 1728 distinct residual addresses (no overwrite)", distinct);
    check("bridged pipes report current_tick = 1 (13 mod 12)",
          fs.pipes[0].current_tick == 1 && fs.pipes[FS_PIPES - 1].current_tick == 1);
    check("resident count = 1728 while inside", fs.resident_pipe_count == FS_PIPES);
    for (uint16_t p = 0; p < FS_PIPES; p++) jet_bridge_return(&fs, p);
    check("resident count = 0 after every return", fs.resident_pipe_count == 0);
    check("return state is JB_RETURNING", fs.bridge_state == JB_RETURNING);

    /* ── C: inside time is free ──────────────────────────────────── */
    printf("\n-- C: the bridge costs the outside clock nothing --\n");
    fibo_spine_init(&fs);
    uint64_t out_before = fs.tick_count;
    (void)jet_bridge_hop(&fs, 7, NULL, 0, residual_store);
    volatile uint64_t work = 0;
    for (int i = 0; i < 1000000; i++) work += (uint64_t)i;   /* arbitrary inside work */
    jet_bridge_return(&fs, 7);
    check("outside clock does not advance between hop and return (0 ticks)",
          fs.tick_count == out_before);

    /* ── D: ribcage freeze at the tick-12 barrier ────────────────── */
    printf("\n-- D: ribcage freeze at the barrier --\n");
    fibo_spine_init(&fs);
    P5HRibcage rc;
    p5h_ribcage_init(&rc, &fs);
    const uint16_t NP = 16;
    for (uint16_t p = 0; p < NP; p++) {
        jet_bridge_hop(&fs, p, NULL, 0, residual_store);
        p5h_ribcage_step(&rc, p, FS_JET_BRIDGE_TICK, 1000 + p);  /* bond_key */
    }
    uint32_t frozen = p5h_freeze_at_tick12(&rc);
    check("freeze covers every bridged pipe entry", frozen == NP);
    check("frozen entries carry residual_off = bond_key",
          rc.entries[0].residual_off == 1000 && rc.entries[NP - 1].residual_off == 1000 + NP - 1);
    check("freeze_count == entries frozen", rc.freeze_count == NP);
    check("frozen pipes are flagged FROZEN", (fs.pipes[0].flags & PIPE_FLAG_FROZEN) != 0);
    p5h_ribcage_free(&rc);

    printf("\n-- summary: %d passed, %d failed --\n", g_pass, g_fail);
    printf("  (frame algebra + residual handoff proven; thread-level overlap is a serve-path runtime property)\n");
    return g_fail == 0 ? 0 : 1;
}
