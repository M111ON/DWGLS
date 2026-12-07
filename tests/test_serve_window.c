/* test_serve_window.c - window algebra over the demand pager (E1)
 *
 * A windowed field context is (pinned capo index cube, phase offset k):
 *     logical = k + cell          (cell = linear byte/cell index in the tensor)
 *     capo    = logical / 20736 ; local = logical % 20736
 *     slot    = (local * 37) % 20736     (the unchanged per-capo shape)
 *
 * Oracle is INDEPENDENT of the resolver: a synthetic field is defined by a
 * pure function F(logical_byte), and the capo bytes are built by the INVERSE
 * stride map (local = slot * 16813 mod 20736). Any window at any k must read
 * F back exactly; a wrong stride direction, a wrong capo split or an off-by-one
 * in the offset cannot pass.
 *
 * T1 k=0 reads F                      T4 invert window algebra + bounds
 * T2 k=one capo reads F shifted       T5 slide refused while a region is live
 * T3 two contexts interleaved         T6 past-the-end is a loud error, not zeros
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "../core/tess_resolver.h"
#include "../core/breathe_commit.h"

#define CAPO  ((uint64_t)TESS_TOTAL_SLOTS)   /* 20736 */
#define NCAPS 3u
#define LIMIT (CAPO * NCAPS)
#define CELL  34u
#define CINV  ((uint32_t)TESS_STRIDE_INV)    /* 16813 */

static int g_pass = 0, g_fail = 0;
#define CHECK(cond, msg) do { \
    if (cond) { g_pass++; printf("  PASS  %s\n", msg); } \
    else      { g_fail++; printf("  FAIL  %s\n", msg); } \
} while (0)

static uint8_t g_capo[NCAPS][CAPO * CELL];

/* The content of the field, as a pure function of the logical byte index. */
static uint8_t F(uint64_t x) {
    x += 0x9E3779B97F4A7C15ull;
    x ^= x >> 30; x *= 0xBF58476D1CE4E5B9ull;
    x ^= x >> 27; x *= 0x94D049BB133111EBull;
    x ^= x >> 31;
    return (uint8_t)x;
}

static void build_field(void) {
    for (uint32_t c = 0; c < NCAPS; c++)
        for (uint32_t slot = 0; slot < CAPO; slot++) {
            uint32_t local = (uint32_t)(((uint64_t)slot * CINV) % CAPO);
            for (uint32_t j = 0; j < CELL; j++)
                g_capo[c][(uint64_t)slot * CELL + j] =
                    F(((uint64_t)c * CAPO + local) * CELL + j);
        }
}

/* ── windowed context ─────────────────────────────────────────── */
typedef struct {
    TessMultiCubeView mc;   /* pinned index cube */
    uint64_t k;             /* phase offset on the unbounded timeline */
    uint64_t limit;         /* field length in cells */
    uint64_t errors;        /* out-of-range cells served */
    int      live;          /* a region is handed out; sliding is refused */
} ServeWindow;

typedef struct { ServeWindow *w; } WinFill;

static void fill_window(void *ctx, void *page, size_t off, size_t len) {
    ServeWindow *w = ((WinFill *)ctx)->w;
    uint8_t *dst = (uint8_t *)page;
    size_t done = 0;
    while (done < len) {
        size_t byte = off + done;
        uint64_t cell = byte / CELL;
        uint32_t within = (uint32_t)(byte % CELL);
        size_t n = CELL - within;
        if (n > len - done) n = len - done;
        uint64_t logical = w->k + cell;
        const uint8_t *p = (logical < w->limit) ? tess_resolve_multi(&w->mc, logical) : NULL;
        if (p) memcpy(dst + done, p + within, n);
        else { memset(dst + done, 0, n); w->errors++; }
        done += n;
    }
}

/* logical position -> cell inside the window, or -1 when outside [k, k+CAPO) */
static int sw_invert(const ServeWindow *w, uint64_t logical, uint64_t *cell_out) {
    if (logical < w->k || logical - w->k >= CAPO) return -1;
    if (cell_out) *cell_out = logical - w->k;
    return 0;
}

/* one access point at a time: refuse to slide under a live region */
static int sw_slide(ServeWindow *w, uint64_t new_k) {
    if (w->live) return -1;
    w->k = new_k;
    return 0;
}

static void win_init(ServeWindow *w) {
    memset(w, 0, sizeof(*w));
    w->mc.n_caps = NCAPS;
    w->mc.cell_size = CELL;
    w->mc.total_cells = LIMIT;
    w->mc.caps = (TessCubeView *)calloc(NCAPS, sizeof(TessCubeView));
    for (uint32_t c = 0; c < NCAPS; c++) {
        w->mc.caps[c].base = g_capo[c];
        w->mc.caps[c].cell_size = CELL;
        w->mc.caps[c].n_cells = (uint32_t)CAPO;
        w->mc.caps[c].capo_id = c;
    }
    w->limit = LIMIT;
}

int main(void) {
    build_field();
    breathe_register();
    ServeWindow w;
    win_init(&w);

    /* T1 - k = 0 */
    uint64_t n1 = CAPO + 12345;
    WinFill f1 = { &w };
    uint8_t *r1 = (uint8_t *)breathe_reserve_fill((size_t)(n1 * CELL), fill_window, &f1);
    w.live = 1;
    int ok1 = r1 != NULL;
    for (uint64_t i = 0; ok1 && i < n1 * CELL; i++) if (r1[i] != F(i)) { ok1 = 0; break; }
    CHECK(ok1, "T1 k=0 window read == F over a capo boundary");

    /* T2 - k = one capo */
    ServeWindow w2;
    win_init(&w2);
    w2.k = CAPO;
    WinFill f2 = { &w2 };
    uint64_t n2 = CAPO - 777;   /* stays inside the field */
    uint8_t *r2 = (uint8_t *)breathe_reserve_fill((size_t)(n2 * CELL), fill_window, &f2);
    w2.live = 1;
    int ok2 = r2 != NULL;
    for (uint64_t i = 0; ok2 && i < n2 * CELL; i++) if (r2[i] != F(CAPO * CELL + i)) { ok2 = 0; break; }
    CHECK(ok2, "T2 k=one capo reads F shifted by exactly 20736 cells");

    /* T3 - interleave both contexts */
    int ok3 = 1;
    for (uint64_t off = 0; off + 4096 <= n2 * CELL; off += 4096) {
        for (uint64_t j = 0; j < 4096; j++) {
            if (r1[off + j] != F(off + j)) { ok3 = 0; break; }
            if (r2[off + j] != F(CAPO * CELL + off + j)) { ok3 = 0; break; }
        }
        if (!ok3) break;
    }
    CHECK(ok3, "T3 two contexts with different k do not interfere");

    /* T4 - invert algebra and bounds */
    uint64_t cell = 99;
    CHECK(sw_invert(&w2, CAPO - 1, &cell) == -1, "T4a pre-window rejected");
    CHECK(sw_invert(&w2, CAPO, &cell) == 0 && cell == 0, "T4b window start inverts to 0");
    CHECK(sw_invert(&w2, CAPO + CAPO - 1, &cell) == 0 && cell == CAPO - 1, "T4c window end inverts");
    CHECK(sw_invert(&w2, CAPO + CAPO, &cell) == -1, "T4d past-window rejected");

    /* T5 - slide refused while live, allowed after release */
    CHECK(sw_slide(&w2, 0) == -1, "T5a slide refused while a region is live");
    w2.live = 0;
    CHECK(sw_slide(&w2, 0) == 0 && w2.k == 0, "T5b slide allowed after release");

    /* T6 - past the end is a loud error, never silent zeros */
    ServeWindow w3;
    win_init(&w3);
    w3.k = LIMIT - CAPO / 2;
    WinFill f3 = { &w3 };
    uint8_t *r3 = (uint8_t *)breathe_reserve_fill((size_t)(CAPO * CELL), fill_window, &f3);
    w3.live = 1;
    int ok6 = r3 != NULL;
    if (ok6) {
        uint64_t bad = 0;
        for (uint64_t i = 0; i < CAPO * CELL; i++) {   /* read all: faults drive the fill */
            uint8_t v = r3[i];
            if (i < (CAPO / 2) * CELL && v != F((LIMIT - CAPO / 2) * CELL + i)) bad++;
        }
        ok6 = (w3.errors > 0 && bad == 0);
    }
    CHECK(ok6, "T6 out-of-range tail counts an error (in-range half still exact)");

    printf("──────────────────────────────\nPASS: %d  FAIL: %d\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
