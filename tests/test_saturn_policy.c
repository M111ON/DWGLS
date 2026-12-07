/* test_saturn_policy.c — auto sync policy: threshold, timer, fault, recover report
 * Build: gcc -O2 -Icore -II:\cuda_temp\include tests\test_saturn_policy.c \
 *        -LI:\cuda_temp\lib\x64 -lcudart -lm -o build\test_saturn_policy.exe
 * Run:   test_saturn_policy.exe [dev=1]
 */
#include "saturn_policy.h"

static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

static int cb_hits;
static void on_fault(void *ctx, int rc) { (void)ctx; (void)rc; cb_hits++; }

static void sleep_ms(unsigned ms) {
#ifdef _WIN32
    Sleep(ms);
#else
    struct timespec t = { ms / 1000, (long)(ms % 1000) * 1000000L }; nanosleep(&t, NULL);
#endif
}

int main(int argc, char **argv) {
    int dev = argc > 1 ? atoi(argv[1]) : 1;
    enum { SLOT = 4096, WIN = 16, TOTAL = 128 };
    SaAssist a; SaPolicy p; uint8_t buf[SLOT]; char nm[16];
    memset(buf, 0xAB, sizeof buf);

    CHECK(sa_init(&a, dev, (size_t)TOTAL * SLOT, SLOT, (size_t)WIN * SLOT) == SA_OK);
    CHECK(sp_init(&p, &a, 4, 50) == SA_OK);
    p.cb = on_fault;

    /* threshold: 3 dirty -> nothing; 4th -> sync */
    for (uint32_t i = 0; i < 3; i++) CHECK(sa_slot_write(&a, i, 0, buf, SLOT) == SA_OK);
    CHECK(sp_tick(&p) == SP_OK && p.n_sync == 0);
    CHECK(sa_slot_write(&a, 3, 0, buf, SLOT) == SA_OK);
    CHECK(sp_tick(&p) == SP_SYNCED && p.n_sync == 1 && sp_dirty_count(&a) == 0);
    CHECK(p.bytes_total == 4u * SLOT);

    /* timer: 1 dirty -> not due; after interval -> sync */
    CHECK(sa_slot_write(&a, 5, 0, buf, SLOT) == SA_OK);
    CHECK(sp_tick(&p) == SP_OK);
    sleep_ms(70);
    CHECK(sp_tick(&p) == SP_SYNCED && p.n_sync == 2);

    /* recover report: fill window+3 carry, sync, dirty 1 window slot, fault */
    for (uint32_t i = 0; i < WIN + 3; i++) {
        snprintf(nm, sizeof nm, "k%u", i);
        CHECK(sa_put(&a, nm, buf, SLOT) == SA_OK);
    }
    CHECK(sp_sync(&p) == SP_SYNCED);
    CHECK(sa_put(&a, "k0", buf, SLOT) == SA_OK);          /* rewrite in window -> dirty 1 */
    a.faulted = 1;                                        /* simulate CUDA fault */
    CHECK(sp_tick(&p) == SP_FAULTED && cb_hits == 1 && p.fault_rc == SA_ERR_CUDA);
    CHECK(sp_tick(&p) == SP_FAULTED);                     /* stays loud until recovered */

    SpRecover r;
    CHECK(sp_recover(&p, &r) == SA_OK);
    CHECK(r.carry_dropped == 3 && r.dirty_lost == 1 && r.rc == SA_OK);
    CHECK(!a.faulted && p.fault_rc == 0 && sa_verify(&a) == 0);
    CHECK(sa_get(&a, "k0", buf, SLOT) == SLOT);           /* window entry restored */
    CHECK(sa_get(&a, "k17", buf, SLOT) == SA_ERR_MISS);   /* carry entry gone */

    sa_free(&a);
    printf(fails ? "saturn_policy: %d FAILED\n" : "saturn_policy: all OK\n", fails);
    return fails != 0;
}
