// regen_det.cu - can two machines/devices regenerate the same 2304-cell table from (seed, address)?
// Variants:
//   INT    : integer-only (splitmix64)           -> expected bit-identical everywhere
//   FLT    : float math (sinf/expf/sqrtf/powf)   -> expected to differ CPU vs GPU, depends on build flags
//   SUMSEQ / SUMTREE : same 64 floats per cell summed in two orders -> order dependence
// Each variant is run on CPU, GPU0, GPU1 (and GPU with 2 different block sizes); per-cell hash compared.
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <vector>
#include <cuda_runtime.h>

#define N 2304
#define W 64

__host__ __device__ static inline uint64_t splitmix64(uint64_t x) {
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    return x ^ (x >> 31);
}
__host__ __device__ static inline uint32_t word(uint64_t seed, uint32_t addr, uint32_t i) {
    return (uint32_t)(splitmix64(seed ^ ((uint64_t)addr * 0xD6E8FEB86659FD93ull) ^ ((uint64_t)i << 40)) >> 32);
}
__host__ __device__ static inline uint32_t fbits(float f) {
    union { float f; uint32_t u; } c; c.f = f; return c.u;
}
__host__ __device__ static inline float fval(uint64_t seed, uint32_t addr, uint32_t i) {
    float u = (float)(word(seed, addr, i) >> 8) * (1.0f / 16777216.0f);
    return sinf(u * 6.2831853f * (float)(1 + (i & 7))) * expf(-u) + sqrtf(u) + powf(u + 0.5f, 1.7f);
}
__host__ __device__ static inline uint64_t fnv(uint64_t h, uint32_t w) {
    for (int b = 0; b < 4; b++) { h ^= (w >> (8 * b)) & 0xFF; h *= 0x100000001B3ull; }
    return h;
}

// mode 0 INT, 1 FLT, 2 SUMSEQ, 3 SUMTREE
__host__ __device__ static inline void cell(int mode, uint64_t seed, uint32_t a, uint64_t* h, float* v) {
    uint64_t hh = 0xCBF29CE484222325ull; float acc = 0.f;
    if (mode == 0) {
        for (int i = 0; i < W; i++) hh = fnv(hh, word(seed, a, i));
        acc = (float)(hh & 0xFFFF);
    } else if (mode == 1) {
        for (int i = 0; i < W; i++) { float f = fval(seed, a, i); hh = fnv(hh, fbits(f)); acc = f; }
    } else {
        float t[W];
        for (int i = 0; i < W; i++) t[i] = (float)(word(seed, a, i) >> 8) * (1.0f / 16777216.0f) * 1000.0f - 500.0f;
        if (mode == 2) { for (int i = 0; i < W; i++) acc += t[i]; }
        else { for (int s = W / 2; s > 0; s >>= 1) for (int i = 0; i < s; i++) t[i] += t[i + s]; acc = t[0]; }
        hh = fnv(hh, fbits(acc));
    }
    *h = hh; *v = acc;
}

__global__ void kern(int mode, uint64_t seed, uint64_t* H, float* V) {
    uint32_t a = blockIdx.x * blockDim.x + threadIdx.x;
    if (a < N) cell(mode, seed, a, &H[a], &V[a]);
}

static const char* NM[] = {"INT", "FLT", "SUMSEQ", "SUMTREE"};

static int ulp(float a, float b) {
    int32_t x = (int32_t)fbits(a), y = (int32_t)fbits(b);
    if (x < 0) x = (int32_t)0x80000000 - x;
    if (y < 0) y = (int32_t)0x80000000 - y;
    return abs(x - y);
}
static uint64_t total(const std::vector<uint64_t>& h) {
    uint64_t t = 0xCBF29CE484222325ull;
    for (size_t i = 0; i < h.size(); i++) { t ^= h[i]; t *= 0x100000001B3ull; }
    return t;
}

struct Res { std::vector<uint64_t> h; std::vector<float> v; };

static bool run_gpu(int dev, int mode, uint64_t seed, int block, Res& r) {
    cudaSetDevice(dev);
    uint64_t* dH; float* dV;
    if (cudaMalloc(&dH, N * 8) || cudaMalloc(&dV, N * 4)) return false;
    kern<<<(N + block - 1) / block, block>>>(mode, seed, dH, dV);
    if (cudaDeviceSynchronize()) return false;
    r.h.resize(N); r.v.resize(N);
    cudaMemcpy(r.h.data(), dH, N * 8, cudaMemcpyDeviceToHost);
    cudaMemcpy(r.v.data(), dV, N * 4, cudaMemcpyDeviceToHost);
    cudaFree(dH); cudaFree(dV);
    return true;
}

static void cmp(const char* tag, const Res& a, const Res& b) {
    int bad = 0, mx = 0;
    for (int i = 0; i < N; i++) if (a.h[i] != b.h[i]) { bad++; int u = ulp(a.v[i], b.v[i]); if (u > mx) mx = u; }
    printf("    %-22s mismatched cells: %4d / %d   max ulp(last val): %d\n", tag, bad, N, mx);
}

int main() {
    uint64_t seed = 0x5A7B4E2304ull;
    int ndev = 0; cudaGetDeviceCount(&ndev);
    printf("devices: %d  | seed=0x%llx N=%d W=%d\n", ndev, (unsigned long long)seed, N, W);
    for (int d = 0; d < ndev; d++) { cudaDeviceProp p; cudaGetDeviceProperties(&p, d); printf("  dev%d %s sm_%d%d\n", d, p.name, p.major, p.minor); }
    for (int mode = 0; mode < 4; mode++) {
        printf("\n[%s]\n", NM[mode]);
        Res cpu; cpu.h.resize(N); cpu.v.resize(N);
        for (int a = 0; a < N; a++) cell(mode, seed, a, &cpu.h[a], &cpu.v[a]);
        printf("    CPU          total hash %016llx\n", (unsigned long long)total(cpu.h));
        std::vector<Res> g; std::vector<int> ids;
        for (int d = 0; d < ndev; d++) {
            Res r; if (!run_gpu(d, mode, seed, 128, r)) { printf("    GPU%d failed\n", d); continue; }
            printf("    GPU%d b128    total hash %016llx\n", d, (unsigned long long)total(r.h));
            g.push_back(r); ids.push_back(d);
        }
        if (g.empty()) continue;
        Res r32; if (run_gpu(0, mode, seed, 32, r32)) { printf("    GPU0 b32     total hash %016llx\n", (unsigned long long)total(r32.h)); cmp("GPU0 b128 vs b32", g[0], r32); }
        for (size_t i = 0; i < g.size(); i++) { char t[40]; snprintf(t, 40, "CPU vs GPU%d", ids[i]); cmp(t, cpu, g[i]); }
        if (g.size() > 1) cmp("GPU0 vs GPU1", g[0], g[1]);
    }
    return 0;
}
