// saturn_regen_bench.cu — regenerate-on-card vs copy-over-x1, same bytes landing in the same VRAM slots.
// usage: saturn_regen_bench.exe [dev=1]
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <algorithm>
#include <chrono>
#include "../core/saturn_regen.cuh"

static double now_ms() {
    using namespace std::chrono;
    return duration<double, std::milli>(steady_clock::now().time_since_epoch()).count();
}
static double med(std::vector<double> v) { std::sort(v.begin(), v.end()); return v[v.size() / 2]; }

// verify sampled cells: read back from VRAM, compare to CPU generation of the whole cell
static int verify(SaAssist *a, uint64_t seed, uint32_t k, std::vector<uint32_t> &buf) {
    uint32_t nw = (uint32_t)(a->slot_sz / 4), nsamp = k < 24 ? k : 24, ok = 0;
    for (uint32_t s = 0; s < nsamp; s++) {
        uint32_t c = nsamp == 1 ? 0 : (uint32_t)((uint64_t)s * (k - 1) / (nsamp - 1));
        if (sa_slot_read(a, c, 0, buf.data(), a->slot_sz) != SA_OK) return -1;
        int good = 1;
        for (uint32_t i = 0; i < nw && good; i++) if (buf[i] != sr_word(seed, c, i)) good = 0;
        ok += good;
    }
    return (int)ok == (int)nsamp ? (int)nsamp : -(int)(nsamp - ok);
}

int main(int argc, char **argv) {
    int dev = argc > 1 ? atoi(argv[1]) : 1;
    cudaDeviceProp p; if (cudaGetDeviceProperties(&p, dev)) { printf("bad device\n"); return 1; }
    printf("device %d: %s | cell = slot, N=%u | regen = kernel (ids upload + launch + sync) | copy = host->VRAM\n", dev, p.name, ST_N);
    size_t sizes[] = {256, 4096, 65536, 1048576};
    uint32_t ks[] = {1, 16, 277, 2304};
    const size_t COPY_CAP = (size_t)320 << 20;
    printf("%9s %5s %10s | %9s %9s | %10s %9s | %10s %9s | %s\n",
           "cell", "K", "payload", "regen ms", "GB/s", "copy/cell", "MB/s", "copy bulk", "MB/s", "regen speedup vs best copy / verify");
    for (size_t S : sizes) {
        SaAssist a; SaRegen rg;
        if (sa_init(&a, dev, (size_t)ST_N * S, S, 0) != SA_OK || a.n_slots < ST_N) { printf("%9zu  (table %zu MB does not fit, skipped)\n", S, (size_t)ST_N * S >> 20); sa_free(&a); continue; }
        if (sa_regen_init(&rg, &a) != SA_OK) { printf("regen init failed\n"); return 1; }
        std::vector<uint32_t> vb(S / 4);
        for (uint32_t K : ks) {
            size_t bytes = (size_t)K * S;
            StRange r = {0, K};
            uint64_t seed = 0xC0FFEEULL + K;
            sa_regen_ranges(&a, &rg, seed, &r, 1);                    // warmup
            std::vector<double> t;
            for (int i = 0; i < 5; i++) { double t0 = now_ms(); int64_t n = sa_regen_ranges(&a, &rg, seed + i, &r, 1); t.push_back(now_ms() - t0); if (n != (int64_t)K) { printf("regen failed %lld\n", (long long)n); return 1; } }
            double tr = med(t);
            int v = verify(&a, seed + 4, K, vb);                      // last run used seed+4
            char cc[24] = "-", cm[24] = "-", cb[24] = "-", cbm[24] = "-", sp[48] = "copy skipped (size cap)";
            if (bytes <= COPY_CAP) {
                std::vector<uint8_t> host(bytes);
                for (size_t i = 0; i < bytes; i++) host[i] = (uint8_t)(i * 131);
                uint8_t *pin = NULL; bool pinned = cudaHostAlloc((void **)&pin, bytes, cudaHostAllocDefault) == cudaSuccess;
                if (pinned) memcpy(pin, host.data(), bytes); else cudaGetLastError();
                std::vector<double> tc, tb;
                for (int i = 0; i < 3; i++) {
                    double t0 = now_ms();
                    for (uint32_t c = 0; c < K; c++) sa_slot_write(&a, c, 0, host.data() + (size_t)c * S, S);
                    tc.push_back(now_ms() - t0);
                    if (pinned) { cudaSetDevice(dev); t0 = now_ms(); cudaMemcpy(a.d_base, pin, bytes, cudaMemcpyHostToDevice); tb.push_back(now_ms() - t0); }
                }
                double tcm = med(tc), best = tcm;
                snprintf(cc, 24, "%.3f ms", tcm); snprintf(cm, 24, "%.0f", bytes / 1048576.0 / (tcm / 1000));
                if (pinned) { double tbm = med(tb); best = tbm < best ? tbm : best; snprintf(cb, 24, "%.3f ms", tbm); snprintf(cbm, 24, "%.0f", bytes / 1048576.0 / (tbm / 1000)); }
                snprintf(sp, 48, "%.1fx", best / tr);
                if (pinned) cudaFreeHost(pin);
            }
            printf("%9zu %5u %7.2f MB | %9.3f %9.1f | %10s %9s | %10s %9s | %s / verify %s\n",
                   S, K, bytes / 1048576.0, tr, bytes / 1e9 / (tr / 1000), cc, cm, cb, cbm, sp, v > 0 ? "ok" : "FAIL");
        }
        sa_regen_free(&rg); sa_free(&a);
    }
    return 0;
}
