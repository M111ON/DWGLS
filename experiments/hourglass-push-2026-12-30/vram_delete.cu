// vram_delete.cu — symmetric deletion by one manifest (2026-12-30).
//
// CPU sends ONE small manifest (box ids to delete) to the device.
// GPU side: kernel deletes those boxes (writes SENTINEL) from its own buffer.
// RAM side: host applies the same manifest to its mirror buffer.
// Then: both sides must be byte-identical, deleted boxes regenerable from the
// rule (value = slot id) back to the pre-delete checksum, and re-applying the
// manifest (idempotent replay) changes nothing. Nothing is forgotten:
// the manifest is the single record; delete = tombstone, never data loss,
// because the rule (pack) exists on both faces.
// Build: VsDevCmd + pip cu13 nvcc, sm_120 (see README.md).
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cuda_runtime.h>

#define FIELD 20736
#define NBOX 12
#define TOTAL (FIELD * NBOX)
#define MBYTES (TOTAL * sizeof(float))
#define SENTINEL (-999.0f)

#define CK(x) do { cudaError_t e = (x); if (e) { printf("CUDA FAIL %s:%d %s\n", __FILE__, __LINE__, cudaGetErrorString(e)); return 1; } } while (0)

__global__ void apply_manifest_kernel(float *d, const int *manifest, int n, int mode) {
    // mode 0 = delete (write SENTINEL), mode 1 = regenerate from rule
    for (int i = blockIdx.x * blockDim.x + threadIdx.x; i < TOTAL; i += blockDim.x * gridDim.x) {
        int box = i / FIELD;
        for (int k = 0; k < n; k++) if (manifest[k] == box) {
            d[i] = (mode == 0) ? SENTINEL : (float)(i % FIELD);
            break;
        }
    }
}
__global__ void checksum_kernel(const float *d, unsigned long long *out) {
    __shared__ double s[256]; double acc = 0;
    for (int i = blockIdx.x * blockDim.x + threadIdx.x; i < TOTAL; i += blockDim.x * gridDim.x)
        acc += (double)d[i];
    s[threadIdx.x] = acc; __syncthreads();
    for (int stride = 128; stride > 0; stride >>= 1) {
        if (threadIdx.x < stride) s[threadIdx.x] += s[threadIdx.x + stride];
        __syncthreads();
    }
    if (threadIdx.x == 0) atomicAdd(out, (unsigned long long)s[0]);
}

static unsigned long long dev_checksum(const float *d, unsigned long long *acc) {
    CK(cudaMemset(acc, 0, sizeof(unsigned long long)));
    checksum_kernel<<<128, 256>>>(d, acc);
    CK(cudaDeviceSynchronize());
    unsigned long long v = 0; CK(cudaMemcpy(&v, acc, sizeof(v), cudaMemcpyDeviceToHost)); return v;
}

int main() {
    float *d = nullptr, *host = nullptr, *audit = nullptr;
    int *dman = nullptr; unsigned long long *acc = nullptr;
    CK(cudaMalloc(&d, MBYTES));
    CK(cudaMallocHost(&host, MBYTES));
    CK(cudaMallocHost(&audit, MBYTES));
    CK(cudaMalloc(&dman, 3 * sizeof(int))); CK(cudaMalloc(&acc, sizeof(unsigned long long)));
    for (int i = 0; i < TOTAL; i++) host[i] = (float)(i % FIELD);
    CK(cudaMemcpy(d, host, MBYTES, cudaMemcpyHostToDevice)); // setup load, once

    const int manifest[3] = {2, 5, 9};
    bool ok = true;
    unsigned long long c0 = dev_checksum(d, acc);
    printf("initial checksum = %llu\n", c0);

    // The one manifest send: 12 bytes, once.
    CK(cudaMemcpy(dman, manifest, sizeof(manifest), cudaMemcpyHostToDevice));
    // GPU deletes its boxes; RAM deletes the opposite (same list).
    apply_manifest_kernel<<<128, 256>>>(d, dman, 3, 0);
    CK(cudaDeviceSynchronize());
    for (int i = 0; i < TOTAL; i++) {
        int box = i / FIELD;
        if (box == 2 || box == 5 || box == 9) host[i] = SENTINEL;
    }
    // Audit: pull device copy once and compare byte-for-byte with RAM side.
    CK(cudaMemcpy(audit, d, MBYTES, cudaMemcpyDeviceToHost));
    bool same = (memcmp(audit, host, MBYTES) == 0);
    int sent = 0; for (int i = 0; i < TOTAL; i++) if (audit[i] == SENTINEL) sent++;
    printf("both sides identical after delete: %d (sentinel cells = %d, expected %d)\n",
           same, sent, 3 * FIELD);
    ok &= same && (sent == 3 * FIELD);
    unsigned long long c1 = dev_checksum(d, acc);
    printf("post-delete checksum = %llu (changed: %d)\n", c1, c1 != c0);
    ok &= (c1 != c0);

    // Idempotent replay: apply manifest again -> nothing changes (not forgotten, not double-deleted).
    apply_manifest_kernel<<<128, 256>>>(d, dman, 3, 0);
    CK(cudaDeviceSynchronize());
    unsigned long long c1b = dev_checksum(d, acc);
    printf("replay checksum unchanged: %d\n", c1b == c1);
    ok &= (c1b == c1);

    // Regenerate deleted boxes from the rule, on the device itself.
    apply_manifest_kernel<<<128, 256>>>(d, dman, 3, 1);
    CK(cudaDeviceSynchronize());
    unsigned long long c2 = dev_checksum(d, acc);
    printf("after regen checksum = %llu, restored to initial: %d\n", c2, c2 == c0);
    ok &= (c2 == c0);

    printf("%s: one manifest, symmetric delete, replay-safe, fully regenerable\n", ok ? "PASS" : "FAIL");
    cudaFree(d); cudaFree(dman); cudaFree(acc); cudaFreeHost(host); cudaFreeHost(audit);
    return ok ? 0 : 1;
}
