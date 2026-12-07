/* saturn_policy_bench.c — cost/benefit of SaPolicy auto-sync on a real GPU
 * Workload: W slot writes (80% into a hot 10% of the window, 20% uniform), tick after every write.
 * Per config: write rate, #syncs, bytes synced, avg sync time, tick overhead when nothing is due,
 * and max dirty slots seen (= data not yet mirrored to DRAM: the exposure a fault would cost).
 * Build: gcc -O2 -Icore -II:\cuda_temp\include bench\saturn_policy_bench.c -LI:\cuda_temp\lib\x64 -lcudart -lm -o build\saturn_policy_bench.exe
 * Run:   saturn_policy_bench.exe [dev=1] [slot_bytes=4096] [writes=20000]
 */
#include "saturn_policy.h"

static double us(void) {
    LARGE_INTEGER f, c; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&c);
    return (double)c.QuadPart * 1e6 / (double)f.QuadPart;
}
static uint32_t rs = 2463534242u;
static uint32_t rnd(void) { rs ^= rs << 13; rs ^= rs >> 17; rs ^= rs << 5; return rs; }

typedef struct { const char *name; uint32_t dmax, ms; int snap_every; } Cfg;

int main(int argc, char **argv) {
    int dev = argc > 1 ? atoi(argv[1]) : 1;
    size_t S = argc > 2 ? (size_t)atoll(argv[2]) : 4096;
    int W = argc > 3 ? atoi(argv[3]) : 20000;
    SaAssist a; SaPolicy p;
    if (sa_init(&a, dev, (size_t)ST_N * S, S, (size_t)ST_N * S) != SA_OK || a.n_slots < ST_N) { printf("init failed\n"); return 1; }
    uint8_t *buf = (uint8_t *)malloc(S); memset(buf, 0x5A, S);

    Cfg cfg[] = {
        { "no sync (baseline)",      0,   0,   0 },
        { "full snapshot /2000 w",   0,   0, 2000 },
        { "dirty>=16",              16,   0,   0 },
        { "dirty>=128",            128,   0,   0 },
        { "dirty>=512",            512,   0,   0 },
        { "timer 10 ms",             0,  10,   0 },
        { "timer 100 ms",            0, 100,   0 },
        { "dirty>=128 | 100 ms",   128, 100,   0 },
        { "DEFAULT 512 | 100 ms", SP_DEF_DIRTY, SP_DEF_MS, 0 },
    };
    printf("dev%d slot %zu B window %u slots (%.1f MB) writes %d\n", dev, S, ST_N, ST_N * S / 1048576.0, W);
    printf("%-22s %9s %7s %9s %10s %10s %8s\n", "config", "writes/s", "syncs", "MB sync", "avg sync", "tick idle", "max dirty");

    for (unsigned c = 0; c < sizeof cfg / sizeof cfg[0]; c++) {
        sa_snapshot(&a);                                       /* clean start: dirty = 0 */
        sp_init(&p, &a, cfg[c].dmax, cfg[c].ms);
        double t_all = us(), t_sync = 0, t_idle = 0; uint64_t n_idle = 0, n_snap = 0, bytes_snap = 0;
        uint32_t maxd = 0;
        for (int i = 0; i < W; i++) {
            uint32_t r = rnd(), slot = (r % 10 < 8) ? (rnd() % (ST_N / 10)) : (rnd() % ST_N);
            if (sa_slot_write(&a, slot, 0, buf, S) != SA_OK) { printf("write failed\n"); return 1; }
            uint32_t d = sp_dirty_count(&a); if (d > maxd) maxd = d;
            if (cfg[c].snap_every) {
                if ((i + 1) % cfg[c].snap_every == 0) {
                    double t = us(); sa_snapshot(&a); t_sync += us() - t; n_snap++; bytes_snap += (uint64_t)ST_N * S;
                }
            } else if (cfg[c].dmax || cfg[c].ms) {
                double t = us(); int rc = sp_tick(&p); double dt = us() - t;
                if (rc == SP_SYNCED) t_sync += dt; else if (rc == SP_OK) { t_idle += dt; n_idle++; }
                else { printf("policy fault rc=%d\n", rc); return 1; }
            }
        }
        double wall = (us() - t_all) / 1e6;
        uint64_t ns = p.n_sync + n_snap, by = p.bytes_total + bytes_snap;
        char avg[24] = "-", idle[24] = "-";
        if (ns) snprintf(avg, sizeof avg, "%.3f ms", t_sync / 1000.0 / (double)ns);
        if (n_idle) snprintf(idle, sizeof idle, "%.2f us", t_idle / (double)n_idle);
        printf("%-22s %9.0f %7lu %9.1f %10s %10s %8u\n", cfg[c].name, W / wall, (unsigned long)ns,
               by / 1048576.0, avg, idle, maxd);
    }
    free(buf); sa_free(&a);
    return 0;
}
