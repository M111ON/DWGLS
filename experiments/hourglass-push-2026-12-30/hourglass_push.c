/* hourglass_push.c — hourglass/funnel push principle probe (2026-12-30).
 *
 * Principle (owner): a ladder window pushed past its top does not lose the
 * overflowed point — it reappears on the other face of a two-sided axis
 * (DRAM <-> VRAM pair). The push is reversible even when pushed negative
 * (Minkowski-like: crossing the boundary flips face, never destroys).
 *
 * Model: signed axis coordinate over one field of N=20736 slots, folded
 * into a period-2N triangle wave. v in [0,N)   = face A (DRAM side)
 * v in [N,2N) = face B (VRAM side), mirrored positions.
 * push(i,p) = fold(i + p mod 2N); unpush = fold(i - p mod 2N).
 * Ladders: 1<4<16<64 (x4), 4<12<48<144 (x3, the 12-push), 4<16<48<192 (x4,x3,x4).
 * Gear binding: core/infra/gear_lock.h counters (CPU world 128, GPU world 162,
 * product 20736, shared cycle 144).
 *
 * Build: gcc -O2 -Wall -Icore hourglass_push.c -o hourglass_push.exe
 * Exit 0 = all checks pass.
 */
#include <stdio.h>
#include <stdint.h>
#include "infra/gear_lock.h"

#define N 20736

static int fails = 0;
#define CHECK(cond, ...) do { if (!(cond)) { fails++; printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); } } while (0)

/* fold a period-2N walk coordinate into (face, pos); face 0 = A, 1 = B */
static void fold(int64_t v, int *face, int *pos) {
    int64_t m = ((v % (2 * N)) + 2 * N) % (2 * N);
    if (m < N) { *face = 0; *pos = (int)m; }
    else       { *face = 1; *pos = (int)(2 * N - 1 - m); }
}
static int64_t push(int64_t v, int64_t p) { return v + p; } /* fold happens on read */

/* ladder products */
static int ladder_ok(const int *lv, int n, int top) {
    int prod = lv[0];
    for (int i = 1; i < n; i++) { if (lv[i] % prod) return 0; prod = lv[i]; }
    return prod == top;
}

int main(void) {
    /* --- 1. ladders --- */
    static const int L4[]  = {1, 4, 16, 64};
    static const int L12[] = {4, 12, 48, 144};
    static const int LM[]  = {4, 16, 48, 192};
    printf("ladders: 1<4<16<64 ok=%d | 4<12<48<144 ok=%d | 4<16<48<192 ok=%d\n",
           ladder_ok(L4, 4, 64), ladder_ok(L12, 4, 144), ladder_ok(LM, 4, 192));
    CHECK(ladder_ok(L4, 4, 64) && ladder_ok(L12, 4, 144) && ladder_ok(LM, 4, 192), "ladder");
    CHECK(12 * 12 == 144 && 144u * 144u == (unsigned)N, "12x12=144, 144^2=20736");

    /* --- 2. overpush: window at top pushed past end reappears on other face --- */
    int f, p;
    fold(push(20730, 100), &f, &p); /* 20730 + 100 crosses N: face B, mirrored pos */
    printf("overpush: pos 20730 +100 -> face %c pos %d (expected B, 20641 mirrored)\n",
           f ? 'B' : 'A', p);
    CHECK(f == 1 && p == 20641, "overpush face/pos");
    fold(push(20730, 20736), &f, &p); /* full field push: other face, mirrored pos N-1-i */
    printf("full push: pos 20730 +20736 -> face %c pos %d (expected B, 5 mirrored)\n",
           f ? 'B' : 'A', p);
    CHECK(f == 1 && p == 5, "full-period push");

    /* --- 3. negative push (Minkowski side): wraps to other face, reversible --- */
    fold(push(5, -100), &f, &p);
    printf("negative: pos 5 -100 -> face %c pos %d (expected B, 94)\n", f ? 'B' : 'A', p);
    CHECK(f == 1 && p == 94, "negative push");
    fold(push(5 + -100, 100), &f, &p);
    CHECK(f == 0 && p == 5, "negative push undone");

    /* --- 4. full sweep roundtrip: every slot, positive + negative pushes --- */
    static const int64_t pushes[] = {-100000, -20737, -144, -1, 0, 1, 144, 20735, 20736, 100000};
    int64_t checked = 0;
    for (unsigned pi = 0; pi < sizeof(pushes) / sizeof(pushes[0]); pi++) {
        int64_t pp = pushes[pi];
        for (int i = 0; i < N; i++) {
            int f1, p1, f2, p2;
            fold(push(i, pp), &f1, &p1);
            /* reconstruct axis coordinate of the pushed point, then unpush */
            int64_t v1 = f1 ? (2 * N - 1 - p1) : p1;
            fold(push(v1, -pp), &f2, &p2);
            if (!(f2 == 0 && p2 == i)) { fails++; printf("FAIL roundtrip i=%d p=%lld -> face %d pos %d\n", i, (long long)pp, f2, p2); break; }
            checked++;
        }
    }
    printf("roundtrip sweep: %lld (slot,push) pairs, all reversible incl. negative\n", (long long)checked);

    /* --- 5. gear_lock two-sided binding: 128 CPU ops = 1 world, 162 GPU ops = 1 world --- */
    GearLock g = {0};
    for (int i = 0; i < 128; i++) gear_cpu_tick(&g);
    gear_gpu_tick(&g, 162);
    printf("gear_lock: cpu_worlds=%u gpu_worlds=%u cpu_world=%u gpu_world=%u product=%u cycle=%u\n",
           g.cpu_worlds, g.gpu_worlds, GEAR_CPU_WORLD, GEAR_GPU_WORLD, GEAR_GEO_FULL, GEAR_C144_CYCLE);
    CHECK(g.cpu_worlds == 1 && g.gpu_worlds == 1, "gear worlds");
    CHECK(GEAR_GEO_FULL == 20736u && GEAR_GEO_FULL % GEAR_C144_CYCLE == 0, "gear product/cycle");

    printf("%s: %d failures\n", fails ? "FAIL" : "PASS", fails);
    return fails ? 1 : 0;
}
