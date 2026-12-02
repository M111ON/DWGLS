/* saturn_regen.cuh — regenerate satree ranges directly into VRAM slots (2026-12-02)
 *
 * Instead of copying cell data over the PCIe x1 link, the card generates it from (seed, addr) with the
 * canonical integer generator (satree_remote.h). Cell = one raw slot of SaAssist; word i of slot a is
 * sr_word(seed, a, i), so the first SR_W words equal sr_gen_cell() on the CPU. Only the id list
 * (4 B per cell) crosses the link. Needs nvcc (kernel). slot_sz must be a multiple of 16.
 * Same device-selection rule as saturn_assist.h: restores the caller's device. Not thread-safe.
 */
#ifndef SATURN_REGEN_CUH
#define SATURN_REGEN_CUH
#include "saturn_assist.h"
#include "satree_remote.h"

typedef struct { int dev; uint32_t *d_ids; } SaRegen;

__global__ void sa_regen_kernel(uint8_t *base, size_t slot_sz, const uint32_t *ids, uint64_t seed) {
    uint32_t a = ids[blockIdx.y];
    uint32_t nvec = (uint32_t)(slot_sz / 16);
    uint4 *dst = (uint4 *)(base + (size_t)a * slot_sz);
    for (uint32_t v = blockIdx.x * blockDim.x + threadIdx.x; v < nvec; v += gridDim.x * blockDim.x) {
        uint32_t i = v * 4u;
        uint4 o;
        o.x = sr_word(seed, a, i);     o.y = sr_word(seed, a, i + 1);
        o.z = sr_word(seed, a, i + 2); o.w = sr_word(seed, a, i + 3);
        dst[v] = o;
    }
}

static inline int sa_regen_init(SaRegen *r, const SaAssist *a) {
    if (!r || !a || a->magic != SA_MAGIC || (a->slot_sz & 15)) return SA_ERR_ARG;
    r->dev = a->dev; r->d_ids = NULL;
    int prev = 0; cudaGetDevice(&prev); cudaSetDevice(r->dev);
    cudaError_t e = cudaMalloc((void **)&r->d_ids, ST_N * sizeof(uint32_t));
    cudaSetDevice(prev);
    return e == cudaSuccess ? SA_OK : SA_ERR_OOM;
}
static inline void sa_regen_free(SaRegen *r) {
    if (!r || !r->d_ids) return;
    int prev = 0; cudaGetDevice(&prev); cudaSetDevice(r->dev);
    cudaFree(r->d_ids); cudaSetDevice(prev); r->d_ids = NULL;
}

/* regenerate the cells of `rg` (cell addr == slot index). Returns cells written or <0. Idempotent. */
static inline int64_t sa_regen_ranges(SaAssist *a, SaRegen *r, uint64_t seed, const StRange *rg, uint32_t count) {
    if (!a || !r || !r->d_ids || a->magic != SA_MAGIC || (count && !rg)) return SA_ERR_ARG;
    if (a->faulted) return SA_ERR_CUDA;
    uint32_t ids[ST_N], k = 0;
    for (uint32_t i = 0; i < count; i++)
        for (uint32_t x = rg[i].start; x < rg[i].start + rg[i].len; x++) {
            if (x >= a->n_slots || x >= ST_N || k >= ST_N) return SA_ERR_ARG;
            ids[k++] = x;
        }
    if (!k) return 0;
    SA_ENTER(a);
    cudaError_t e = cudaMemcpy(r->d_ids, ids, k * sizeof(uint32_t), cudaMemcpyHostToDevice);
    if (e == cudaSuccess) {
        uint32_t nvec = (uint32_t)(a->slot_sz / 16), bx = (nvec + 255) / 256;
        if (bx > 64) bx = 64;
        sa_regen_kernel<<<dim3(bx, k), 256>>>(a->d_base, a->slot_sz, r->d_ids, seed);
        e = cudaGetLastError();
        if (e == cudaSuccess) e = cudaDeviceSynchronize();
    }
    SA_LEAVE();
    if (e != cudaSuccess) return sa_fail(a, SA_ERR_CUDA);
    for (uint32_t i = 0; i < k; i++) if (ids[i] < a->sync_n) st_mark(&a->dirty, ids[i]);
    return (int64_t)k;
}
#endif
