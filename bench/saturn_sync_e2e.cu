// saturn_sync_e2e.cu - GPU0 (sender) -> GPU1 (receiver): handshake, range patch, regenerate on receiver.
// Sender and receiver each own a full table (N cells of S bytes) in their own VRAM. Sender mutates some cells
// (regenerates them with a new seed) and tracks dirty addresses; only {hello, seed, ranges} goes to the receiver,
// which regenerates those ranges on ITS card. Correctness = full-table per-cell hash compare (device side).
// Alternative timed for comparison: cudaMemcpyPeer of the same dirty ranges (driver stages via host here).
// usage: saturn_sync_e2e.exe [src=0] [dst=1]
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

__global__ void cell_hash(const uint8_t *base, size_t S, unsigned long long *H) {
    uint32_t c = blockIdx.x;
    const uint32_t *w = (const uint32_t *)(base + (size_t)c * S);
    unsigned long long h = 0;
    for (size_t i = threadIdx.x; i < S / 4; i += blockDim.x) h ^= sr_mix(((unsigned long long)w[i] << 32) ^ i);
    __shared__ unsigned long long sh;
    if (!threadIdx.x) sh = 0;
    __syncthreads(); atomicXor(&sh, h); __syncthreads();
    if (!threadIdx.x) H[c] = sh;
}
static bool table_hash(SaAssist *a, std::vector<unsigned long long> &out) {
    int prev; cudaGetDevice(&prev); cudaSetDevice(a->dev);
    unsigned long long *d; out.resize(ST_N);
    bool ok = cudaMalloc((void **)&d, ST_N * 8) == cudaSuccess;
    if (ok) { cell_hash<<<ST_N, 256>>>(a->d_base, a->slot_sz, d); ok = cudaDeviceSynchronize() == cudaSuccess && cudaMemcpy(out.data(), d, ST_N * 8, cudaMemcpyDeviceToHost) == cudaSuccess; cudaFree(d); }
    cudaSetDevice(prev); return ok;
}
static uint32_t diff(const std::vector<unsigned long long> &x, const std::vector<unsigned long long> &y) {
    uint32_t n = 0; for (uint32_t i = 0; i < ST_N; i++) n += x[i] != y[i]; return n;
}
static uint64_t rs = 99;
static uint32_t rnd() { rs = sr_mix(rs); return (uint32_t)(rs >> 32); }

int main(int argc, char **argv) {
    int src = argc > 1 ? atoi(argv[1]) : 0, dst = argc > 2 ? atoi(argv[2]) : 1;
    printf("sender dev%d -> receiver dev%d | N=%u\n", src, dst, ST_N);
    size_t sizes[] = {4096, 65536, 1048576};
    uint32_t ks[] = {16, 277, 1152};
    for (size_t S : sizes) {
        SaAssist A, B; SaRegen RA, RB;
        if (sa_init(&A, src, (size_t)ST_N * S, S, 0) != SA_OK || A.n_slots < ST_N || sa_init(&B, dst, (size_t)ST_N * S, S, 0) != SA_OK || B.n_slots < ST_N) {
            printf("\ncell %zu: table %zu MB does not fit on both cards, skipped\n", S, (size_t)ST_N * S >> 20); sa_free(&A); sa_free(&B); continue; }
        sa_regen_init(&RA, &A); sa_regen_init(&RB, &B);
        printf("\ncell %zu B (table %zu MB per card)\n", S, (size_t)ST_N * S >> 20);

        // handshake: each side builds a hello, each checks the other's
        SrHello ha, hb; sr_hello_make(&ha, ST_N); sr_hello_make(&hb, ST_N);
        printf("  handshake: sender accepts receiver %d, receiver accepts sender %d (0 = ok)\n", sr_hello_check(&hb, ST_N), sr_hello_check(&ha, ST_N));

        // both sides build the initial table independently, from the same seed, each on its own card
        StRange all = {0, ST_N}; uint64_t s0 = 1000 + S;
        double t0 = now_ms(); sa_regen_ranges(&A, &RA, s0, &all, 1); sa_regen_ranges(&B, &RB, s0, &all, 1);
        std::vector<unsigned long long> ha_, hb_; table_hash(&A, ha_); table_hash(&B, hb_);
        printf("  initial: both tables regenerated independently in %.1f ms, differing cells %u / %u\n", now_ms() - t0, diff(ha_, hb_), ST_N);

        printf("  %6s %7s %6s %9s | %9s %9s | %11s | %s\n", "dirty", "ranges", "wire B", "payload", "apply ms", "peer ms", "peer/apply", "full-table check");
        for (uint32_t K : ks) {
            // sender mutates K distinct cells: scattered, plus one contiguous block of ~K/4
            StDirty d; st_dirty_init(&d, ST_N);
            uint32_t blk = K / 4, bs = rnd() % (ST_N - blk);
            for (uint32_t a = bs; a < bs + blk; a++) st_mark(&d, a);
            while (d.count < K) st_mark(&d, rnd() % ST_N);
            static StRange rg[ST_N], rr[ST_N]; static uint8_t wire[SR_HDR_BYTES + ST_N * 8];
            uint32_t nr = st_ranges(&d, rg, ST_N);
            uint64_t s1 = s0 + 1 + K;
            sa_regen_ranges(&A, &RA, s1, rg, nr);                              // sender's own mutation
            int wl = sr_patch_encode(wire, sizeof wire, ST_N, s1, rg, nr);
            uint64_t sd; uint32_t nr2;
            std::vector<double> ta;
            int rc = sr_patch_decode(wire, (uint32_t)wl, ST_N, &sd, rr, ST_N, &nr2);
            if (rc != SR_OK) { printf("decode failed %d\n", rc); return 1; }
            for (int i = 0; i < 5; i++) { double t1 = now_ms(); sa_regen_ranges(&B, &RB, sd, rr, nr2); ta.push_back(now_ms() - t1); }
            table_hash(&A, ha_); table_hash(&B, hb_);
            uint32_t bad = diff(ha_, hb_);

            // alternative: copy the same dirty ranges A -> B with cudaMemcpyPeer
            std::vector<double> tp;
            for (int i = 0; i < 3; i++) {
                double t1 = now_ms();
                for (uint32_t j = 0; j < nr; j++) { size_t off = (size_t)rg[j].start * S; cudaMemcpyPeer(B.d_base + off, dst, A.d_base + off, src, (size_t)rg[j].len * S); }
                cudaSetDevice(src); cudaDeviceSynchronize(); cudaSetDevice(dst); cudaDeviceSynchronize();
                tp.push_back(now_ms() - t1);
            }
            table_hash(&B, hb_);
            uint32_t bad2 = diff(ha_, hb_);
            double mp = med(tp), ma = med(ta);
            printf("  %6u %7u %6d %6.1f MB | %9.3f %9.1f | %10.0fx | after apply: %u bad, after peer copy: %u bad\n",
                   K, nr, wl, (double)K * S / 1048576.0, ma, mp, mp / ma, bad, bad2);
        }

        // negative control: receiver applies the patch with a WRONG seed -> must be detected by the compare
        { StDirty d; st_dirty_init(&d, ST_N); for (int i = 0; i < 50; i++) st_mark(&d, rnd() % ST_N);
          static StRange rg[ST_N]; uint32_t nr = st_ranges(&d, rg, ST_N); uint64_t s1 = s0 + 7777;
          sa_regen_ranges(&A, &RA, s1, rg, nr); sa_regen_ranges(&B, &RB, s1 + 1, rg, nr);
          table_hash(&A, ha_); table_hash(&B, hb_);
          printf("  negative control (wrong seed on receiver): %u differing cells found, expected %u -> %s\n", diff(ha_, hb_), d.count, diff(ha_, hb_) == d.count ? "detected" : "UNEXPECTED"); }
        sa_regen_free(&RA); sa_regen_free(&RB); sa_free(&A); sa_free(&B);
    }
    return 0;
}
