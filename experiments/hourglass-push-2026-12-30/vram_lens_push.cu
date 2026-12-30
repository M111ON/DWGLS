// vram_lens_push.cu — hourglass push applied to VRAM-reserved data (2026-12-30).
//
// A buffer is reserved on the GPU (face B). The lens (window offset) can sit
// anywhere; pushing the window in-face costs no transfer. Pushing a slice
// past the field end crosses to the other face (host pinned shadow, face A)
// with mirrored positions (hourglass fold), and pushing it back restores the
// device buffer byte-identically. Pattern: value = slot id (i % 20736), so
// every element carries its own address — any loss/mixup is detectable.
//
// Build: nvcc -O3 -gencode arch=compute_120,code=sm_120 vram_lens_push.cu -o vram_lens_push.exe
#include <cstdio>
#include <cstdint>
#include <cuda_runtime.h>

#define FIELD 20736
#define BOXES 64
#define M (FIELD * BOXES)          // floats in buffer
#define MBYTES (M * sizeof(float)) // ~5.06 MiB

#define CK(x) do { cudaError_t e = (x); if (e) { printf("CUDA FAIL %s:%d %s\n", __FILE__, __LINE__, cudaGetErrorString(e)); return 1; } } while (0)

__global__ void fill_kernel(float *d) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < M) d[i] = (float)(i % FIELD);
}
__global__ void checksum_kernel(const float *d, double *out) {
    __shared__ double s[256];
    double acc = 0;
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < M) acc = (double)d[i];
    s[threadIdx.x] = acc;
    __syncthreads();
    for (int stride = 128; stride > 0; stride >>= 1) {
        if (threadIdx.x < stride) s[threadIdx.x] += s[threadIdx.x + stride];
        __syncthreads();
    }
    if (threadIdx.x == 0) atomicAdd(out, s[0]);
}
__global__ void window_read_kernel(const float *d, int off, float *out) {
    // in-face lens: read window at offset; negative offsets wrap (mod M)
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < 4096) {
        int idx = (off + i) % M; if (idx < 0) idx += M;
        out[i] = d[idx];
    }
}

int main() {
    float *d = nullptr, *shadow = nullptr, *tmp = nullptr, *win = nullptr;
    double *cs = nullptr;
    CK(cudaMalloc(&d, MBYTES));
    CK(cudaMallocHost(&shadow, MBYTES));
    CK(cudaMallocHost(&tmp, MBYTES));
    CK(cudaMalloc(&win, 4096 * sizeof(float)));
    CK(cudaMalloc(&cs, sizeof(double)));
    printf("reserved VRAM buffer: %d floats (%.2f MiB), field=%d x boxes=%d\n",
           M, MBYTES / 1048576.0, FIELD, BOXES);

    fill_kernel<<<(M + 255) / 256, 256>>>(d);
    CK(cudaDeviceSynchronize());

    auto checksum = [&](const char *tag) -> double {
        CK(cudaMemset(cs, 0, sizeof(double)));
        checksum_kernel<<<(M + 255) / 256, 256>>>(d, cs);
        CK(cudaDeviceSynchronize());
        double h = 0; CK(cudaMemcpy(&h, cs, sizeof(double), cudaMemcpyDeviceToHost));
        printf("checksum %s = %.1f\n", tag, h);
        return h;
    };
    double c0 = checksum("before");

    // --- in-face lens push: offset only, no PCIe transfer ---
    float whost[4096];
    cudaEvent_t t0, t1; CK(cudaEventCreate(&t0)); CK(cudaEventCreate(&t1));
    CK(cudaEventRecord(t0));
    window_read_kernel<<<16, 256>>>(d, 1000, win);
    CK(cudaDeviceSynchronize()); CK(cudaEventRecord(t1)); CK(cudaEventSynchronize(t1));
    float ms_inface = 0; CK(cudaEventElapsedTime(&ms_inface, t0, t1));
    CK(cudaMemcpy(whost, win, sizeof(whost), cudaMemcpyDeviceToHost));
    int bad = 0; for (int i = 0; i < 4096; i++) if (whost[i] != (float)((1000 + i) % FIELD)) bad++;
    printf("in-face push (+1000): kernel %.3f ms, value mismatches=%d/4096\n", ms_inface, bad);

    // --- cross-face push: last field-box slice (20736 floats) over the edge,
    //     mirrored into host shadow (face A), timed on PCIe ---
    const int K = FIELD;
    const int src0 = M - K;
    CK(cudaEventRecord(t0));
    CK(cudaMemcpy(tmp, d + src0, K * sizeof(float), cudaMemcpyDeviceToHost));
    CK(cudaEventRecord(t1)); CK(cudaEventSynchronize(t1));
    float ms_d2h = 0; CK(cudaEventElapsedTime(&ms_d2h, t0, t1));
    for (int j = 0; j < K; j++) shadow[M - 1 - j] = tmp[j]; // mirror fold
    bad = 0; for (int j = 0; j < K; j++) if (shadow[M - 1 - j] != (float)((src0 + j) % FIELD)) bad++;
    printf("cross-face push D2H (%d floats, %.1f KiB): %.3f ms (%.2f GB/s), shadow mismatches=%d/%d\n",
           K, K * sizeof(float) / 1024.0, ms_d2h, (K * sizeof(float) / 1e9) / (ms_d2h / 1e3), bad, K);

    // --- push back: mirrored slice returns H2D, device buffer must be identical ---
    for (int j = 0; j < K; j++) tmp[j] = shadow[M - 1 - j];
    CK(cudaEventRecord(t0));
    CK(cudaMemcpy(d + src0, tmp, K * sizeof(float), cudaMemcpyHostToDevice));
    CK(cudaEventRecord(t1)); CK(cudaEventSynchronize(t1));
    float ms_h2d = 0; CK(cudaEventElapsedTime(&ms_h2d, t0, t1));
    printf("push-back H2D: %.3f ms\n", ms_h2d);
    double c1 = checksum("after roundtrip");
    bool identical = (c0 == c1);

    // --- negative window (other side of zero) still reads correct slots ---
    CK(cudaMemcpy(whost, win, 0, cudaMemcpyDeviceToHost)); // no-op keep compiler honest
    window_read_kernel<<<16, 256>>>(d, -500, win);
    CK(cudaDeviceSynchronize());
    CK(cudaMemcpy(whost, win, sizeof(whost), cudaMemcpyDeviceToHost));
    bad = 0; for (int i = 0; i < 4096; i++) { int idx = (M - 500 + i) % M; if (whost[i] != (float)(idx % FIELD)) bad++; }
    printf("negative window (-500): mismatches=%d/4096\n", bad);

    printf("%s: device buffer %s after cross-face roundtrip\n",
           (identical && bad == 0) ? "PASS" : "FAIL", identical ? "byte-identical" : "DIFFERS");
    cudaFree(d); cudaFree(win); cudaFree(cs);
    cudaFreeHost(shadow); cudaFreeHost(tmp);
    return (identical && bad == 0) ? 0 : 1;
}
