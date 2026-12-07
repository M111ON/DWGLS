// saturn_vec_bench.cu — correctness + persistence + latency of resident-vector top-k (roadmap 1+2)
//   1. N=30000 random vectors via sv_add (log) -> GPU top-10 vs CPU reference
//   2. free, wipe VRAM, torn tail appended, reload from log -> identical results; append after reload
//   3. synthetic unit vectors straight into VRAM at growing N: exact-vector query must rank 1st; latency + GB/s
// usage: saturn_vec_bench.bat [dev=1]
#include <vector>
#include <chrono>
#include <algorithm>
#include "../core/saturn_topk.cuh"

static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)
static double now_ms() { using namespace std::chrono; return duration<double, std::milli>(steady_clock::now().time_since_epoch()).count(); }
static uint64_t rs = 12345;
static float frand() { rs = sr_mix(rs); return (float)(int32_t)(rs >> 32) / 2147483648.0f; }

// CPU reference over the stored (normalised, fp16-rounded) vectors
static void cpu_topk(const std::vector<__half> &ref, uint32_t n, uint32_t dim, const float *q, uint32_t k, std::vector<std::pair<float, uint32_t>> &out) {
    double s = 0; for (uint32_t i = 0; i < dim; i++) s += (double)q[i] * q[i];
    float inv = (float)(1.0 / sqrt(s));
    std::vector<std::pair<float, uint32_t>> sc(n);
    for (uint32_t v = 0; v < n; v++) {
        float d = 0; for (uint32_t i = 0; i < dim; i++) d += q[i] * inv * __half2float(ref[(size_t)v * dim + i]);
        sc[v] = { d, v };
    }
    std::partial_sort(sc.begin(), sc.begin() + k, sc.end(), [](auto &a, auto &b) { return a.first > b.first; });
    out.assign(sc.begin(), sc.begin() + k);
}

int main(int argc, char **argv) {
    int dev = argc > 1 ? atoi(argv[1]) : 1;
    const uint32_t D = 768, K = 10;
    SaAssist A; SaVec V;
    if (sa_init(&A, dev, 0, (size_t)1 << 20, 0) != SA_OK) { printf("sa_init failed\n"); return 1; }
    if (sv_init(&V, &A, D) != SA_OK) { printf("sv_init failed\n"); return 1; }
    const uint32_t VPC = V.vpc;                        // V is wiped by sv_free below
    printf("dev%d: %u slots x 1 MB, %u vectors/slot, capacity %u vectors (%.2f GB)\n", dev, A.n_slots, V.vpc, V.cap, A.n_slots / 1024.0);

    // ---- 1. correctness vs CPU ----
    const char *LOG = "build\\sv_test.log"; remove(LOG);
    const uint32_t N = 30000;
    CHECK(sv_open_log(&V, LOG) == 0);
    std::vector<__half> ref((size_t)N * D); std::vector<float> raw(D);
    for (uint32_t i = 0; i < N; i++) {
        for (auto &x : raw) x = frand();
        sv_normalize_half(raw.data(), &ref[(size_t)i * D], D);
        if (sv_add(&V, 1000 + i, raw.data()) != SA_OK) { printf("sv_add failed at %u\n", i); return 1; }
    }
    CHECK(sv_flush(&V) == SA_OK);
    std::vector<float> q0(D); uint64_t k0[K]; float s0[K];
    for (int qi = 0; qi < 5; qi++) {
        std::vector<float> q(D); for (auto &x : q) x = frand();
        uint64_t gk[K]; float gs[K]; std::vector<std::pair<float, uint32_t>> c;
        int h = sv_topk(&V, q.data(), K, gk, gs); cpu_topk(ref, N, D, q.data(), K, c);
        CHECK(h == (int)K);
        for (uint32_t r = 0; r < K && h == (int)K; r++) CHECK(fabsf(gs[r] - c[r].first) < 1e-4f);
        if (qi == 0) { q0 = q; memcpy(k0, gk, sizeof gk); memcpy(s0, gs, sizeof gs); }
    }
    printf("[1] GPU top-%u vs CPU on %u vectors: %s\n", K, N, fails ? "MISMATCH" : "match");

    // ---- 2. persistence: reload from log, torn tail, append after reload ----
    sv_free(&V);
    cudaSetDevice(dev); cudaMemset(A.d_base, 0, (size_t)(N / VPC + 2) << 20);   // prove the reload rebuilds VRAM
    { FILE *f = fopen(LOG, "ab"); uint8_t junk[100] = {1}; fwrite(junk, 100, 1, f); fclose(f); }
    CHECK(sv_init(&V, &A, D) == SA_OK);
    CHECK(sv_open_log(&V, LOG) == (int64_t)N && V.torn_bytes == 100 && V.n == N);
    { uint64_t gk[K]; float gs[K]; CHECK(sv_topk(&V, q0.data(), K, gk, gs) == (int)K);
      for (uint32_t r = 0; r < K; r++) CHECK(gk[r] == k0[r] && gs[r] == s0[r]); }
    for (auto &x : raw) x = frand();
    CHECK(sv_add(&V, 99999, raw.data()) == SA_OK && sv_flush(&V) == SA_OK);
    sv_free(&V); CHECK(sv_init(&V, &A, D) == SA_OK);
    CHECK(sv_open_log(&V, LOG) == (int64_t)N + 1 && V.torn_bytes == 0);
    { uint64_t gk[K]; float gs[K]; CHECK(sv_topk(&V, raw.data(), K, gk, gs) == (int)K && gk[0] == 99999 && gs[0] > 0.99f); }
    printf("[2] reload from log + torn tail + append: %s\n", fails ? "FAIL" : "ok");

    // ---- 3. scale: synthetic vectors in VRAM ----
    sv_free(&V); CHECK(sv_init(&V, &A, D) == SA_OK);
    std::vector<uint32_t> ns = { 50000, 200000, 500000, V.cap };
    printf("[3] k=%u, includes query H2D + 2 kernels + candidate D2H + host merge\n", K);
    printf("  %9s %8s %10s %10s %8s %6s\n", "vectors", "data MB", "min ms", "median ms", "GB/s", "exact");
    for (uint32_t n : ns) {
        if (n > V.cap) continue;
        if (sv_fill_synth(&V, 77, n) != SA_OK) { printf("fill failed n=%u\n", n); fails++; continue; }
        uint32_t id = n / 2 + 7; std::vector<float> q(D);
        for (uint32_t i = 0; i < D; i++) q[i] = sv_synth_val(77, id, i);
        uint64_t gk[K]; float gs[K]; std::vector<double> t;
        for (int r = 0; r < 33; r++) {
            double t0 = now_ms(); int h = sv_topk(&V, q.data(), K, gk, gs); double dt = now_ms() - t0;
            if (h != (int)K) { printf("topk failed\n"); fails++; break; }
            if (r >= 3) t.push_back(dt);
        }
        std::sort(t.begin(), t.end());
        bool exact = gk[0] == id && fabsf(gs[0] - 1.0f) < 5e-3f; CHECK(exact);
        double mb = (double)n * V.vbytes / 1048576.0, med = t[t.size() / 2];
        printf("  %9u %8.0f %10.2f %10.2f %8.1f %6s\n", n, mb, t[0], med, mb / 1024.0 / (med / 1000.0), exact ? "yes" : "NO");
    }
    sv_free(&V); sa_free(&A);
    printf(fails ? "saturn_vec: %d FAILED\n" : "saturn_vec: all OK\n", fails);
    return fails != 0;
}
