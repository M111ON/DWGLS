/* bfs_wangate.h — wang+tantrix block-edge gate for BFS.
 * Chain rule: tile[i].entry = tile[i-1].exit (laid to connect, like tantrix
 * tiles on a table); tile.exit = xor-fold of the block's ENCODED bytes
 * (the bytes reads consume — same substrate the planet watches).
 * verify: exit recompute catches TAMPER (-1); tantrix_connects (the wang
 * edge match) catches REORDER/BREAK (-2). Sidecar tape travels with the fs.
 */
#ifndef BFS_WANGATE_H
#define BFS_WANGATE_H

#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "breathing_fs.h"
#include "lc_tantrix.h"

#define BWT_N 144u

typedef struct {
    TantrixTile tiles[BWT_N];
    uint8_t has[BWT_N];
} BWTape;

static inline void bwt_init(BWTape *t) {
    if (t) memset(t, 0, sizeof(*t));
}

static inline uint8_t bwt_fold(const BreathingFS *fs, uint32_t bi) {
    uint8_t x = 0;
    uint16_t n = fs->block_encoded_size[bi];
    for (uint16_t i = 0; i < n; i++) x ^= fs->block_encoded[bi][i];
    return (uint8_t)(x & 0x3u);
}

static const BFSFileEntry *bwt_find(const BreathingFS *fs, const char *name) {
    for (uint32_t i = 0; i < fs->n_files; i++)
        if (fs->files[i].valid && strncmp(fs->files[i].name, name, BFS_MAX_NAME) == 0)
            return &fs->files[i];
    return NULL;
}

/* lay the chain after bfs_write. Returns blocks sealed, -1 no file, -2 no tape. */
static inline int bwt_seal(const BreathingFS *fs, BWTape *t, const char *name) {
    const BFSFileEntry *e;
    if (!fs || !t || !name) return -2;
    e = bwt_find(fs, name);
    if (!e) return -1;
    uint8_t prev_exit = 0;   /* anchor */
    for (uint32_t b = 0; b < e->n_blocks; b++) {
        uint32_t bi = e->home_block + b;
        if (bi >= BWT_N) return -1;
        uint8_t exit = bwt_fold(fs, bi);
        t->tiles[bi] = tantrix_make(prev_exit, exit, (uint8_t)(b & 0x3u),
                                    TANTRIX_CLASS_NORMAL);
        /* entry=0,exit=0,spoke=0 encodes TANTRIX_NULL (0x00), which
         * tantrix_connects rejects — a legit sealed tile would verify as
         * BREAK. Bump the spoke (free bits; entry/exit/fold unchanged). */
        if (t->tiles[bi] == TANTRIX_NULL)
            t->tiles[bi] = tantrix_make(prev_exit, exit, (uint8_t)(((b & 0x3u) + 1u) & 0x3u),
                                        TANTRIX_CLASS_NORMAL);
        t->has[bi] = 1;
        prev_exit = exit;
    }
    return (int)e->n_blocks;
}

/* 0 clean, -1 TAMPER (content moved), -2 BREAK (chain cut), -3 no file/tape. */
static inline int bwt_verify(const BreathingFS *fs, const BWTape *t, const char *name) {
    const BFSFileEntry *e;
    if (!fs || !t || !name) return -3;
    e = bwt_find(fs, name);
    if (!e) return -3;
    uint8_t prev_exit = 0;
    TantrixTile prev = tantrix_make(0, 0, 0, TANTRIX_CLASS_NORMAL);
    for (uint32_t b = 0; b < e->n_blocks; b++) {
        uint32_t bi = e->home_block + b;
        if (bi >= BWT_N || !t->has[bi]) return -2;
        if (bwt_fold(fs, bi) != tantrix_exit(t->tiles[bi])) return -1;
        if (tantrix_entry(t->tiles[bi]) != prev_exit) return -2;
        if (b > 0 && !tantrix_connects(prev, t->tiles[bi])) return -2;
        prev = t->tiles[bi];
        prev_exit = tantrix_exit(t->tiles[bi]);
    }
    return 0;
}

/* ── tape persistence (2026-12-31): tape travels BESIDE the image file ──────
 * Layout: magic "BWT1" + tiles[144] + has[144] = 292 bytes. Save after seal,
 * load before verify in another process: the chain checks the same way
 * across restarts. Missing/bad file -> -1; caller falls back explicitly. */
#define BWT_TAPE_MAGIC 0x31545742u /* "BWT1" */

static inline int bwt_tape_save(const BWTape *t, const char *path) {
    if (!t || !path) return -1;
    FILE *f = fopen(path, "wb");
    if (!f) return -1;
    uint32_t magic = BWT_TAPE_MAGIC;
    int ok = fwrite(&magic, sizeof(magic), 1, f) == 1
          && fwrite(t->tiles, 1, BWT_N, f) == BWT_N
          && fwrite(t->has, 1, BWT_N, f) == BWT_N;
    fclose(f);
    return ok ? 0 : -1;
}

static inline int bwt_tape_load(BWTape *t, const char *path) {
    if (!t || !path) return -1;
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    uint32_t magic = 0;
    int ok = fread(&magic, sizeof(magic), 1, f) == 1 && magic == BWT_TAPE_MAGIC
          && fread(t->tiles, 1, BWT_N, f) == BWT_N
          && fread(t->has, 1, BWT_N, f) == BWT_N;
    fclose(f);
    if (!ok) { memset(t, 0, sizeof(*t)); return -1; }
    return 0;
}

/* ── Gate policy is a RULE (owner 2026-12-31), the chain math is LAW ───────
 * LAW: tile.exit = xor-fold of encoded bytes; entry[i] = exit[i-1] (wang
 * edge match) — recompute either and a moved byte/block shows. RULE: what
 * a failed gate DOES is caller policy:
 *   BWT_DROP       refuse the read (default bwt_read behavior)
 *   BWT_WARN_READ  read anyway (past THIS gate), report gate code via
 *                  gate_out; bfs_read's own internal verify may still
 *                  refuse — two layers, two refusals, don't conflate them
 *   BWT_LOG_ONLY   same read-through; exists so call sites can state intent
 *                  (telemetry is the caller's job; gate code still reported) */
typedef enum { BWT_DROP = 0, BWT_WARN_READ = 1, BWT_LOG_ONLY = 2 } BwtPolicy;

/* gated read: DROP (refuse) on any gate failure — never silent garbage.
 * Non-const: hit path touches the BFS LRU clock (read = touch). */
static inline int bwt_read_policy(BreathingFS *fs, const BWTape *t, const char *name,
                                  int8_t *out, uint32_t out_size, uint32_t *actual,
                                  BwtPolicy policy, int *gate_out) {
    int v = bwt_verify(fs, t, name);
    if (gate_out) *gate_out = v;
    if (v != 0 && policy == BWT_DROP) return v - 10; /* -11 tamper, -12 break, -13 missing */
    return bfs_read(fs, name, out, out_size, actual); /* WARN/LOG: read through, gate reported */
}

static inline int bwt_read(BreathingFS *fs, const BWTape *t, const char *name,
                           int8_t *out, uint32_t out_size, uint32_t *actual) {
    return bwt_read_policy(fs, t, name, out, out_size, actual, BWT_DROP, NULL);
}

#endif /* BFS_WANGATE_H */
