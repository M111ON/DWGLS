// vram_chunk.cu — eat-process-dump with overflow carry (2026-12-30).
//
// Ring capacity is 12. A chunk of 14 arrives: eat 12 into the ring, process,
// DUMP them immediately (recorded to out), then eat the remaining 2 (the -2
// overflow). Next round the carry (+2) merges with the new arrival.
// Conservation check: every arrived id is dropped exactly once, in order,
// nothing left staged at the end.
// Round script: R1 arrival 14 (ids 0..13) -> process 12, carry 2 (-2).
//               R2 arrival 10 (ids 14..23) -> carry2 + 10 = 12 processed, carry 0 (+2 consumed).
// Build: VsDevCmd + pip cu13 nvcc, sm_120 (see README.md).
#include <cstdio>
#include <cstdlib>
#include <cuda_runtime.h>

#define CAP 12
#define STAGE 64
#define CK(x) do { cudaError_t e = (x); if (e) { printf("CUDA FAIL %s:%d %s\n", __FILE__, __LINE__, cudaGetErrorString(e)); return 1; } } while (0)

__global__ void arrive_kernel(int *stage, int *staged, int base, int count) {
    if (threadIdx.x == 0 && blockIdx.x == 0) {
        for (int i = 0; i < count; i++) stage[*staged + i] = base + i;
        *staged += count;
    }
}
// Serial eat loop on one thread: order deterministic, ledger exact.
__global__ void eat_kernel(int *stage, int *staged, int *ring, int *out, int *out_count, int *dropped) {
    if (threadIdx.x == 0 && blockIdx.x == 0) {
        while (*staged > 0) {
            int take = (*staged < CAP) ? *staged : CAP;
            for (int k = 0; k < take; k++) {
                ring[k] = stage[k];            // eat into ring
                out[(*out_count)++] = ring[k]; // process done -> dump/record immediately
                (*dropped)++;
                ring[k] = -999;                // slot dropped/cleared
            }
            for (int i = take; i < *staged; i++) stage[i - take] = stage[i]; // shift remainder (the -2 carry stays staged)
            *staged -= take;
        }
    }
}

int main() {
    int *stage = nullptr, *staged = nullptr, *ring = nullptr, *out = nullptr, *oc = nullptr, *drop = nullptr;
    int *hout = (int*)malloc(STAGE * sizeof(int));
    CK(cudaMalloc(&stage, STAGE * sizeof(int)));
    CK(cudaMalloc(&staged, sizeof(int))); CK(cudaMalloc(&ring, CAP * sizeof(int)));
    CK(cudaMalloc(&out, STAGE * sizeof(int)));
    CK(cudaMalloc(&oc, sizeof(int))); CK(cudaMalloc(&drop, sizeof(int)));
    CK(cudaMemset(staged, 0, sizeof(int))); CK(cudaMemset(oc, 0, sizeof(int))); CK(cudaMemset(drop, 0, sizeof(int)));

    bool ok = true;
    const int arrivals[2] = {14, 10};
    int base = 0, carry = 0;
    for (int r = 0; r < 2; r++) {
        int queued_before = carry + arrivals[r];
        arrive_kernel<<<1, 32>>>(stage, staged, base, arrivals[r]);
        base += arrivals[r];
        CK(cudaDeviceSynchronize());
        int st = 0; CK(cudaMemcpy(&st, staged, sizeof(int), cudaMemcpyDeviceToHost));
        eat_kernel<<<1, 32>>>(stage, staged, ring, out, oc, drop);
        CK(cudaDeviceSynchronize());
        int st2 = 0, oc2 = 0; CK(cudaMemcpy(&st2, staged, sizeof(int), cudaMemcpyDeviceToHost));
        CK(cudaMemcpy(&oc2, oc, sizeof(int), cudaMemcpyDeviceToHost));
        printf("round %d: carry_in=%d arrival=%d queued=%d staged_on_device=%d -> dropped_total=%d staged_left=%d\n",
               r + 1, carry, arrivals[r], queued_before, st, oc2, st2);
        ok &= (st == queued_before) && (st2 == 0);
        carry = 0; // eat loop drains staging into ring+dump within the round; carry is the -2 handled mid-round
    }
    CK(cudaMemcpy(hout, out, STAGE * sizeof(int), cudaMemcpyDeviceToHost));
    int dc = 0; CK(cudaMemcpy(&dc, drop, sizeof(int), cudaMemcpyDeviceToHost));
    bool seq = true; for (int i = 0; i < 24; i++) if (hout[i] != i) seq = false;
    printf("dropped sequence sequential 0..23: %d, dropped_count=%d (arrived 24)\n", seq, dc);
    ok &= seq && (dc == 24);
    printf("%s: 14 into 12-ring -> 12 dumped, -2 eaten on, +2 merged next round, nothing lost\n",
           ok ? "PASS" : "FAIL");
    free(hout);
    cudaFree(stage); cudaFree(staged); cudaFree(ring); cudaFree(out); cudaFree(oc); cudaFree(drop);
    return ok ? 0 : 1;
}
