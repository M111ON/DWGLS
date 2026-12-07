/* test_saturn_link.c — reconnect/resync over loopback, host tables only (no GPU)
 * Build: gcc -O2 -Icore tests\test_saturn_link.c -lws2_32 -o build\test_saturn_link.exe
 * Cases: sender drop · receiver restart (table lost) · receiver gone (DOWN, no blocking) · revive
 */
#include "saturn_link.h"

static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

#define PORT 47311
static uint32_t T[(size_t)ST_N * SR_W];     /* sender table   */
static uint32_t R[(size_t)ST_N * SR_W];     /* receiver table */

static int64_t rx_apply(void *ctx, uint64_t seed, const StRange *r, uint32_t nr) {
    (void)ctx; return (int64_t)sr_apply(R, ST_N, seed, r, nr, NULL);
}

typedef struct { volatile int stop; SlRxStats st; HANDLE th; } Rx;
static DWORD WINAPI rx_main(LPVOID p) {
    Rx *x = (Rx *)p; sl_serve(PORT, SR_W * 4, rx_apply, NULL, &x->stop, &x->st); return 0;
}
static void rx_start(Rx *x) { x->stop = 0; x->th = CreateThread(NULL, 0, rx_main, x, 0, NULL); }
static void rx_stop(Rx *x)  { x->stop = 1; WaitForSingleObject(x->th, 5000); CloseHandle(x->th); }

/* mutate own table, then ship the same (seed, ranges) */
static int mutate(SlTx *l, uint64_t seed, uint32_t start, uint32_t len) {
    StRange r = { start, len };
    sr_apply(T, ST_N, seed, &r, 1, NULL);
    return sl_patch(l, seed, &r, 1);
}
static int same(void) { return memcmp(T, R, sizeof T) == 0; }

int main(void) {
    Rx rx = {0}; SlTx tx;
    rx_start(&rx);
    sl_tx_init(&tx, "127.0.0.1", PORT, SR_W * 4);
    tx.timeout_ms = 1000; tx.max_tries = 6; tx.backoff_ms = 20; tx.backoff_max_ms = 200;

    /* 1 initial sync = ordinary patch of everything */
    CHECK(mutate(&tx, 1001, 0, ST_N) == SL_OK && same());
    /* 2 normal incremental patches */
    CHECK(mutate(&tx, 1002, 10, 50) == SL_OK && mutate(&tx, 1003, 400, 100) == SL_OK && same());
    CHECK(tx.n_conn == 1 && tx.n_patch >= 2);

    /* 3 sender-side drop: next patch reconnects + resyncs */
    sl_drop(&tx);
    CHECK(mutate(&tx, 1004, 100, 30) == SL_OK && same() && tx.n_conn == 2);

    /* 4 receiver restart loses its table; resync rebuilds EVERYTHING from the seed map */
    rx_stop(&rx); memset(R, 0, sizeof R); rx_start(&rx);
    CHECK(mutate(&tx, 1005, 200, 10) == SL_OK);
    CHECK(same() && tx.n_conn == 3 && !tx.down);

    /* 5 receiver gone: bounded retries -> DOWN, later calls return at once */
    rx_stop(&rx); memset(R, 0, sizeof R);
    DWORD t0 = GetTickCount();
    CHECK(mutate(&tx, 1006, 5, 5) == SL_E_DOWN && tx.down && tx.n_fail == 1);
    DWORD dt = GetTickCount() - t0;
    t0 = GetTickCount();
    CHECK(mutate(&tx, 1007, 6, 5) == SL_E_DOWN);
    CHECK(GetTickCount() - t0 < 50);                    /* no blocking while down */
    printf("down detected in %lu ms\n", (unsigned long)dt);

    /* 6 receiver back (empty table): revive resyncs everything incl. the patches made while down */
    rx_start(&rx);
    CHECK(sl_revive(&tx) == SL_OK && !tx.down && same());

    /* 7 setup mismatch is fatal, not retried */
    SlTx bad; sl_tx_init(&bad, "127.0.0.1", PORT, 4096);
    bad.timeout_ms = 1000;
    CHECK(sl_ensure(&bad) == SL_E_REJECT && bad.down);

    sl_close(&tx); rx_stop(&rx);
    printf("rx sessions=%lu patches=%lu bad=%lu\n", (unsigned long)rx.st.sessions,
           (unsigned long)rx.st.patches, (unsigned long)rx.st.bad);
    printf(fails ? "saturn_link: %d FAILED\n" : "saturn_link: all OK\n", fails);
    return fails != 0;
}
