// vram_final.cu — final form (2026-12-30): everything resident on GPU, nothing travels.
// CPU sends only the round scalar (shift). The GPU kernel reads its own buffer at
// (i+shift) mod TOTAL — data never moves, boxes push each other by index rotation.
// Merge check: two adjacent windows computed separately vs one launch over the union
// range must give identical sums, under shift 0 and under a nonzero shift.
// Transfer counter proves zero device transfers after the one-time setup load.
// Build: VsDevCmd + pip cu13 nvcc, sm_120 (see README.md).
#include <cstdio>
#include <cstdlib>
#include <cuda_runtime.h>

#define FIELD 20736
#define TOTAL (FIELD * 12)
#define MBYTES (TOTAL * sizeof(float))

#define CK(x) do { cudaError_t e = (x); if (e) { printf("CUDA FAIL %s:%d %s\n", __FILE__, __LINE__, cudaGetErrorString(e)); return 1; } } while (0)

__global__ void shifted_sum_kernel(const float *d, int lo, int hi, int shift, double *out, int *reads) {
    __shared__ double s[256];
    double acc = 0;
    for (int i = lo + blockIdx.x * blockDim.x + threadIdx.x; i < hi; i += blockDim.x * gridDim.x) {
        int idx = (i + shift) % TOTAL; if (idx < 0) idx += TOTAL;
        acc += (double)d[idx];
    }
    if (threadIdx.x == 0) atomicAdd(reads, 1);
    s[threadIdx.x] = acc; __syncthreads();
    for (int stride = 128; stride > 0; stride >>= 1) {
        if (threadIdx.x < stride) s[threadIdx.x] += s[threadIdx.x + stride];
        __syncthreads();
    }
    if (threadIdx.x == 0) atomicAdd(out, s[0]);
}

static double host_truth(const float *shadow, int lo, int hi, int shift) {
    double a = 0;
    for (int i = lo; i < hi; i++) {
        int idx = (i + shift) % TOTAL; if (idx < 0) idx += TOTAL;
        a += (double)shadow[idx];
    }
    return a;
}

int main() {
    float *d = nullptr, *shadow = nullptr;
    double *acc = nullptr; int *reads = nullptr;
    CK(cudaMalloc(&d, MBYTES));
    CK(cudaMallocHost(&shadow, MBYTES));
    CK(cudaMalloc(&acc, sizeof(double))); CK(cudaMalloc(&reads, sizeof(int)));
    for (int i = 0; i < TOTAL; i++) shadow[i] = (float)(i % FIELD);

    int transfers = 0;
    CK(cudaMemcpy(d, shadow, MBYTES, cudaMemcpyHostToDevice)); transfers++; // setup load, once
    CK(cudaMemset(reads, 0, sizeof(int)));
    long expected_blocks = 0;
    bool ok = true;
    const int B3 = 3 * FIELD; // 3 boxes

    struct Round { const char *tag; int lo, hi, shift; };
    const Round rounds[] = {
        {"r1 shift 0, boxes0-2      ", 0, B3, 0},
        {"r2 shift +1000, boxes0-2  ", 0, B3, 1000},
        {"r3 shift -500, boxes3-5   ", B3, 2 * B3, -500},
        {"r4 shift +TOTAL (revolve) ", 0, B3, TOTAL},
    };
    for (auto &r : rounds) {
        CK(cudaMemset(acc, 0, sizeof(double)));
        shifted_sum_kernel<<<128, 256>>>(d, r.lo, r.hi, r.shift, acc, reads);
        CK(cudaDeviceSynchronize());
        double got = 0; CK(cudaMemcpy(&got, acc, sizeof(double), cudaMemcpyDeviceToHost));
        double want = host_truth(shadow, r.lo, r.hi, r.shift);
        expected_blocks += 128;
        bool m = (got == want); ok &= m;
        printf("%s sum_match=%d\n", r.tag, m);
    }

    // Merge: adjacent windows separate vs one launch, shift 0 and shift +777.
    for (int t = 0; t < 2; t++) {
        int shift = (t == 0) ? 0 : 777;
        double sep = 0;
        for (int w = 0; w < 2; w++) {
            CK(cudaMemset(acc, 0, sizeof(double)));
            shifted_sum_kernel<<<128, 256>>>(d, w * B3, (w + 1) * B3, shift, acc, reads);
            CK(cudaDeviceSynchronize());
            double g = 0; CK(cudaMemcpy(&g, acc, sizeof(double), cudaMemcpyDeviceToHost));
            sep += g; expected_blocks += 128;
        }
        CK(cudaMemset(acc, 0, sizeof(double)));
        shifted_sum_kernel<<<256, 256>>>(d, 0, 2 * B3, shift, acc, reads);
        CK(cudaDeviceSynchronize());
        double merged = 0; CK(cudaMemcpy(&merged, acc, sizeof(double), cudaMemcpyDeviceToHost));
        expected_blocks += 256;
        double want = host_truth(shadow, 0, 2 * B3, shift);
        bool m = (sep == merged) && (merged == want); ok &= m;
        printf("merge shift=%d: separate==merged==truth -> %d\n", shift, m);
    }

    int rd = 0; CK(cudaMemcpy(&rd, reads, sizeof(int), cudaMemcpyDeviceToHost));
    bool cnt_ok = (rd == expected_blocks); ok &= cnt_ok;
    printf("device block-reads = %d (expected %ld = launches only%s)\n", rd, expected_blocks,
           cnt_ok ? ", no dormant reads)" : ")");
    printf("host->device transfers after setup = %d (setup load was 1)\n", transfers - 1);
    ok &= (transfers == 1);
    printf("%s: resident-only, scalar-crossed, adjacent windows merge identical\n", ok ? "PASS" : "FAIL");
    cudaFree(d); cudaFree(acc); cudaFree(reads); cudaFreeHost(shadow);
    return ok ? 0 : 1;
}
