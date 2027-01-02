// Full-model epicycle probe kernel (probe only, no production consumer).
// One thread per code: DFT bins -> nearest ring points (codes) ->
// render wavelet (fidelity vs input wave) -> reverse peel of the
// rendered wave (bins -> decoded codes, mismatch count, residual).
// Input stream records: u64 n_codes, u64 valid_values, int32 wave[n][8][2].
// Shapes file: int32 R, K, L, freqs[R], points[R][K][2].
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cuda_runtime.h>

#define LMAX 8
#define RMAX 3

__device__ __forceinline__ void bins_nearest(const float wr[LMAX], const float wi[LMAX],
                                             const int32_t* pts, const float* COS,
                                             const float* SIN, int R, int K, int* out_code) {
    for (int r = 0; r < R; r++) {
        float re = 0.f, im = 0.f;
        for (int t = 0; t < LMAX; t++) {
            float c = COS[r * LMAX + t], s = SIN[r * LMAX + t];
            float a = wr[t], b = wi[t];
            re += a * c + b * s;
            im += b * c - a * s;
        }
        re /= (float)LMAX;
        im /= (float)LMAX;
        float best = 1e30f;
        int bk = 0;
        for (int k = 0; k < K; k++) {
            float dx = re - (float)pts[(r * K + k) * 2 + 0];
            float dy = im - (float)pts[(r * K + k) * 2 + 1];
            float d = dx * dx + dy * dy;
            if (d < best) { best = d; bk = k; }
        }
        out_code[r] = bk;
    }
}

__global__ void probe_kernel(const int32_t* wave, const int32_t* pts, const float* COS,
                             const float* SIN, int R, int K,
                             unsigned long long valid_values,
                             unsigned long long* g_err, unsigned long long* g_exact,
                             unsigned long long* g_valid, unsigned long long* g_mismatch,
                             unsigned int* g_resmax, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    unsigned long long err = 0, exact = 0, valid = 0, mism = 0;
    unsigned int resmax = 0;
    if (i < n) {
        float wr[LMAX], wi[LMAX];
        int32_t win[LMAX][2];
        for (int t = 0; t < LMAX; t++) {
            win[t][0] = wave[(i * LMAX + t) * 2 + 0];
            win[t][1] = wave[(i * LMAX + t) * 2 + 1];
            wr[t] = (float)win[t][0];
            wi[t] = (float)win[t][1];
        }
        int code[RMAX];
        bins_nearest(wr, wi, pts, COS, SIN, R, K, code);
        int32_t rend[LMAX][2] = {};
        for (int r = 0; r < R; r++) {
            float px = (float)pts[(r * K + code[r]) * 2 + 0];
            float py = (float)pts[(r * K + code[r]) * 2 + 1];
            for (int t = 0; t < LMAX; t++) {
                float c = COS[r * LMAX + t], s = SIN[r * LMAX + t];
                rend[t][0] += (int32_t)nearbyintf(px * c - py * s);
                rend[t][1] += (int32_t)nearbyintf(px * s + py * c);
            }
        }
        for (int t = 0; t < LMAX; t++) {
            if ((unsigned long long)i * LMAX + t < valid_values) {
                for (int c = 0; c < 2; c++) {
                    int d = rend[t][c] - win[t][c];
                    if (d < 0) d = -d;
                    err += (unsigned long long)d;
                    exact += (d == 0) ? 1 : 0;
                    valid += 1;
                }
            }
        }
        float rr[LMAX], ri[LMAX];
        for (int t = 0; t < LMAX; t++) { rr[t] = (float)rend[t][0]; ri[t] = (float)rend[t][1]; }
        int dec[RMAX];
        bins_nearest(rr, ri, pts, COS, SIN, R, K, dec);
        for (int r = 0; r < R; r++) if (dec[r] != code[r]) mism = 1;
        int32_t seg[LMAX][2];
        for (int t = 0; t < LMAX; t++) { seg[t][0] = rend[t][0]; seg[t][1] = rend[t][1]; }
        for (int r = R - 1; r >= 0; r--) {
            float px = (float)pts[(r * K + dec[r]) * 2 + 0];
            float py = (float)pts[(r * K + dec[r]) * 2 + 1];
            for (int t = 0; t < LMAX; t++) {
                float c = COS[r * LMAX + t], s = SIN[r * LMAX + t];
                seg[t][0] -= (int32_t)nearbyintf(px * c - py * s);
                seg[t][1] -= (int32_t)nearbyintf(px * s + py * c);
            }
        }
        for (int t = 0; t < LMAX; t++) {
            for (int c = 0; c < 2; c++) {
                int d = seg[t][c] < 0 ? -seg[t][c] : seg[t][c];
                if ((unsigned int)d > resmax) resmax = (unsigned int)d;
            }
        }
    }
    __shared__ unsigned long long sh[256];
    __shared__ unsigned int shu[256];
    int tid = threadIdx.x;
    sh[tid] = err; __syncthreads();
    for (int s = 128; s > 0; s >>= 1) { if (tid < s) sh[tid] += sh[tid + s]; __syncthreads(); }
    if (tid == 0) atomicAdd(g_err, sh[0]);
    __syncthreads();
    sh[tid] = exact; __syncthreads();
    for (int s = 128; s > 0; s >>= 1) { if (tid < s) sh[tid] += sh[tid + s]; __syncthreads(); }
    if (tid == 0) atomicAdd(g_exact, sh[0]);
    __syncthreads();
    sh[tid] = valid; __syncthreads();
    for (int s = 128; s > 0; s >>= 1) { if (tid < s) sh[tid] += sh[tid + s]; __syncthreads(); }
    if (tid == 0) atomicAdd(g_valid, sh[0]);
    __syncthreads();
    sh[tid] = mism; __syncthreads();
    for (int s = 128; s > 0; s >>= 1) { if (tid < s) sh[tid] += sh[tid + s]; __syncthreads(); }
    if (tid == 0) atomicAdd(g_mismatch, sh[0]);
    __syncthreads();
    shu[tid] = resmax; __syncthreads();
    for (int s = 128; s > 0; s >>= 1) { if (tid < s) shu[tid] = max(shu[tid], shu[tid + s]); __syncthreads(); }
    if (tid == 0) atomicMax(g_resmax, shu[0]);
}

static void die(const char* m) { fprintf(stderr, "ERR %s\n", m); exit(2); }

int main(int argc, char** argv) {
    if (argc < 3) die("usage: fullmodel_gpu shapes.bin wave.bin");
    FILE* fs = fopen(argv[1], "rb");
    if (!fs) die("open shapes");
    int32_t hdr[3], freqs[RMAX];
    if (fread(hdr, 4, 3, fs) != 3) die("shapes hdr");
    int R = hdr[0], K = hdr[1], L = hdr[2];
    if (L != LMAX || R > RMAX) die("shape dims unsupported");
    if (fread(freqs, 4, R, fs) != (size_t)R) die("shapes freqs");
    int32_t* hpts = (int32_t*)malloc(sizeof(int32_t) * R * K * 2);
    if (fread(hpts, 4, (size_t)R * K * 2, fs) != (size_t)R * K * 2) die("shapes pts");
    fclose(fs);
    float hCOS[RMAX * LMAX] = {}, hSIN[RMAX * LMAX] = {};
    const float PI = 3.14159265358979323846f;
    for (int r = 0; r < R; r++)
        for (int t = 0; t < LMAX; t++) {
            float a = (float)freqs[r] * (float)t * 2.0f * PI / (float)L;
            hCOS[r * LMAX + t] = cosf(a);
            hSIN[r * LMAX + t] = sinf(a);
        }
    int32_t *dpts; float *dCOS, *dSIN;
    unsigned long long *d_err, *d_exact, *d_valid, *d_mism;
    unsigned int* d_resmax;
    size_t maxcodes = 1048576;
    int32_t* dwave;
    if (cudaMalloc(&dpts, sizeof(int32_t) * R * K * 2) != cudaSuccess) die("cudaMalloc pts");
    if (cudaMalloc(&dCOS, sizeof(hCOS)) != cudaSuccess) die("cudaMalloc cos");
    if (cudaMalloc(&dSIN, sizeof(hSIN)) != cudaSuccess) die("cudaMalloc sin");
    if (cudaMalloc(&dwave, sizeof(int32_t) * maxcodes * LMAX * 2) != cudaSuccess) die("cudaMalloc wave");
    if (cudaMalloc(&d_err, 8) != cudaSuccess || cudaMalloc(&d_exact, 8) != cudaSuccess ||
        cudaMalloc(&d_valid, 8) != cudaSuccess || cudaMalloc(&d_mism, 8) != cudaSuccess ||
        cudaMalloc(&d_resmax, 4) != cudaSuccess) die("cudaMalloc globals");
    cudaMemcpy(dpts, hpts, sizeof(int32_t) * R * K * 2, cudaMemcpyHostToDevice);
    cudaMemcpy(dCOS, hCOS, sizeof(hCOS), cudaMemcpyHostToDevice);
    cudaMemcpy(dSIN, hSIN, sizeof(hSIN), cudaMemcpyHostToDevice);
    cudaMemset(d_err, 0, 8); cudaMemset(d_exact, 0, 8);
    cudaMemset(d_valid, 0, 8); cudaMemset(d_mism, 0, 8); cudaMemset(d_resmax, 0, 4);
    FILE* fw = fopen(argv[2], "rb");
    if (!fw) die("open wave");
    int32_t* hwave = (int32_t*)malloc(sizeof(int32_t) * maxcodes * LMAX * 2);
    unsigned long long tot_codes = 0;
    int chunk_idx = 0;
    for (;;) {
        unsigned long long n = 0, valid = 0;
        size_t got = fread(&n, 8, 1, fw);
        if (got == 0) break;
        if (fread(&valid, 8, 1, fw) != 1) die("wave valid");
        if (n > maxcodes) die("chunk too large");
        if (fread(hwave, 4, (size_t)n * LMAX * 2, fw) != (size_t)n * LMAX * 2) die("wave data");
        cudaMemcpy(dwave, hwave, sizeof(int32_t) * (size_t)n * LMAX * 2, cudaMemcpyHostToDevice);
        int blocks = (int)((n + 255) / 256);
        probe_kernel<<<blocks, 256>>>(dwave, dpts, dCOS, dSIN, R, K, valid,
                                      d_err, d_exact, d_valid, d_mism, d_resmax, (int)n);
        cudaError_t e = cudaDeviceSynchronize();
        if (e != cudaSuccess) { fprintf(stderr, "CUDA %s\n", cudaGetErrorString(e)); return 3; }
        tot_codes += n;
        unsigned long long h_err, h_exact, h_valid, h_mism; unsigned int h_res;
        cudaMemcpy(&h_err, d_err, 8, cudaMemcpyDeviceToHost);
        cudaMemcpy(&h_exact, d_exact, 8, cudaMemcpyDeviceToHost);
        cudaMemcpy(&h_valid, d_valid, 8, cudaMemcpyDeviceToHost);
        cudaMemcpy(&h_mism, d_mism, 8, cudaMemcpyDeviceToHost);
        cudaMemcpy(&h_res, d_resmax, 4, cudaMemcpyDeviceToHost);
        printf("CHUNK %d codes=%llu run_err=%llu run_exact=%llu run_valid=%llu run_mismatch=%llu run_residual_max=%u\n",
               chunk_idx, n, h_err, h_exact, h_valid, h_mism, h_res);
        fflush(stdout);
        chunk_idx++;
    }
    fclose(fw);
    unsigned long long h_err, h_exact, h_valid, h_mism; unsigned int h_res;
    cudaMemcpy(&h_err, d_err, 8, cudaMemcpyDeviceToHost);
    cudaMemcpy(&h_exact, d_exact, 8, cudaMemcpyDeviceToHost);
    cudaMemcpy(&h_valid, d_valid, 8, cudaMemcpyDeviceToHost);
    cudaMemcpy(&h_mism, d_mism, 8, cudaMemcpyDeviceToHost);
    cudaMemcpy(&h_res, d_resmax, 4, cudaMemcpyDeviceToHost);
    printf("TOTALS codes=%llu err=%llu exact=%llu valid=%llu mismatch=%llu residual_max=%u\n",
           tot_codes, h_err, h_exact, h_valid, h_mism, h_res);
    fflush(stdout);
    return 0;
}
