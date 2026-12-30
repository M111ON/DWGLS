// vram_torus.cu — "2nd time": stop time into rounds, GPU batch loops a torus,
// runs past one revolution, refills processed slots with fresh data (snake eats tail).
//
// Ring of NSLOT slots on device. Time is DISCRETE: nothing refills mid-round.
// Each lap: (1) check the tail invariant — every slot already processed as many
// times as written (reads==writes) so refill overwrites nothing unprocessed;
// (2) produce generation g into all slots; (3) batch-process the whole ring once.
// A deliberate overrun at the end (produce twice, process once) shows the bite:
// the skipped generation is never processed — the snake ate its tail early.
// Build: VsDevCmd + pip cu13 nvcc, sm_120 (see README.md).
#include <cstdio>
#include <cstdlib>
#include <cuda_runtime.h>

#define NSLOT 256
#define CK(x) do { cudaError_t e = (x); if (e) { printf("CUDA FAIL %s:%d %s\n", __FILE__, __LINE__, cudaGetErrorString(e)); return 1; } } while (0)

__global__ void produce_kernel(float *buf, int *writes, int gen) {
    int i = threadIdx.x; // one block, one thread per slot
    buf[i] = (float)(gen * 4096 + i);
    writes[i]++;
}
__global__ void process_kernel(const float *buf, int *reads, double *acc) {
    __shared__ double s[256];
    int i = threadIdx.x;
    reads[i]++;
    s[i] = (double)buf[i]; __syncthreads();
    for (int stride = 128; stride > 0; stride >>= 1) {
        if (i < stride) s[i] += s[i + stride];
        __syncthreads();
    }
    if (i == 0) atomicAdd(acc, s[0]);
}
__global__ void invariant_kernel(const int *reads, const int *writes, int *bad) {
    int i = threadIdx.x;
    if (reads[i] != writes[i]) atomicAdd(bad, 1);
}

static double lap_sum(int gen) { // host truth: sum of gen*4096 + i over slots
    return (double)NSLOT * gen * 4096.0 + (double)(NSLOT * (NSLOT - 1) / 2);
}

int main() {
    float *buf = nullptr; int *reads = nullptr, *writes = nullptr, *bad = nullptr;
    double *acc = nullptr;
    CK(cudaMalloc(&buf, NSLOT * sizeof(float)));
    CK(cudaMalloc(&reads, NSLOT * sizeof(int)));
    CK(cudaMalloc(&writes, NSLOT * sizeof(int)));
    CK(cudaMalloc(&bad, sizeof(int)));
    CK(cudaMalloc(&acc, sizeof(double)));
    CK(cudaMemset(reads, 0, NSLOT * sizeof(int)));
    CK(cudaMemset(writes, 0, NSLOT * sizeof(int)));

    bool ok = true;
    const int LAPS = 4;
    for (int lap = 0; lap < LAPS; lap++) {
        CK(cudaMemset(bad, 0, sizeof(int)));
        invariant_kernel<<<1, NSLOT>>>(reads, writes, bad);
        CK(cudaDeviceSynchronize());
        int b = -1; CK(cudaMemcpy(&b, bad, sizeof(int), cudaMemcpyDeviceToHost));
        bool tail_safe = (b == 0); ok &= tail_safe;

        produce_kernel<<<1, NSLOT>>>(buf, writes, lap);
        CK(cudaMemset(acc, 0, sizeof(double)));
        process_kernel<<<1, NSLOT>>>(buf, reads, acc);
        CK(cudaDeviceSynchronize());
        double got = 0; CK(cudaMemcpy(&got, acc, sizeof(double), cudaMemcpyDeviceToHost));
        bool m = (got == lap_sum(lap)); ok &= m;
        printf("lap %d: tail_safe_before_refill=%d processed_gen=%d sum_match=%d\n",
               lap, tail_safe, lap, m);
    }

    // The bite: produce twice (gens 4 and 5) but process only once.
    // reads==writes-1 for every slot after: generation 4 was overwritten
    // before being processed — the snake ate its tail.
    produce_kernel<<<1, NSLOT>>>(buf, writes, 4);
    produce_kernel<<<1, NSLOT>>>(buf, writes, 5);
    CK(cudaMemset(acc, 0, sizeof(double)));
    process_kernel<<<1, NSLOT>>>(buf, reads, acc);
    CK(cudaDeviceSynchronize());
    double got = 0; CK(cudaMemcpy(&got, acc, sizeof(double), cudaMemcpyDeviceToHost));
    bool sees5 = (got == lap_sum(5)), lost4 = (got != lap_sum(4));
    printf("overrun: processed sum is gen5=%d, gen4 lost=%d (tail eaten early)\n", sees5, lost4);
    ok &= sees5 && lost4;

    printf("%s: torus laps safe in-round-frozen, overrun loses exactly one generation\n",
           ok ? "PASS" : "FAIL");
    cudaFree(buf); cudaFree(reads); cudaFree(writes); cudaFree(bad); cudaFree(acc);
    return ok ? 0 : 1;
}
