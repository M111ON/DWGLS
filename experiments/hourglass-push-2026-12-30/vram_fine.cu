// vram_fine.cu — box granularity x4 smaller, same total, same window fraction (2026-12-30).
//
// Coarse: 12 boxes x 20736, window = 3 boxes (3/12).
// Fine:   48 boxes x  5184, window = 12 boxes (12/48 = 3/12). Same bytes visible.
// Question: fault-in cost and compute cost when boxes shrink 4x and count x4.
// Dormant sentinel proof kept in both configs.
// Build: VsDevCmd + pip cu13 nvcc, sm_120 (see README.md).
#include <cstdio>
#include <cstdlib>
#include <cuda_runtime.h>

#define FIELD 20736
#define TOTAL (FIELD * 12)
#define MBYTES (TOTAL * sizeof(float))
#define SENTINEL (-999.0f)

#define CK(x) do { cudaError_t e = (x); if (e) { printf("CUDA FAIL %s:%d %s\n", __FILE__, __LINE__, cudaGetErrorString(e)); return 1; } } while (0)

__global__ void range_sum_kernel(const float *d, int lo, int hi, double *out) {
    __shared__ double s[256];
    double acc = 0;
    for (int i = lo + blockIdx.x * blockDim.x + threadIdx.x; i < hi; i += blockDim.x * gridDim.x)
        acc += (double)d[i];
    s[threadIdx.x] = acc; __syncthreads();
    for (int stride = 128; stride > 0; stride >>= 1) {
        if (threadIdx.x < stride) s[threadIdx.x] += s[threadIdx.x + stride];
        __syncthreads();
    }
    if (threadIdx.x == 0) atomicAdd(out, s[0]);
}
__global__ void sentinel_count_kernel(const float *d, int lo, int hi, int *out) {
    __shared__ int s[256];
    int cnt = 0;
    for (int i = lo + blockIdx.x * blockDim.x + threadIdx.x; i < hi; i += blockDim.x * gridDim.x)
        if (d[i] == SENTINEL) cnt++;
    s[threadIdx.x] = cnt; __syncthreads();
    for (int stride = 128; stride > 0; stride >>= 1) {
        if (threadIdx.x < stride) s[threadIdx.x] += s[threadIdx.x + stride];
        __syncthreads();
    }
    if (threadIdx.x == 0) atomicAdd(out, s[0]);
}

int main() {
    float *d = nullptr, *shadow = nullptr;
    double *acc = nullptr; int *scnt = nullptr;
    CK(cudaMalloc(&d, MBYTES));
    CK(cudaMallocHost(&shadow, MBYTES));
    CK(cudaMalloc(&acc, sizeof(double))); CK(cudaMalloc(&scnt, sizeof(int)));
    for (int i = 0; i < TOTAL; i++) shadow[i] = (float)(i % FIELD);
    cudaEvent_t t0, t1; CK(cudaEventCreate(&t0)); CK(cudaEventCreate(&t1));

    struct Cfg { const char *tag; int box_elems; int win_boxes; };
    const Cfg cfgs[] = {{"fine   48x5184  win12", 5184, 12},
                        {"mid    12x20736 win3 ", 20736, 3},
                        {"big     4x62208 win1 ", 62208, 1}};
    bool all_ok = true;

    for (auto &c : cfgs) {
        const int win_elems = c.box_elems * c.win_boxes;
        // reset device: all sentinel
        float *tmp = (float*)malloc(c.box_elems * sizeof(float));
        for (int i = 0; i < c.box_elems; i++) tmp[i] = SENTINEL;
        for (int b = 0; b < TOTAL / c.box_elems; b++)
            CK(cudaMemcpy(d + (size_t)b * c.box_elems, tmp, c.box_elems * sizeof(float), cudaMemcpyHostToDevice));
        free(tmp);

        // fault-in the window, box by box (per-box presentation ops)
        CK(cudaEventRecord(t0));
        for (int b = 0; b < c.win_boxes; b++)
            CK(cudaMemcpy(d + (size_t)b * c.box_elems, shadow + (size_t)b * c.box_elems,
                          c.box_elems * sizeof(float), cudaMemcpyHostToDevice));
        CK(cudaDeviceSynchronize());
        CK(cudaEventRecord(t1)); CK(cudaEventSynchronize(t1));
        float ms_fault = 0; CK(cudaEventElapsedTime(&ms_fault, t0, t1));

        // compute over visible range only
        CK(cudaMemset(acc, 0, sizeof(double)));
        CK(cudaEventRecord(t0));
        range_sum_kernel<<<256, 256>>>(d, 0, win_elems, acc);
        CK(cudaDeviceSynchronize());
        CK(cudaEventRecord(t1)); CK(cudaEventSynchronize(t1));
        float ms_comp = 0; CK(cudaEventElapsedTime(&ms_comp, t0, t1));
        double got = 0; CK(cudaMemcpy(&got, acc, sizeof(double), cudaMemcpyDeviceToHost));
        double want = 0; for (int i = 0; i < win_elems; i++) want += shadow[i];

        // dormant proof
        CK(cudaMemset(scnt, 0, sizeof(int)));
        sentinel_count_kernel<<<256, 256>>>(d, win_elems, TOTAL, scnt);
        CK(cudaDeviceSynchronize());
        int sc = 0; CK(cudaMemcpy(&sc, scnt, sizeof(int), cudaMemcpyDeviceToHost));

        bool ok = (got == want) && (sc == TOTAL - win_elems);
        all_ok &= ok;
        printf("%s: fault-in %.3f ms (%d ops), compute %.3f ms, sum_match=%d dormant_sentinel=%d/%d\n",
               c.tag, ms_fault, c.win_boxes, ms_comp, got == want, sc, TOTAL - win_elems);
    }
    printf("%s: same visible bytes, granularity x1/4 vs x1\n", all_ok ? "PASS" : "FAIL");
    cudaFree(d); cudaFree(acc); cudaFree(scnt); cudaFreeHost(shadow);
    return all_ok ? 0 : 1;
}
