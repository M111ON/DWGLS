/* satree_remote.h — remote side of satree sync (2026-12-02), roadmap item 3
 *
 * Two sides share ONLY: N, the canonical integer generator (splitmix64), and a patch seed.
 * Handshake : exchange {magic,ver,N,W,probe}. probe = hash of a fixed-seed integer generation of the
 *             whole table, so it proves "both sides really generate the same bytes" (see
 *             experiments/regen-determinism-2026-12-02). Shapes are NOT exchanged: each side only checks
 *             its own shape product == N (st_shape does that).
 * Patch     : header + sorted (start,len) ranges (+ seed). Receiver REGENERATES those cells from
 *             (seed, addr) in its own table, so no cell data crosses the wire.
 * Integer only on purpose: floats differ CPU vs GPU (measured).
 * Pure C, header-only, depends on satree.h.
 */
#ifndef SATREE_REMOTE_H
#define SATREE_REMOTE_H
#include <stdint.h>
#include <string.h>
#include "satree.h"

#ifdef __CUDACC__
#define SR_HD __host__ __device__
#else
#define SR_HD
#endif
#define SR_W            64u            /* words per cell (256 B) */
#define SR_MAGIC        0x31545253u    /* "SRT1" little-endian */
#define SR_VER          1u
#define SR_PROBE_SEED   0x5A7B4E2304ULL
#define SR_HDR_BYTES    20u            /* magic4 n4 seed8 count4 */
#define SR_MAX_RANGES   ST_N

enum { SR_OK = 0, SR_E_MAGIC = -1, SR_E_VER = -2, SR_E_N = -3, SR_E_W = -4, SR_E_PROBE = -5,
       SR_E_SIZE = -6, SR_E_RANGE = -7, SR_E_ORDER = -8, SR_E_CAP = -9, SR_E_ARG = -10 };

SR_HD static inline uint64_t sr_mix(uint64_t x) {
    x += 0x9E3779B97F4A7C15ULL;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ULL;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBULL;
    return x ^ (x >> 31);
}
SR_HD static inline uint32_t sr_word(uint64_t seed, uint32_t addr, uint32_t i) {
    return (uint32_t)(sr_mix(seed ^ ((uint64_t)addr * 0xD6E8FEB86659FD93ULL) ^ ((uint64_t)i << 40)) >> 32);
}
static inline void sr_gen_cell(uint64_t seed, uint32_t addr, uint32_t *out) {
    for (uint32_t i = 0; i < SR_W; i++) out[i] = sr_word(seed, addr, i);
}
static inline uint64_t sr_cell_hash(const uint32_t *w) {
    uint64_t h = 0xCBF29CE484222325ULL;
    for (uint32_t i = 0; i < SR_W; i++)
        for (int b = 0; b < 4; b++) { h ^= (w[i] >> (8 * b)) & 0xFF; h *= 0x100000001B3ULL; }
    return h;
}
/* total hash over n freshly generated cells; same value as the CUDA experiment's INT total */
static inline uint64_t sr_probe(uint64_t seed, uint32_t n) {
    uint32_t c[SR_W]; uint64_t t = 0xCBF29CE484222325ULL;
    for (uint32_t a = 0; a < n; a++) { sr_gen_cell(seed, a, c); t ^= sr_cell_hash(c); t *= 0x100000001B3ULL; }
    return t;
}

/* ---- handshake ---- */
typedef struct { uint32_t magic, ver, n, w; uint64_t probe; } SrHello;

static inline void sr_hello_make(SrHello *h, uint32_t n) {
    h->magic = SR_MAGIC; h->ver = SR_VER; h->n = n; h->w = SR_W; h->probe = sr_probe(SR_PROBE_SEED, n);
}
/* check a peer's hello against this side; 0 = compatible */
static inline int sr_hello_check(const SrHello *peer, uint32_t n) {
    if (peer->magic != SR_MAGIC) return SR_E_MAGIC;
    if (peer->ver != SR_VER)     return SR_E_VER;
    if (peer->n != n)            return SR_E_N;
    if (peer->w != SR_W)         return SR_E_W;
    if (peer->probe != sr_probe(SR_PROBE_SEED, n)) return SR_E_PROBE;
    return SR_OK;
}

/* ---- patch wire format (little-endian, explicit) ---- */
static inline void sr_put32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }
static inline uint32_t sr_get32(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }

/* returns bytes written, or <0 */
static inline int sr_patch_encode(uint8_t *buf, uint32_t cap, uint32_t n, uint64_t seed, const StRange *r, uint32_t count) {
    if (!buf || (count && !r) || count > SR_MAX_RANGES) return SR_E_ARG;
    uint32_t need = SR_HDR_BYTES + count * 8;
    if (cap < need) return SR_E_CAP;
    sr_put32(buf, SR_MAGIC); sr_put32(buf + 4, n);
    sr_put32(buf + 8, (uint32_t)seed); sr_put32(buf + 12, (uint32_t)(seed >> 32)); sr_put32(buf + 16, count);
    for (uint32_t i = 0; i < count; i++) { sr_put32(buf + SR_HDR_BYTES + i * 8, r[i].start); sr_put32(buf + SR_HDR_BYTES + i * 8 + 4, r[i].len); }
    return (int)need;
}
/* validates everything; never reads past len; returns 0 or <0 */
static inline int sr_patch_decode(const uint8_t *buf, uint32_t len, uint32_t n, uint64_t *seed, StRange *out, uint32_t max, uint32_t *count) {
    if (!buf || !seed || !out || !count) return SR_E_ARG;
    if (len < SR_HDR_BYTES) return SR_E_SIZE;
    if (sr_get32(buf) != SR_MAGIC) return SR_E_MAGIC;
    if (sr_get32(buf + 4) != n) return SR_E_N;
    uint32_t c = sr_get32(buf + 16);
    if (c > SR_MAX_RANGES || c > max) return SR_E_CAP;
    if ((uint64_t)len != (uint64_t)SR_HDR_BYTES + (uint64_t)c * 8) return SR_E_SIZE;
    uint32_t prev_end = 0;
    for (uint32_t i = 0; i < c; i++) {
        uint32_t s = sr_get32(buf + SR_HDR_BYTES + i * 8), l = sr_get32(buf + SR_HDR_BYTES + i * 8 + 4);
        if (l == 0 || s >= n || l > n - s) return SR_E_RANGE;
        if (s < prev_end) return SR_E_ORDER;
        out[i].start = s; out[i].len = l; prev_end = s + l;
    }
    *seed = (uint64_t)sr_get32(buf + 8) | ((uint64_t)sr_get32(buf + 12) << 32);
    *count = c;
    return SR_OK;
}

/* regenerate the ranges into the receiver's table (n*SR_W words); marks `dirty` (may be NULL).
 * Idempotent. Returns cells written. */
static inline uint32_t sr_apply(uint32_t *table, uint32_t n, uint64_t seed, const StRange *r, uint32_t count, StDirty *dirty) {
    uint32_t cells = 0;
    for (uint32_t i = 0; i < count; i++)
        for (uint32_t a = r[i].start; a < r[i].start + r[i].len && a < n; a++) {
            sr_gen_cell(seed, a, table + (size_t)a * SR_W);
            if (dirty) st_mark(dirty, a);
            cells++;
        }
    return cells;
}
#endif
