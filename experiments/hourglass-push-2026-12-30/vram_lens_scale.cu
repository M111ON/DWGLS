// vram_lens_scale.cu — lens scale crossing, nothing moves (2026-12-30).
//
// Corrected mechanism (owner): data does not move between faces. Both faces
// hold the identical field at rest (device = face B, host pinned = face A,
// stored mirrored). The only thing that crosses is the scale scalar of this
// round (a-1 | b+1): CPU advances its window by +delta, the other face by
// -delta (mirror). Each side then reads its own visible slice locally.
// Cost of a round is therefore independent of field size — compare against
// the v1 cross-face bulk copy (vram_lens_push.cu) whose cost grows with size.
//
// Build (working recipe on this machine): VsDevCmd + pip cu13 nvcc, sm_120.
#include <cstdio>
#include <cstdint>
#include <cuda_runtime.h>

#define FIELD 20736
#define BOXES 64
#define M (FIELD * BOXES)
#define MBYTES (M * sizeof(float))

#define CK(x) do { cudaError_t e = (x); if (e) { printf("CUDA FAIL %s:%d %s\n", __FILE__, __LINE__, cudaGetErrorString(e)); return 1; } } while (0)

__global__ void window_read_kernel(const float *d, int64_t off, float *out) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < 4096) {
        int64_t idx = (off + i) % M; if (idx < 0) idx += M;
        out[i] = d[idx];
    }
}

int main() {
    float *d = nullptr, *shadow = nullptr, *win = nullptr, *bulk = nullptr;
    CK(cudaMalloc(&d, MBYTES));
    CK(cudaMallocHost(&shadow, MBYTES));
    CK(cudaMallocHost(&bulk, MBYTES));
    CK(cudaMalloc(&win, 4096 * sizeof(float)));

    // face B (device): value = slot id
    float *h = (float*)malloc(MBYTES);
    for (int i = 0; i < M; i++) h[i] = (float)(i % FIELD);
    CK(cudaMemcpy(d, h, MBYTES, cudaMemcpyHostToDevice));
    // face A (host shadow): same field, stored mirrored (fold semantics)
    for (int i = 0; i < M; i++) shadow[i] = (float)((M - 1 - i) % FIELD);
    printf("both faces resident, nothing will move. field=%d floats=%d (%.2f MiB/face)\n",
           FIELD, M, MBYTES / 1048576.0);

    cudaEvent_t t0, t1; CK(cudaEventCreate(&t0)); CK(cudaEventCreate(&t1));
    float whost[4096];
    const int64_t deltas[] = {1000, -500, 20736, -20737, 123456, -654321};
    int64_t off = 0; // device window offset; host counterpart is its mirror
    int total_bad = 0;

    for (unsigned r = 0; r < sizeof(deltas) / sizeof(deltas[0]); r++) {
        int64_t delta = deltas[r];
        off += delta; // a-1 | b+1: only this scalar "crosses"
        CK(cudaEventRecord(t0));
        window_read_kernel<<<16, 256>>>(d, off, win);
        CK(cudaDeviceSynchronize());
        CK(cudaEventRecord(t1)); CK(cudaEventSynchronize(t1));
        float ms = 0; CK(cudaEventElapsedTime(&ms, t0, t1));
        // measurement-only readback of the 4096-float sample (not part of mechanism)
        CK(cudaMemcpy(whost, win, sizeof(whost), cudaMemcpyDeviceToHost));
        int bad = 0;
        for (int j = 0; j < 4096; j++) {
            int64_t idx = (off + j) % M; if (idx < 0) idx += M;
            float v_dev = whost[j];
            float v_host = shadow[M - 1 - idx]; // host face, mirrored position
            if (v_dev != v_host || v_dev != (float)(idx % FIELD)) bad++;
        }
        total_bad += bad;
        printf("round %u: delta=%+lld dev_off=%lld kernel=%.3f ms mismatches=%d/4096\n",
               r, (long long)delta, (long long)off, ms, bad);
    }

    // contrast: bulk cross-face copy of the WHOLE buffer (v1 mechanism) timed once
    CK(cudaEventRecord(t0));
    CK(cudaMemcpy(bulk, d, MBYTES, cudaMemcpyDeviceToHost));
    CK(cudaEventRecord(t1)); CK(cudaEventSynchronize(t1));
    float ms_bulk = 0; CK(cudaEventElapsedTime(&ms_bulk, t0, t1));
    printf("contrast bulk D2H whole buffer (%.2f MiB): %.3f ms (%.2f GB/s) == scalar round is size-independent\n",
           MBYTES / 1048576.0, ms_bulk, (MBYTES / 1e9) / (ms_bulk / 1e3));

    printf("%s: faces agree every round, %d total mismatches, zero bulk moved by mechanism\n",
           total_bad ? "FAIL" : "PASS", total_bad);
    cudaFree(d); cudaFree(win); cudaFreeHost(shadow); cudaFreeHost(bulk); free(h);
    return total_bad ? 1 : 0;
}
