// vram_memo.cu — visible debt ledger: repeated work is not re-run (2026-12-30).
//
// Each id is computed ONCE; the result is written to a device ledger
// (seen bitmap + result per id). Later arrivals of the same id find the
// ledger entry and re-emit the stored result — zero recompute.
// Rounds: R1 ids 0..13, R2 ids 14..23 (all new: 24 computes),
//         R3 ids 0..9   (all repeats: 10 skips),
//         R4 ids 5..18  (all repeats: 14 skips).
// f(id) = id*7+1 (deterministic stand-in for a computation).
// Audit: computes == 24 (unique ids), skips == 24 (repeats), every emitted
// value == f(id). Exact-match reuse only — near-matches do not qualify.
// Build: VsDevCmd + pip cu13 nvcc, sm_120 (see README.md).
#include <cstdio>
#include <cstdlib>
#include <cuda_runtime.h>

#define NID 24
#define EMITMAX 128
#define CK(x) do { cudaError_t e = (x); if (e) { printf("CUDA FAIL %s:%d %s\n", __FILE__, __LINE__, cudaGetErrorString(e)); return 1; } } while (0)

__global__ void round_kernel(const int *arr, int n, int *seen, int *ledger,
                             int *emit, int *emit_count, int *computes, int *skips) {
    if (threadIdx.x == 0 && blockIdx.x == 0) {
        for (int k = 0; k < n; k++) {
            int id = arr[k];
            if (seen[id]) {
                emit[(*emit_count)++] = ledger[id]; // receipt re-emitted, no rerun
                (*skips)++;
            } else {
                int v = id * 7 + 1;                  // the one real computation
                seen[id] = 1; ledger[id] = v;
                emit[(*emit_count)++] = v;
                (*computes)++;
            }
        }
    }
}

int main() {
    int *seen = nullptr, *ledger = nullptr, *emit = nullptr, *ec = nullptr, *comp = nullptr, *skip = nullptr;
    int *haudit = (int*)malloc(EMITMAX * sizeof(int));
    CK(cudaMalloc(&seen, NID * sizeof(int))); CK(cudaMalloc(&ledger, NID * sizeof(int)));
    CK(cudaMalloc(&emit, EMITMAX * sizeof(int)));
    CK(cudaMalloc(&ec, sizeof(int))); CK(cudaMalloc(&comp, sizeof(int))); CK(cudaMalloc(&skip, sizeof(int)));
    CK(cudaMemset(seen, 0, NID * sizeof(int)));
    CK(cudaMemset(ec, 0, sizeof(int))); CK(cudaMemset(comp, 0, sizeof(int))); CK(cudaMemset(skip, 0, sizeof(int)));

    // explicit arrival lists (ranges written out)
    int r1[14], r2[10], r3[10], r4[14];
    for (int i = 0; i < 14; i++) r1[i] = i;
    for (int i = 0; i < 10; i++) r2[i] = 14 + i;
    for (int i = 0; i < 10; i++) r3[i] = i;
    for (int i = 0; i < 14; i++) r4[i] = 5 + i;
    const int *lists[4] = {r1, r2, r3, r4};
    const int lens[4] = {14, 10, 10, 14};
    const int expect_comp[4] = {14, 10, 0, 0};
    const int expect_skip[4] = {0, 0, 10, 14};

    bool ok = true;
    int *darr = nullptr; CK(cudaMalloc(&darr, 16 * sizeof(int)));
    int cum_c = 0, cum_s = 0;
    for (int r = 0; r < 4; r++) {
        CK(cudaMemcpy(darr, lists[r], lens[r] * sizeof(int), cudaMemcpyHostToDevice));
        round_kernel<<<1, 32>>>(darr, lens[r], seen, ledger, emit, ec, comp, skip);
        CK(cudaDeviceSynchronize());
        int c = 0, s = 0;
        CK(cudaMemcpy(&c, comp, sizeof(int), cudaMemcpyDeviceToHost));
        CK(cudaMemcpy(&s, skip, sizeof(int), cudaMemcpyDeviceToHost));
        cum_c += expect_comp[r]; cum_s += expect_skip[r];
        printf("round %d: computes_total=%d skips_total=%d (expected cumulative %d/%d)\n",
               r + 1, c, s, cum_c, cum_s);
        ok &= (c == cum_c) && (s == cum_s);
    }
    int c = 0, s = 0, emits = 0;
    CK(cudaMemcpy(&c, comp, sizeof(int), cudaMemcpyDeviceToHost));
    CK(cudaMemcpy(&s, skip, sizeof(int), cudaMemcpyDeviceToHost));
    CK(cudaMemcpy(&emits, ec, sizeof(int), cudaMemcpyDeviceToHost));
    CK(cudaMemcpy(haudit, emit, EMITMAX * sizeof(int), cudaMemcpyDeviceToHost));
    // emitted sequence must be f(id) for arrivals in order: 0..23 then 0..9 then 5..18
    int expect[EMITMAX]; int en = 0;
    for (int r = 0; r < 4; r++) for (int k = 0; k < lens[r]; k++) expect[en++] = lists[r][k] * 7 + 1;
    bool seq = (emits == en);
    for (int i = 0; i < en && seq; i++) if (haudit[i] != expect[i]) seq = false;
    printf("totals: computes=%d (unique ids, expected 24), skips=%d (repeats, expected 24), emits=%d\n", c, s, emits);
    printf("emitted values all match f(id) in order: %d\n", seq);
    ok &= (c == 24) && (s == 24) && seq;
    printf("%s: repeated debt re-emits receipt, never re-runs\n", ok ? "PASS" : "FAIL");
    free(haudit);
    cudaFree(seen); cudaFree(ledger); cudaFree(emit); cudaFree(ec); cudaFree(comp); cudaFree(skip); cudaFree(darr);
    return ok ? 0 : 1;
}
