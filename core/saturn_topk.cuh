// saturn_topk.cuh — resident fp16 vectors in SaAssist slots + GPU brute-force top-k (roadmap 1+2)
//
//  Vectors are L2-normalised at ingest, so cosine == dot. Layout: 1 MB slot = floor(slot/vbytes) vectors
//  (768-dim fp16 = 1536 B -> 682/slot), vector id i lives at slot i/vpc, offset (i%vpc)*vbytes.
//  Append-only log on disk is the source of truth; VRAM is a resident copy rebuilt by sv_open_log().
//  Log: header {magic 'SVL1', dim} then records {u64 key, dim x fp16}. A torn tail record (crash mid-write)
//  is dropped and truncated on load. Query: only q (dim*4 B) goes in, K candidates per block come out.
//  Math is fp32 on purpose (fp16 ALU is ~1/64 rate on Pascal). Not thread-safe (same contract as SaAssist).
#pragma once
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <algorithm>
#include <cuda_fp16.h>
#ifdef _WIN32
#include <io.h>
#else
#include <unistd.h>
#endif
#include "saturn_assist.h"
#include "satree_remote.h"            // sr_mix (synthetic data only)

#define SV_DIM_MAX  1024
#define SV_K_MAX    32
#define SV_BLOCKS   128               // partial top-k blocks; host merges SV_BLOCKS*k candidates
#define SV_NONE     0xFFFFFFFFu
#define SV_MAGIC    0x314C5653u       // "SVL1"

struct SvCand { float v; uint32_t id; };

struct SaVec {
    SaAssist *a; uint32_t dim, vpc, n, cap; size_t vbytes;
    uint64_t *keys;                    // host: id -> key
    float *d_scores, *d_q; SvCand *d_cand, *h_cand;
    FILE *log; uint64_t torn_bytes;    // torn_bytes: tail dropped by the last load
};

// ---------------- device ----------------
__host__ __device__ static inline float sv_synth_val(uint64_t seed, uint32_t id, uint32_t i) {
    uint64_t h = sr_mix(seed ^ ((uint64_t)id * 0xD6E8FEB86659FD93ULL) ^ ((uint64_t)i << 40));
    return (float)(int32_t)(h >> 32) * (1.0f / 2147483648.0f);
}
__device__ __forceinline__ void sv_argmax_warp(float &v, uint32_t &id) {
    for (int o = 16; o; o >>= 1) {
        float ov = __shfl_xor_sync(0xffffffffu, v, o); uint32_t oi = __shfl_xor_sync(0xffffffffu, id, o);
        if (ov > v || (ov == v && oi < id)) { v = ov; id = oi; }
    }
}
// one warp per vector: coalesced half2 reads, query in shared memory
__global__ void sv_scores(const uint8_t *base, size_t slot_sz, uint32_t vpc, size_t vbytes,
                          uint32_t dim, uint32_t n, const float *q, float *out) {
    extern __shared__ float2 sq2[];
    for (uint32_t i = threadIdx.x; i < dim / 2; i += blockDim.x) sq2[i] = ((const float2 *)q)[i];
    __syncthreads();
    uint32_t lane = threadIdx.x & 31, v = blockIdx.x * (blockDim.x >> 5) + (threadIdx.x >> 5);
    if (v >= n) return;                                    // whole warp exits together
    const __half2 *p = (const __half2 *)(base + (size_t)(v / vpc) * slot_sz + (size_t)(v % vpc) * vbytes);
    float s = 0;
    for (uint32_t j = lane; j < dim / 2; j += 32) { float2 f = __half22float2(p[j]); s += f.x * sq2[j].x + f.y * sq2[j].y; }
    for (int o = 16; o; o >>= 1) s += __shfl_xor_sync(0xffffffffu, s, o);
    if (!lane) out[v] = s;
}
// each block owns a slice of scores and extracts its top-k by k rounds of block-argmax (scratch is modified)
__global__ void sv_topk_part(float *sc, uint32_t n, uint32_t k, SvCand *out) {
    __shared__ float wv[32]; __shared__ uint32_t wi[32]; __shared__ uint32_t win;
    const uint32_t B = gridDim.x, per = (n + B - 1) / B, s = blockIdx.x * per, e = min(n, s + per);
    const uint32_t lane = threadIdx.x & 31, wid = threadIdx.x >> 5, nw = blockDim.x >> 5;
    float best = -INFINITY; uint32_t bi = SV_NONE;
    for (uint32_t i = s + threadIdx.x; i < e; i += blockDim.x) if (sc[i] > best) { best = sc[i]; bi = i; }
    for (uint32_t r = 0; r < k; r++) {
        float v = best; uint32_t id = bi;
        sv_argmax_warp(v, id);
        if (!lane) { wv[wid] = v; wi[wid] = id; }
        __syncthreads();
        if (wid == 0) {
            v = lane < nw ? wv[lane] : -INFINITY; id = lane < nw ? wi[lane] : SV_NONE;
            sv_argmax_warp(v, id);
            if (!lane) { out[blockIdx.x * k + r].v = v; out[blockIdx.x * k + r].id = id; win = id; }
        }
        __syncthreads();
        if (win != SV_NONE && bi == win) {                   // owner removes it and rescans its own elements
            sc[bi] = -INFINITY; best = -INFINITY; bi = SV_NONE;
            for (uint32_t i = s + threadIdx.x; i < e; i += blockDim.x) if (sc[i] > best) { best = sc[i]; bi = i; }
        }
        __syncthreads();
    }
}
// synthetic unit vectors straight into VRAM (bench/test aid): value = f(seed, id, i), then normalised
__global__ void sv_synth(uint8_t *base, size_t slot_sz, uint32_t vpc, size_t vbytes, uint32_t dim, uint32_t n, uint64_t seed) {
    uint32_t lane = threadIdx.x & 31, v = blockIdx.x * (blockDim.x >> 5) + (threadIdx.x >> 5);
    if (v >= n) return;
    __half2 *p = (__half2 *)(base + (size_t)(v / vpc) * slot_sz + (size_t)(v % vpc) * vbytes);
    float ss = 0;
    for (uint32_t j = lane; j < dim / 2; j += 32) { float x = sv_synth_val(seed, v, 2 * j), y = sv_synth_val(seed, v, 2 * j + 1); ss += x * x + y * y; }
    for (int o = 16; o; o >>= 1) ss += __shfl_xor_sync(0xffffffffu, ss, o);
    float inv = rsqrtf(ss);
    for (uint32_t j = lane; j < dim / 2; j += 32)
        p[j] = __floats2half2_rn(sv_synth_val(seed, v, 2 * j) * inv, sv_synth_val(seed, v, 2 * j + 1) * inv);
}

// ---------------- host ----------------
static inline int sv_normalize_half(const float *in, __half *out, uint32_t dim) {
    double s = 0; for (uint32_t i = 0; i < dim; i++) s += (double)in[i] * in[i];
    if (!(s > 0) || !std::isfinite(s)) return SA_ERR_ARG;
    float inv = (float)(1.0 / std::sqrt(s));
    for (uint32_t i = 0; i < dim; i++) out[i] = __float2half(in[i] * inv);
    return SA_OK;
}
static inline void sv_free(SaVec *v) {
    if (!v) return;
    if (v->log) fclose(v->log);
    if (v->a) { SA_ENTER(v->a); if (v->d_scores) cudaFree(v->d_scores); if (v->d_q) cudaFree(v->d_q); if (v->d_cand) cudaFree(v->d_cand); SA_LEAVE(); }
    free(v->keys); free(v->h_cand);
    memset(v, 0, sizeof *v);
}
// `a` must be a store with no mirror (sync_bytes = 0) whose slot_sz holds at least one vector
static inline int sv_init(SaVec *v, SaAssist *a, uint32_t dim) {
    if (!v || !a || a->magic != SA_MAGIC || dim == 0 || dim % 2 || dim > SV_DIM_MAX) return SA_ERR_ARG;
    memset(v, 0, sizeof *v);
    v->a = a; v->dim = dim; v->vbytes = (size_t)dim * 2; v->vpc = (uint32_t)(a->slot_sz / v->vbytes);
    if (!v->vpc) return SA_ERR_SIZE;
    v->cap = a->n_slots * v->vpc;
    v->keys = (uint64_t *)malloc((size_t)v->cap * 8); v->h_cand = (SvCand *)malloc(SV_BLOCKS * SV_K_MAX * sizeof(SvCand));
    SA_ENTER(a);
    bool ok = v->keys && v->h_cand
        && cudaMalloc((void **)&v->d_scores, (size_t)v->cap * 4) == cudaSuccess
        && cudaMalloc((void **)&v->d_q, (size_t)dim * 4) == cudaSuccess
        && cudaMalloc((void **)&v->d_cand, SV_BLOCKS * SV_K_MAX * sizeof(SvCand)) == cudaSuccess;
    SA_LEAVE();
    if (!ok) { sv_free(v); return SA_ERR_OOM; }
    return SA_OK;
}

static inline int sv_flush(SaVec *v) {
    if (!v || !v->log) return SA_ERR_ARG;
    if (fflush(v->log)) return SA_ERR_ARG;
#ifdef _WIN32
    _commit(_fileno(v->log));
#else
    fsync(fileno(v->log));
#endif
    return SA_OK;
}
// log first (source of truth), then the resident copy. On a VRAM error the record is still durable.
static inline int sv_add(SaVec *v, uint64_t key, const float *vec) {
    if (!v || !v->a || !vec) return SA_ERR_ARG;
    if (v->n >= v->cap) return SA_ERR_OOM;
    __half h[SV_DIM_MAX];
    int rc = sv_normalize_half(vec, h, v->dim); if (rc) return rc;
    if (v->log && (fwrite(&key, 8, 1, v->log) != 1 || fwrite(h, v->vbytes, 1, v->log) != 1)) return SA_ERR_ARG;
    rc = sa_slot_write(v->a, v->n / v->vpc, (size_t)(v->n % v->vpc) * v->vbytes, h, v->vbytes);
    if (rc != SA_OK) return rc;
    v->keys[v->n++] = key;
    return SA_OK;
}

// open (or create) the log; an existing log is loaded into VRAM chunk by chunk. Returns records loaded or <0.
static inline int64_t sv_open_log(SaVec *v, const char *path) {
    if (!v || !path || v->n) return SA_ERR_ARG;
    const size_t rec = 8 + v->vbytes; uint64_t nrec = 0;
    FILE *f = fopen(path, "rb");
    if (!f) {
        f = fopen(path, "wb"); if (!f) return SA_ERR_ARG;
        uint32_t hd[2] = { SV_MAGIC, v->dim }; fwrite(hd, 8, 1, f); fclose(f);
    } else {
        uint32_t hd[2];
        if (fread(hd, 8, 1, f) != 1 || hd[0] != SV_MAGIC || hd[1] != v->dim) { fclose(f); return SA_ERR_ARG; }
        _fseeki64(f, 0, SEEK_END); uint64_t sz = (uint64_t)_ftelli64(f) - 8;
        nrec = sz / rec; v->torn_bytes = sz % rec;
        if (nrec > v->cap) { fclose(f); return SA_ERR_OOM; }
        _fseeki64(f, 8, SEEK_SET);
        uint8_t *stage = (uint8_t *)malloc(v->a->slot_sz);
        if (!stage) { fclose(f); return SA_ERR_OOM; }
        while (v->n < nrec) {
            uint32_t cnt = (uint32_t)std::min<uint64_t>(v->vpc, nrec - v->n);
            for (uint32_t i = 0; i < cnt; i++)
                if (fread(&v->keys[v->n + i], 8, 1, f) != 1 || fread(stage + (size_t)i * v->vbytes, v->vbytes, 1, f) != 1) { free(stage); fclose(f); return SA_ERR_ARG; }
            int rc = sa_slot_write(v->a, v->n / v->vpc, 0, stage, (size_t)cnt * v->vbytes);
            if (rc != SA_OK) { free(stage); fclose(f); return rc; }
            v->n += cnt;
        }
        free(stage); fclose(f);
        if (v->torn_bytes) {                                // drop partial tail so later appends stay aligned
            FILE *t = fopen(path, "r+b");
            if (t) {
#ifdef _WIN32
                _chsize_s(_fileno(t), (__int64)(8 + nrec * rec));
#else
                ftruncate(fileno(t), (off_t)(8 + nrec * rec));
#endif
                fclose(t);
            }
        }
    }
    v->log = fopen(path, "ab");
    return v->log ? (int64_t)nrec : SA_ERR_ARG;
}

// bench/test aid: fill [0,n) with synthetic unit vectors directly in VRAM (no log); keys[i] = i
static inline int sv_fill_synth(SaVec *v, uint64_t seed, uint32_t n) {
    if (!v || n > v->cap) return SA_ERR_ARG;
    SA_ENTER(v->a);
    sv_synth<<<(n + 7) / 8, 256>>>(v->a->d_base, v->a->slot_sz, v->vpc, v->vbytes, v->dim, n, seed);
    cudaError_t e = cudaDeviceSynchronize();
    SA_LEAVE();
    if (e != cudaSuccess) return SA_ERR_CUDA;
    for (uint32_t i = 0; i < n; i++) v->keys[i] = i;
    v->n = n;
    return SA_OK;
}

// top-k by cosine. q is normalised here. Returns hits (<=k) or <0. keys/scores sorted best first.
static inline int sv_topk(SaVec *v, const float *q, uint32_t k, uint64_t *keys, float *scores) {
    if (!v || !v->a || !q || !keys || !scores || k == 0 || k > SV_K_MAX) return SA_ERR_ARG;
    if (!v->n) return 0;
    float qn[SV_DIM_MAX]; double s = 0;
    for (uint32_t i = 0; i < v->dim; i++) s += (double)q[i] * q[i];
    if (!(s > 0)) return SA_ERR_ARG;
    float inv = (float)(1.0 / std::sqrt(s));
    for (uint32_t i = 0; i < v->dim; i++) qn[i] = q[i] * inv;

    SA_ENTER(v->a);
    cudaError_t e = cudaMemcpy(v->d_q, qn, (size_t)v->dim * 4, cudaMemcpyHostToDevice);
    if (e == cudaSuccess) {
        sv_scores<<<(v->n + 7) / 8, 256, (size_t)v->dim * 4>>>(v->a->d_base, v->a->slot_sz, v->vpc, v->vbytes, v->dim, v->n, v->d_q, v->d_scores);
        sv_topk_part<<<SV_BLOCKS, 256>>>(v->d_scores, v->n, k, v->d_cand);
        e = cudaMemcpy(v->h_cand, v->d_cand, (size_t)SV_BLOCKS * k * sizeof(SvCand), cudaMemcpyDeviceToHost);
        if (e == cudaSuccess) e = cudaGetLastError();
    }
    SA_LEAVE();
    if (e != cudaSuccess) return sa_fail(v->a, SA_ERR_CUDA);

    uint32_t m = 0; SvCand *c = v->h_cand;
    for (uint32_t i = 0; i < SV_BLOCKS * k; i++) if (c[i].id != SV_NONE) c[m++] = c[i];
    uint32_t h = std::min(k, m);
    std::partial_sort(c, c + h, c + m, [](const SvCand &x, const SvCand &y) { return x.v > y.v || (x.v == y.v && x.id < y.id); });
    for (uint32_t i = 0; i < h; i++) { keys[i] = v->keys[c[i].id]; scores[i] = c[i].v; }
    return (int)h;
}
