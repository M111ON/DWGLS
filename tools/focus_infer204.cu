/* focus_infer204.cu - Stage3 assembled CUDA runner (DWGLS-native-fs).
 *
 * The loop, in owner terms:
 *   CPU (1 part) reads the blueprint once and CHOOSES blocks by label
 *   (geo_focus_traits.h plan). On a cache miss the block - any exact
 *   byte size, NOT rounded to 20736 - is uploaded into a VRAM slot
 *   chosen by the pure-CPU policy in geo_focus_cache.h (LRU, pinned
 *   slots never evicted). On a hit nothing crosses PCIe.
 *   GPU (12 parts) computes on the resident slot. The result returns
 *   in the canonical 20736-byte box and disk just opens that slot
 *   and places the bytes (zero processing).
 *   Optional prefetch: next step's blocks are placed during the
 *   current step's compute stream (owner glasses: neighbors known).
 *
 * Policy is verified separately: core/geo_focus_cache.h replay matches
 * the round195 CUDA prototype exactly (K176 miss=958; K352 rep0
 * hit=1612 miss=500 bytes=3300.95MB). This runner only executes it.
 *
 * Usage: focus_infer204.exe <src_field> <out_field_copy> <blueprint> <plan> <K> [prefetch]
 * blueprint lines: name off size out_box   (round199 format)
 * plan lines:      step out_box n ids...   (round199 format)
 */
#include <windows.h>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <cuda_runtime.h>
#include "geo_focus_traits.h"
#include "geo_focus_cache.h"

#define MAX_BLOCKS 64
#define MAX_STEPS 16
#define FOLD_A 3u
#define FOLD_B 7u

typedef struct { char name[64]; uint64_t off; uint32_t size; uint32_t out_box; } Block;

__global__ void fold_kernel(const uint32_t *__restrict__ p, size_t n, uint32_t a, uint32_t b,
                            unsigned long long *out) {
    unsigned long long acc = 0;
    size_t i = blockIdx.x * (size_t)blockDim.x + threadIdx.x;
    size_t stride = (size_t)gridDim.x * blockDim.x;
    for (; i < n; i += stride) acc += (unsigned long long)(uint32_t)(p[i] * a + b);
    atomicAdd(out, acc);
}
__global__ void sum_kernel(const uint32_t *__restrict__ p, size_t n, unsigned long long *out) {
    unsigned long long acc = 0;
    size_t i = blockIdx.x * (size_t)blockDim.x + threadIdx.x;
    size_t stride = (size_t)gridDim.x * blockDim.x;
    for (; i < n; i += stride) acc += (unsigned long long)p[i];
    atomicAdd(out, acc);
}
static unsigned long long cpu_fold(const uint8_t *p, size_t bytes) {
    unsigned long long acc = 0;
    for (size_t i = 0; i < bytes / 4; i++)
        acc += (unsigned long long)(uint32_t)(((const uint32_t *)p)[i] * FOLD_A + FOLD_B);
    return acc;
}
static unsigned long long cpu_sum(const uint8_t *p, size_t bytes) {
    unsigned long long acc = 0;
    for (size_t i = 0; i < bytes / 4; i++) acc += ((const uint32_t *)p)[i];
    return acc;
}
typedef struct { int step; uint32_t out_box; int n; int ids[MAX_BLOCKS]; } PlanStep;

static Block g_blocks[MAX_BLOCKS];
static uint8_t *g_pool; static uint32_t g_slot_bytes; static const uint8_t *g_src;
static cudaStream_t g_stream;

static cudaError_t upload_block(uint32_t id, uint32_t slot)
{
    return cudaMemcpyAsync(g_pool + (size_t)slot * g_slot_bytes,
                           g_src + g_blocks[id].off, g_blocks[id].size,
                           cudaMemcpyHostToDevice, g_stream);
}

int main(int argc, char **argv) {
    if (argc < 6) { printf("usage: %s <src> <out_copy> <blueprint> <plan> <K> [prefetch]\n", argv[0]); return 2; }
    const char *src_path = argv[1], *out_path = argv[2];
    int K = atoi(argv[5]);
    int do_prefetch = argc > 6 && strcmp(argv[6], "prefetch") == 0;
    static Block blocks[MAX_BLOCKS]; int nb = 0;
    FILE *f = fopen(argv[3], "r");
    if (!f) { printf("cannot open blueprint %s\n", argv[3]); return 2; }
    while (fscanf(f, "%63s %llu %u %u", blocks[nb].name,
                  (unsigned long long *)&blocks[nb].off, &blocks[nb].size, &blocks[nb].out_box) == 4) {
        if (++nb >= MAX_BLOCKS) break;
    }
    fclose(f);
    static PlanStep plan[MAX_STEPS]; int nsteps = 0;
    f = fopen(argv[4], "r");
    if (!f) { printf("cannot open plan %s\n", argv[4]); return 2; }
    while (nsteps < MAX_STEPS) {
        int step, n;
        if (fscanf(f, "%d %u %d", &step, &plan[nsteps].out_box, &n) != 3) break;
        plan[nsteps].step = step; plan[nsteps].n = n;
        for (int i = 0; i < n; i++) if (fscanf(f, "%d", &plan[nsteps].ids[i]) != 1) { plan[nsteps].n = i; break; }
        nsteps++;
    }
    fclose(f);
    uint32_t max_size = 0;
    for (int i = 0; i < nb; i++) if (blocks[i].size > max_size) max_size = blocks[i].size;
    g_blocks[0] = blocks[0]; memcpy(g_blocks, blocks, sizeof(Block) * nb);
    printf("blueprint: %d blocks (max %u B); plan: %d steps; K=%d slots; prefetch=%s\n",
           nb, max_size, nsteps, K, do_prefetch ? "yes" : "no");

    cudaError_t e = cudaSetDevice(0);
    if (e != cudaSuccess) { printf("cudaSetDevice: %s\n", cudaGetErrorString(e)); return 1; }
    HANDLE hf = CreateFileA(src_path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (hf == INVALID_HANDLE_VALUE) { printf("open src fail\n"); return 1; }
    LARGE_INTEGER fsz; GetFileSizeEx(hf, &fsz);
    HANDLE hm = CreateFileMappingA(hf, NULL, PAGE_READONLY, 0, 0, NULL);
    const uint8_t *src = (const uint8_t *)MapViewOfFile(hm, FILE_MAP_READ, 0, 0, 0);
    if (!src) { printf("map src fail\n"); return 1; }
    g_src = src;
    uint64_t src_bytes = (uint64_t)fsz.QuadPart;
    e = cudaHostRegister((void *)src, (size_t)src_bytes, cudaHostRegisterPortable | cudaHostRegisterReadOnly);
    if (e != cudaSuccess) cudaGetLastError();
    FILE *fo = fopen(out_path, "r+b");
    if (!fo) { printf("cannot open out copy %s\n", out_path); return 1; }
    _fseeki64(fo, 0, SEEK_END);
    if ((uint64_t)_ftelli64(fo) < src_bytes) { printf("out copy too small\n"); return 1; }

    g_slot_bytes = max_size;
    e = cudaMalloc(&g_pool, (size_t)K * g_slot_bytes);
    if (e != cudaSuccess) { printf("cudaMalloc pool failed: %s\n", cudaGetErrorString(e)); return 1; }
    printf("VRAM pool: K=%d slots x %u B = %.1f MiB\n", K, g_slot_bytes, (double)K * g_slot_bytes / 1048576.0);
    cudaStreamCreate(&g_stream);
    unsigned long long *d_res = NULL; cudaMalloc(&d_res, (MAX_BLOCKS + 1) * sizeof(unsigned long long));
    uint8_t *d_box = NULL; cudaMalloc(&d_box, GEO_FIELD_BOX_BYTES);

    static GeoFocusCache cache;
    geo_fc_init(&cache, (uint32_t)K, (uint32_t)nb);

    int total_ok = 0, total_checks = 0;
    double tot_up = 0, tot_cmp = 0, tot_wr = 0;
    for (int st = 0; st < nsteps; st++) {
        PlanStep *ps = &plan[st];
        /* CPU chooser: traits plan for this step (exact bytes, any size) */
        GeoFocusEntry entries[MAX_BLOCKS];
        for (int i = 0; i < nb; i++) {
            entries[i].id = (uint32_t)i; entries[i].addr = blocks[i].off;
            entries[i].size = blocks[i].size; entries[i].type_id = 0;
            entries[i].tier_digit = GEO_D4; entries[i].registered = 0;
            entries[i].pinned = 0; entries[i].reserved = 0;
        }
        GeoFocusPlan gp; geo_focus_plan_init(&gp, entries, (uint32_t)nb);
        for (int i = 0; i < ps->n; i++)
            if (geo_focus_plan_add(&gp, (uint32_t)ps->ids[i]) != 0) { printf("plan add fail step %d\n", st); return 1; }

        auto t0 = std::chrono::steady_clock::now();
        uint64_t up_bytes = 0;
        /* compute is launched per block right after its upload, on the
           same stream: a later block may evict this slot, but the fold
           kernel is already queued ahead of that upload, so it reads
           the right bytes. (Batch-upload-then-compute broke at K<step.) */
        static unsigned long long h_res[MAX_BLOCKS];
        for (int i = 0; i < ps->n; i++) {
            uint32_t id = (uint32_t)ps->ids[i];
            GeoFCResult r = geo_fc_access(&cache, id, blocks[id].size);
            if (r.refused) { printf("slot refused (all pinned) block %u\n", id); return 1; }
            if (!r.hit) { e = upload_block(id, r.slot); if (e != cudaSuccess) { printf("H2D err %s\n", cudaGetErrorString(e)); return 1; } up_bytes += blocks[id].size; }
            uint32_t nwords = blocks[id].size / 4;
            cudaMemsetAsync(d_res + id, 0, sizeof(unsigned long long), g_stream);
            unsigned grid = (nwords + 255) / 256; if (grid > 512) grid = 512;
            fold_kernel<<<grid, 256, 0, g_stream>>>((const uint32_t *)(g_pool + (size_t)r.slot * g_slot_bytes),
                                                    nwords, FOLD_A, FOLD_B, d_res + id);
            cudaMemcpyAsync(&h_res[id], d_res + id, sizeof(unsigned long long), cudaMemcpyDeviceToHost, g_stream);
        }
        cudaStreamSynchronize(g_stream);
        auto t1 = t0;
        double up_ms = 0;
        (void)up_ms; (void)t1;

        /* optional prefetch: place next step's missing blocks now.
           Uploads queue behind this step's kernels on the same stream,
           so placement is early but not overlapped (no second stream). */
        if (do_prefetch && st + 1 < nsteps) {
            PlanStep *nx = &plan[st + 1];
            for (int i = 0; i < nx->n; i++) {
                uint32_t id = (uint32_t)nx->ids[i];
                if (cache.block_slot[id] < 0) {
                    GeoFCResult r = geo_fc_prefetch(&cache, id, blocks[id].size);
                    if (!r.refused && !r.hit) upload_block(id, r.slot);
                }
            }
            cudaStreamSynchronize(g_stream);
        }
        auto t1b = std::chrono::steady_clock::now();
        up_ms = std::chrono::duration<double, std::milli>(t1b - t0).count();
        t1 = t1b;
        cudaStreamSynchronize(g_stream);
        e = cudaGetLastError();
        if (e != cudaSuccess) { printf("compute err %s\n", cudaGetErrorString(e)); return 1; }
        auto t2 = std::chrono::steady_clock::now();
        double cmp_ms = std::chrono::duration<double, std::milli>(t2 - t1).count();

        int ok = 1;
        for (int i = 0; i < ps->n; i++) {
            uint32_t id = (uint32_t)ps->ids[i];
            unsigned long long cr = cpu_fold(src + blocks[id].off, blocks[id].size);
            total_checks++;
            if (cr == h_res[id]) total_ok++; else { ok = 0; printf("  MISMATCH block %u gpu=%llu cpu=%llu\n", id, h_res[id], cr); }
        }

        /* canonical 20736 box at the planned out_box; disk places raw */
        static uint8_t box[GEO_FIELD_BOX_BYTES];
        memset(box, 0, sizeof(box)); memcpy(box, "FI204BOX", 8);
        uint32_t ver = 1, step32 = (uint32_t)ps->step, nblk = (uint32_t)ps->n, resv = 0;
        memcpy(box + 8, &ver, 4); memcpy(box + 12, &step32, 4);
        memcpy(box + 16, &nblk, 4); memcpy(box + 20, &resv, 4);
        for (int i = 0; i < ps->n; i++) {
            uint32_t id = (uint32_t)ps->ids[i];
            uint8_t *r = box + 64 + i * 16;
            memcpy(r, &id, 4); memcpy(r + 4, &blocks[id].size, 4); memcpy(r + 8, &h_res[id], 8);
        }
        uint64_t out_off = (uint64_t)ps->out_box * GEO_FIELD_BOX_BYTES;
        _fseeki64(fo, (long long)out_off, SEEK_SET);
        size_t wr = fwrite(box, 1, GEO_FIELD_BOX_BYTES, fo); fflush(fo);
        auto t3 = std::chrono::steady_clock::now();
        double wr_ms = std::chrono::duration<double, std::milli>(t3 - t2).count();
        if (wr != GEO_FIELD_BOX_BYTES) { printf("box write fail\n"); return 1; }

        static uint8_t rb[GEO_FIELD_BOX_BYTES];
        FILE *fr = fopen(out_path, "rb");
        _fseeki64(fr, (long long)out_off, SEEK_SET);
        size_t rd = fread(rb, 1, GEO_FIELD_BOX_BYTES, fr); fclose(fr);
        int disk_ok = (rd == GEO_FIELD_BOX_BYTES && memcmp(rb, box, GEO_FIELD_BOX_BYTES) == 0);
        cudaMemcpyAsync(d_box, rb, GEO_FIELD_BOX_BYTES, cudaMemcpyHostToDevice, g_stream);
        cudaMemsetAsync(d_res + MAX_BLOCKS, 0, sizeof(unsigned long long), g_stream);
        sum_kernel<<<64, 256, 0, g_stream>>>((const uint32_t *)d_box, GEO_FIELD_BOX_BYTES / 4, d_res + MAX_BLOCKS);
        unsigned long long gsum = 0;
        cudaMemcpyAsync(&gsum, d_res + MAX_BLOCKS, sizeof(gsum), cudaMemcpyDeviceToHost, g_stream);
        cudaStreamSynchronize(g_stream);
        int view_ok = (gsum == cpu_sum(rb, GEO_FIELD_BOX_BYTES));

        printf("step %d: blocks=%d uploaded=%llu B (upload+compute %.3f ms) hits=%llu miss=%llu; box@%llu %.3f ms; fold=%s disk=%s view=%s\n",
               ps->step, ps->n, (unsigned long long)up_bytes, up_ms,
               (unsigned long long)cache.hits, (unsigned long long)cache.misses,
               (unsigned long long)ps->out_box, wr_ms,
               ok ? "OK" : "BAD", disk_ok ? "OK" : "BAD", view_ok ? "OK" : "BAD");
        if (!ok || !disk_ok || !view_ok) { printf("FAIL step %d\n", ps->step); return 3; }
        tot_up += up_ms; tot_cmp += cmp_ms; tot_wr += wr_ms;
    }
    uint64_t active = geo_fc_active_bytes(&cache, g_slot_bytes);
    printf("SUMMARY: K=%d active_VRAM=%.2f MiB uploaded=%llu B hits=%llu misses=%llu (reuse pays only on miss)\n",
           K, active / 1048576.0, (unsigned long long)cache.bytes_uploaded,
           (unsigned long long)cache.hits, (unsigned long long)cache.misses);
    printf("RESULT: %s - fold GPU==CPU %d/%d; upload+compute %.3f ms writes %.3f ms (compute split not timed, kernels queued per block)\n",
           total_ok == total_checks ? "PASS" : "FAIL", total_ok, total_checks, tot_up, tot_wr);
    return total_ok == total_checks ? 0 : 3;
}
