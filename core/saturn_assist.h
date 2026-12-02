/* saturn_assist.h — Saturn-Ring "Assist" variant (2026-12-02)
 *
 * VRAM of a SPARE GPU used as an extension of host DRAM.
 *  - Payload slots in VRAM of `dev` (fixed radii, FIFO ring replacement,
 *    no bump-alloc / holes / compact — same invariants as saturn_ring).
 *  - Named API (sa_put/sa_get): cache-style, FIFO-evicts when full.
 *  - Raw slot API (sa_slot_*): caller owns slot allocation, NO eviction
 *    (used by winfsp_vramfs so filesystem data is never silently dropped).
 *  - Sync window: first `sync_n` slots mirrored to DRAM (~sync_bytes).
 *
 * Not thread-safe (caller serializes). Volatile only.
 * Build: gcc -O2 -I. -I<cuda>/include t.c -L<cuda>/lib/x64 -lcudart -lm
 */
#ifndef SATURN_ASSIST_H
#define SATURN_ASSIST_H

#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <cuda_runtime.h>
#include "satree.h"

#define SA_MAGIC     0x53414153u
#define SA_NAME_MAX  64
#define SA_RESERVE   ((size_t)256 << 20)
#define SA_SYNC_1GB  ((size_t)1 << 30)

enum { SA_OK = 0, SA_ERR_ARG = -1, SA_ERR_SIZE = -2, SA_ERR_CUDA = -3,
       SA_ERR_OOM = -4, SA_ERR_MISS = -5, SA_ERR_NOMIRROR = -6 };

typedef struct {
    uint32_t magic;
    int      dev, faulted, pinned;
    size_t   slot_sz;
    uint32_t n_slots, cursor, used;
    uint8_t *d_base;
    char     (*name)[SA_NAME_MAX];
    uint32_t *len;
    uint64_t *hash;
    int32_t  *hnext;
    int32_t  *bucket;
    uint32_t  n_buckets;
    uint32_t sync_n;
    uint8_t *h_mirror;
    char     (*m_name)[SA_NAME_MAX];
    uint32_t *m_len;
    int      mirror_valid;
    StDirty  dirty;            /* window slots changed since last sync (addr = slot idx) */
    uint64_t sync_bytes_last;
    uint64_t hit, miss, evict;
} SaAssist;

static inline uint64_t sa_hash(const char *s) {
    uint64_t h = 1469598103934665603ULL;
    while (*s) { h ^= (uint8_t)*s++; h *= 1099511628211ULL; }
    return h;
}

/* never disturb the caller's current device */
#define SA_ENTER(a) int _prev = 0; cudaGetDevice(&_prev); cudaSetDevice((a)->dev)
#define SA_LEAVE()  cudaSetDevice(_prev)

static inline int sa_fail(SaAssist *a, int rc) { a->faulted = 1; return rc; }

static inline void sa_unlink(SaAssist *a, uint32_t i) {
    int32_t *p = &a->bucket[a->hash[i] % a->n_buckets];
    while (*p >= 0) {
        if ((uint32_t)*p == i) { *p = a->hnext[i]; break; }
        p = &a->hnext[*p];
    }
    a->hnext[i] = -1;
}
static inline void sa_link(SaAssist *a, uint32_t i) {
    int32_t *b = &a->bucket[a->hash[i] % a->n_buckets];
    a->hnext[i] = *b; *b = (int32_t)i;
}
static inline int32_t sa_find(SaAssist *a, const char *name) {
    uint64_t h = sa_hash(name);
    for (int32_t i = a->bucket[h % a->n_buckets]; i >= 0; i = a->hnext[i])
        if (a->hash[i] == h && strncmp(a->name[i], name, SA_NAME_MAX) == 0) return i;
    return -1;
}

static inline void sa_free(SaAssist *a) {
    if (!a || a->magic != SA_MAGIC) return;
    int prev = 0; cudaGetDevice(&prev); cudaSetDevice(a->dev);
    if (a->d_base) cudaFree(a->d_base);
    cudaSetDevice(prev);
    if (a->h_mirror) { if (a->pinned) cudaFreeHost(a->h_mirror); else free(a->h_mirror); }
    free(a->name); free(a->len); free(a->hash); free(a->hnext); free(a->bucket);
    free(a->m_name); free(a->m_len);
    memset(a, 0, sizeof *a);
}

/* vram_bytes==0 -> auto (free - SA_RESERVE). sync_bytes==0 -> no mirror. */
static inline int sa_init(SaAssist *a, int dev, size_t vram_bytes,
                          size_t slot_sz, size_t sync_bytes) {
    if (!a || slot_sz == 0) return SA_ERR_ARG;
    memset(a, 0, sizeof *a);
    a->dev = dev; a->slot_sz = slot_sz;

    int ndev = 0;
    if (cudaGetDeviceCount(&ndev) != cudaSuccess || dev < 0 || dev >= ndev) return SA_ERR_CUDA;

    SA_ENTER(a);
    size_t fr = 0, tot = 0;
    if (cudaMemGetInfo(&fr, &tot) != cudaSuccess) { SA_LEAVE(); return SA_ERR_CUDA; }
    size_t avail = fr > SA_RESERVE ? fr - SA_RESERVE : 0;
    if (vram_bytes == 0 || vram_bytes > avail) vram_bytes = avail;
    a->n_slots = (uint32_t)(vram_bytes / slot_sz);
    if (a->n_slots == 0) { SA_LEAVE(); return SA_ERR_OOM; }
    a->sync_n = (uint32_t)(sync_bytes / slot_sz);
    if (a->sync_n > a->n_slots) a->sync_n = a->n_slots;
    if (a->sync_n > ST_N) a->sync_n = ST_N;          /* window = at most the 2304-cell table */
    st_dirty_init(&a->dirty, a->sync_n);

    if (cudaMalloc((void **)&a->d_base, (size_t)a->n_slots * slot_sz) != cudaSuccess) {
        SA_LEAVE(); a->magic = SA_MAGIC; sa_free(a); return SA_ERR_OOM;
    }
    SA_LEAVE();

    a->n_buckets = a->n_slots * 2 + 1;
    a->name   = (char (*)[SA_NAME_MAX])calloc(a->n_slots, SA_NAME_MAX);
    a->len    = (uint32_t *)calloc(a->n_slots, sizeof(uint32_t));
    a->hash   = (uint64_t *)calloc(a->n_slots, sizeof(uint64_t));
    a->hnext  = (int32_t *)malloc(a->n_slots * sizeof(int32_t));
    a->bucket = (int32_t *)malloc(a->n_buckets * sizeof(int32_t));
    if (!a->name || !a->len || !a->hash || !a->hnext || !a->bucket) {
        a->magic = SA_MAGIC; sa_free(a); return SA_ERR_OOM;
    }
    for (uint32_t i = 0; i < a->n_slots; i++) a->hnext[i] = -1;
    for (uint32_t i = 0; i < a->n_buckets; i++) a->bucket[i] = -1;

    if (a->sync_n) {
        size_t mb = (size_t)a->sync_n * slot_sz;
        if (cudaHostAlloc((void **)&a->h_mirror, mb, cudaHostAllocDefault) == cudaSuccess)
            a->pinned = 1;
        else { cudaGetLastError(); a->h_mirror = (uint8_t *)malloc(mb); a->pinned = 0; }
        a->m_name = (char (*)[SA_NAME_MAX])calloc(a->sync_n, SA_NAME_MAX);
        a->m_len  = (uint32_t *)calloc(a->sync_n, sizeof(uint32_t));
        if (!a->h_mirror || !a->m_name || !a->m_len) {
            a->magic = SA_MAGIC; sa_free(a); return SA_ERR_OOM;
        }
    }
    a->magic = SA_MAGIC;
    return SA_OK;
}

/* ---- raw slot API: caller owns allocation, no name table, no eviction ---- */
static inline int sa_slot_write(SaAssist *a, uint32_t idx, size_t off, const void *src, size_t len) {
    if (!a || a->magic != SA_MAGIC || idx >= a->n_slots || off + len > a->slot_sz) return SA_ERR_ARG;
    if (a->faulted) return SA_ERR_CUDA;
    SA_ENTER(a);
    cudaError_t e = cudaMemcpy(a->d_base + (size_t)idx * a->slot_sz + off, src, len, cudaMemcpyHostToDevice);
    if (e == cudaSuccess && idx < a->sync_n) st_mark(&a->dirty, idx);
    SA_LEAVE();
    return e == cudaSuccess ? SA_OK : sa_fail(a, SA_ERR_CUDA);
}
static inline int sa_slot_read(SaAssist *a, uint32_t idx, size_t off, void *dst, size_t len) {
    if (!a || a->magic != SA_MAGIC || idx >= a->n_slots || off + len > a->slot_sz) return SA_ERR_ARG;
    if (a->faulted) return SA_ERR_CUDA;
    SA_ENTER(a);
    cudaError_t e = cudaMemcpy(dst, a->d_base + (size_t)idx * a->slot_sz + off, len, cudaMemcpyDeviceToHost);
    SA_LEAVE();
    return e == cudaSuccess ? SA_OK : sa_fail(a, SA_ERR_CUDA);
}
static inline int sa_slot_zero(SaAssist *a, uint32_t idx, size_t off, size_t len) {
    if (!a || a->magic != SA_MAGIC || idx >= a->n_slots || off + len > a->slot_sz) return SA_ERR_ARG;
    if (a->faulted) return SA_ERR_CUDA;
    SA_ENTER(a);
    cudaError_t e = cudaMemset(a->d_base + (size_t)idx * a->slot_sz + off, 0, len);
    if (e == cudaSuccess && idx < a->sync_n) st_mark(&a->dirty, idx);
    SA_LEAVE();
    return e == cudaSuccess ? SA_OK : sa_fail(a, SA_ERR_CUDA);
}

/* ---- named cache API (FIFO evict) ---- */
static inline int sa_put(SaAssist *a, const char *name, const void *data, size_t sz) {
    if (!a || a->magic != SA_MAGIC || !name || !data) return SA_ERR_ARG;
    if (a->faulted) return SA_ERR_CUDA;
    if (sz == 0 || sz > a->slot_sz) return SA_ERR_SIZE;

    int32_t i = sa_find(a, name);
    if (i < 0) {
        uint32_t v = a->cursor;
        a->cursor = (a->cursor + 1) % a->n_slots;
        if (a->len[v]) { sa_unlink(a, v); a->len[v] = 0; a->used--; a->evict++; }
        strncpy(a->name[v], name, SA_NAME_MAX - 1); a->name[v][SA_NAME_MAX - 1] = 0;
        a->hash[v] = sa_hash(a->name[v]);
        i = (int32_t)v;
        int rc = sa_slot_write(a, (uint32_t)i, 0, data, sz);
        if (rc != SA_OK) return rc;
        a->len[i] = (uint32_t)sz; sa_link(a, (uint32_t)i); a->used++;
        return SA_OK;
    }
    int rc = sa_slot_write(a, (uint32_t)i, 0, data, sz);
    if (rc != SA_OK) return rc;
    a->len[i] = (uint32_t)sz;
    return SA_OK;
}

static inline int64_t sa_get(SaAssist *a, const char *name, void *dst, size_t cap) {
    if (!a || a->magic != SA_MAGIC || !name || !dst) return SA_ERR_ARG;
    if (a->faulted) return SA_ERR_CUDA;
    int32_t i = sa_find(a, name);
    if (i < 0) { a->miss++; return SA_ERR_MISS; }
    if (cap < a->len[i]) return SA_ERR_SIZE;
    int rc = sa_slot_read(a, (uint32_t)i, 0, dst, a->len[i]);
    if (rc != SA_OK) return rc;
    a->hit++;
    return (int64_t)a->len[i];
}

static inline uint8_t *sa_devptr(SaAssist *a, const char *name) {
    if (!a || a->magic != SA_MAGIC || a->faulted) return NULL;
    int32_t i = sa_find(a, name);
    return i < 0 ? NULL : a->d_base + (size_t)i * a->slot_sz;
}

/* pay the sync cost: window slots VRAM -> DRAM mirror */
static inline int sa_snapshot(SaAssist *a) {
    if (!a || a->magic != SA_MAGIC) return SA_ERR_ARG;
    if (!a->sync_n) return SA_ERR_NOMIRROR;
    if (a->faulted) return SA_ERR_CUDA;
    SA_ENTER(a);
    cudaError_t e = cudaMemcpy(a->h_mirror, a->d_base,
                               (size_t)a->sync_n * a->slot_sz, cudaMemcpyDeviceToHost);
    SA_LEAVE();
    if (e != cudaSuccess) return sa_fail(a, SA_ERR_CUDA);
    memcpy(a->m_name, a->name, (size_t)a->sync_n * SA_NAME_MAX);
    memcpy(a->m_len,  a->len,  (size_t)a->sync_n * sizeof(uint32_t));
    a->mirror_valid = 1; st_clear(&a->dirty);
    return SA_OK;
}

/* restore window from DRAM, drop carry slots, clear fault */
static inline int sa_recover(SaAssist *a) {
    if (!a || a->magic != SA_MAGIC) return SA_ERR_ARG;
    if (!a->sync_n || !a->mirror_valid) return SA_ERR_NOMIRROR;
    SA_ENTER(a);
    cudaGetLastError();
    cudaError_t e = cudaMemcpy(a->d_base, a->h_mirror,
                               (size_t)a->sync_n * a->slot_sz, cudaMemcpyHostToDevice);
    SA_LEAVE();
    if (e != cudaSuccess) return sa_fail(a, SA_ERR_CUDA);

    for (uint32_t i = 0; i < a->n_buckets; i++) a->bucket[i] = -1;
    for (uint32_t i = 0; i < a->n_slots; i++) { a->hnext[i] = -1; a->len[i] = 0; }
    a->used = 0;
    for (uint32_t i = 0; i < a->sync_n; i++) {
        if (!a->m_len[i]) continue;
        memcpy(a->name[i], a->m_name[i], SA_NAME_MAX);
        a->len[i] = a->m_len[i];
        a->hash[i] = sa_hash(a->name[i]);
        sa_link(a, i); a->used++;
    }
    a->cursor = a->sync_n % a->n_slots;
    a->faulted = 0; st_clear(&a->dirty);
    return SA_OK;
}

/* window slots changed since the last sync, as sorted (start,len) ranges.
 * This is also the whole message a remote side needs (linear addresses only). */
static inline uint32_t sa_dirty_ranges(const SaAssist *a, StRange *out, uint32_t max) {
    return (a && a->magic == SA_MAGIC) ? st_ranges(&a->dirty, out, max) : 0;
}

/* incremental sync: copy ONLY dirty ranges VRAM -> DRAM mirror.
 * Returns bytes copied (0 if nothing changed) or negative error. */
static inline int64_t sa_sync_dirty(SaAssist *a) {
    if (!a || a->magic != SA_MAGIC) return SA_ERR_ARG;
    if (!a->sync_n) return SA_ERR_NOMIRROR;
    if (a->faulted) return SA_ERR_CUDA;
    StRange rg[ST_N];
    uint32_t k = st_ranges(&a->dirty, rg, ST_N);
    int64_t bytes = 0;
    SA_ENTER(a);
    for (uint32_t i = 0; i < k; i++) {
        size_t off = (size_t)rg[i].start * a->slot_sz, n = (size_t)rg[i].len * a->slot_sz;
        cudaError_t e = cudaMemcpy(a->h_mirror + off, a->d_base + off, n, cudaMemcpyDeviceToHost);
        if (e != cudaSuccess) { SA_LEAVE(); return sa_fail(a, SA_ERR_CUDA); }
        bytes += (int64_t)n;
    }
    SA_LEAVE();
    memcpy(a->m_name, a->name, (size_t)a->sync_n * SA_NAME_MAX);
    memcpy(a->m_len,  a->len,  (size_t)a->sync_n * sizeof(uint32_t));
    a->mirror_valid = 1; st_clear(&a->dirty); a->sync_bytes_last = (uint64_t)bytes;
    return bytes;
}

static inline int sa_verify(SaAssist *a) {
    if (!a || a->magic != SA_MAGIC) return -1;
    if (a->used > a->n_slots) return -2;
    uint32_t cnt = 0;
    for (uint32_t i = 0; i < a->n_slots; i++) {
        if (!a->len[i]) continue;
        cnt++;
        if (a->len[i] > a->slot_sz) return -3;
        if (sa_find(a, a->name[i]) != (int32_t)i) return -4;
    }
    return cnt == a->used ? 0 : -5;
}

#endif
