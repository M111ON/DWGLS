/* spanning_field_probe.c - spanning-tree routing over the real 20736 field.
 *
 * Why: the owner's direction is SEMANTIC, not full-tensor.  A spanning tree is
 * "non-redundant redundancy": every cell reachable, exactly n-1 edges, no
 * cycle, and the tree itself is never stored - it is f(seed, epoch, locks).
 * Data grows as n; the routing metadata grows with the number of registered
 * pointers, not with n.
 *
 * This probe runs the mechanism on the field's own dimensions (20736 =
 * 18 tes x 8 cube x 144, and the 144 x 144 window) across several axis
 * families, including the real HJ jump (geo_hyper_jump.h) and the stride-37
 * slot map (kis_codec_v6.h), and prints measured receipts:
 *
 *   - graph/route cost per family (mean/max tree-walk steps)
 *   - tree invariant under flips, locked routes survive, unlocked routes go
 *     stale but the END address stays correct
 *   - replay determinism (tree hash, twice per run; diff two process runs)
 *   - metadata vs packed-tree bytes (what "grows slower" means numerically)
 *
 * No consumer yet: experiment only (experiments/spanning-field-2026-12-10/).
 * Build: gcc -O2 -std=gnu11 -I../../core -o spanning_field_probe spanning_field_probe.c
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>
#include <time.h>

#include "geo_hyper_jump.h"
#include "kis_codec_v6.h"

#define N 20736u
#define W 144u
#define ND 30  /* max graph degree: 26 (full cube stencil) + HJ + stride37 */
#define TD 34  /* max tree degree */

/* ---------------- splitmix64 (same stream as field_pack.py) ---------------- */
static uint64_t rng_s;
static void rng_seed(uint64_t s) { rng_s = s; }
static uint64_t rng_next(void) {
    rng_s += 0x9E3779B97F4A7C15ull;
    uint64_t z = rng_s;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}
static uint32_t rng_below(uint32_t n) { return (uint32_t)(rng_next() % n); }

/* ---------------- field families (neighbour lists) ---------------- */
enum { FAM_FLAT4, FAM_FLAT8, FAM_BOX6, FAM_BOX14, FAM_BOX6_HJ, FAM_BOX6_37, FAM_BOX6_HJ37, FAM_BOX26, FAM_BOX26_HJ37, FAM_ONION, FAM_ONION26, NFAM };
static const char *fam_name[NFAM] = {
    "flat4 (144x144 grid)", "flat8 (+diagonals)", "box6 (18x8x144 axes)",
    "box14 (6 faces + 8 corners = 7 axes)",
    "box6+HJ", "box6+stride37", "box6+HJ+stride37",
    "box26 (6 faces + 12 edges + 8 corners = 13 axes)", "box26+HJ+stride37",
    "onion (BFS from origin, snake order)", "onion on box26"
};

static int fdeg[N];
static uint32_t fnb[N][ND];
static uint32_t g_stride = 37; /* long-range stride for the box stride families */

static void fam_add(uint32_t u, uint32_t v) {
    for (int k = 0; k < fdeg[u]; k++) if (fnb[u][k] == v) return;
    fnb[u][fdeg[u]++] = v;
    fnb[v][fdeg[v]++] = u;
}

static void build_family(int fam) {
    memset(fdeg, 0, sizeof fdeg);
    for (uint32_t i = 0; i < N; i++) {
        uint32_t r = i / W, c = i % W;
        if (fam == FAM_FLAT4 || fam == FAM_FLAT8) {
            fam_add(i, (r + 1) % W * W + c);
            fam_add(i, r * W + (c + 1) % W);
            if (fam == FAM_FLAT8) {
                fam_add(i, (r + 1) % W * W + (c + 1) % W);
                fam_add(i, (r + 1) % W * W + (c + W - 1) % W);
            }
        } else {
            /* the field's own box: i = t*1152 + k*144 + w  (18 tes x 8 cube x 144) */
            uint32_t t = i / 1152u, k = (i / W) % 8u, w = i % W;
            int full26 = (fam == FAM_BOX26 || fam == FAM_BOX26_HJ37 || fam == FAM_ONION26);
            int full14 = (fam == FAM_BOX14);
            fam_add(i, t * 1152u + k * W + (w + 1) % W);                                  /* ring   */
            fam_add(i, t * 1152u + ((k + 1) % 8u) * W + w);                                /* cube   */
            fam_add(i, ((t + 1) % 18u) * 1152u + k * W + w);                               /* stack  */
            if (full26) {
                /* the full 3x3x3 stencil minus the centre: 26 = 6 faces + 12 edges + 8 corners */
                for (int dz = -1; dz <= 1; dz++)
                    for (int dk = -1; dk <= 1; dk++)
                        for (int dw = -1; dw <= 1; dw++) {
                            if (!dz && !dk && !dw) continue;
                            fam_add(i, (uint32_t)(((int)t + dz + 18) % 18) * 1152u
                                      + (uint32_t)(((int)k + dk + 8) % 8) * W
                                      + (uint32_t)(((int)w + dw + 144) % 144));
                        }
            }
            if (full14) {
                /* 6 faces + 8 corners only: the owner's original 14 */
                for (int dz = -1; dz <= 1; dz += 2)
                    for (int dk = -1; dk <= 1; dk += 2)
                        for (int dw = -1; dw <= 1; dw += 2)
                            fam_add(i, (uint32_t)(((int)t + dz + 18) % 18) * 1152u
                                      + (uint32_t)(((int)k + dk + 8) % 8) * W
                                      + (uint32_t)(((int)w + dw + 144) % 144));
            }
            if (fam == FAM_BOX6_HJ || fam == FAM_BOX6_HJ37 || fam == FAM_BOX26_HJ37)
                fam_add(i, t * 1152u + k * W + hj3_jump(w));                               /* HJ     */
            if (fam == FAM_BOX6_37 || fam == FAM_BOX6_HJ37 || fam == FAM_BOX26_HJ37)
                fam_add(i, (uint32_t)(((uint64_t)i * g_stride) % N));                         /* stride */
        }
    }
}

/* ---------------- coordinates for honest path length ---------------- */
/* flat families: (row, col, 0) on 144x144 torus; box families: (t, k, w) on 18x8x144 */
static void fam_coord(int fam, uint32_t i, int c[3], int mod[3]) {
    if (fam == FAM_FLAT4 || fam == FAM_FLAT8) {
        c[0] = (int)(i / W); c[1] = (int)(i % W); c[2] = 0;
        mod[0] = (int)W; mod[1] = (int)W; mod[2] = 1;
    } else {
        c[0] = (int)(i / 1152u); c[1] = (int)((i / W) % 8u); c[2] = (int)(i % W);
        mod[0] = 18; mod[1] = 8; mod[2] = (int)W;
    }
}
static int wrap_delta(int d, int m) { d %= m; if (d > m / 2) d -= m; if (d < -m / 2) d += m; return d; }
static double coord_dist(int fam, uint32_t a, uint32_t b) {
    int ca[3], cb[3], mod[3];
    fam_coord(fam, a, ca, mod); fam_coord(fam, b, cb, mod);
    double s = 0;
    for (int k = 0; k < 3; k++) { double d = wrap_delta(cb[k] - ca[k], mod[k]); s += d * d; }
    return sqrt(s);
}
static int tdeg[N];
static uint32_t tadj[N][TD];
static long t_nedges;

static void t_clear(void) { memset(tdeg, 0, sizeof tdeg); t_nedges = 0; }
static int t_has(uint32_t u, uint32_t v) {
    for (int k = 0; k < tdeg[u]; k++) if (tadj[u][k] == v) return 1;
    return 0;
}
static void t_add(uint32_t u, uint32_t v) { tadj[u][tdeg[u]++] = v; tadj[v][tdeg[v]++] = u; t_nedges++; }
static void t_del(uint32_t u, uint32_t v) {
    for (int k = 0; k < tdeg[u]; k++) if (tadj[u][k] == v) { tadj[u][k] = tadj[u][--tdeg[u]]; break; }
    for (int k = 0; k < tdeg[v]; k++) if (tadj[v][k] == u) { tadj[v][k] = tadj[v][--tdeg[v]]; break; }
    t_nedges--;
}

/* ---------------- union-find + Kruskal ---------------- */
static uint32_t uf[N];
static uint32_t uf_find(uint32_t x) { while (uf[x] != x) { uf[x] = uf[uf[x]]; x = uf[x]; } return x; }

static uint32_t edge_u[N * 15], edge_v[N * 15];
static long nedge;

static void kruskal_tree(uint64_t seed) {
    rng_seed(seed);
    nedge = 0;
    for (uint32_t u = 0; u < N; u++)
        for (int k = 0; k < fdeg[u]; k++) {
            uint32_t v = fnb[u][k];
            if (u < v) { edge_u[nedge] = u; edge_v[nedge] = v; nedge++; }
        }
    for (long i = nedge - 1; i > 0; i--) {
        long j = (long)rng_below((uint32_t)i + 1);
        uint32_t t = edge_u[i]; edge_u[i] = edge_u[j]; edge_u[j] = t;
        t = edge_v[i]; edge_v[i] = edge_v[j]; edge_v[j] = t;
    }
    t_clear();
    for (uint32_t i = 0; i < N; i++) uf[i] = i;
    for (long e = 0; e < nedge; e++) {
        uint32_t a = uf_find(edge_u[e]), b = uf_find(edge_v[e]);
        if (a != b) { uf[a] = b; t_add(edge_u[e], edge_v[e]); }
    }
}

/* ---------------- BFS over the tree ---------------- */
static int32_t prev_[N];
static uint32_t qbuf[N];
static int tree_path(uint32_t s, uint32_t e, uint32_t *path) {
    for (uint32_t i = 0; i < N; i++) prev_[i] = -2;
    uint32_t qh = 0, qt = 0;
    qbuf[qt++] = s; prev_[s] = -1;
    while (qh < qt) {
        uint32_t u = qbuf[qh++];
        if (u == e) break;
        for (int k = 0; k < tdeg[u]; k++) {
            uint32_t v = tadj[u][k];
            if (prev_[v] == -2) { prev_[v] = (int32_t)u; qbuf[qt++] = v; }
        }
    }
    if (prev_[e] == -2) return -1;
    int n = 0;
    for (uint32_t x = e; x != s; x = (uint32_t)prev_[x]) path[n++] = x;
    path[n++] = s;
    for (int i = 0; i < n / 2; i++) { uint32_t t = path[i]; path[i] = path[n - 1 - i]; path[n - 1 - i] = t; }
    return n;
}

/* ---------------- locked-edge hash set ---------------- */
#define LOCKCAP (1u << 19)
static uint64_t lockkey[LOCKCAP];
static size_t lock_count;
static uint64_t lk(uint32_t u, uint32_t v) { return u < v ? ((uint64_t)u << 32 | v) : ((uint64_t)v << 32 | u); }
static void lock_reset(void) { memset(lockkey, 0, sizeof lockkey); lock_count = 0; }
static size_t lock_hash(uint64_t k) { return (size_t)((k * 0x9E3779B97F4A7C15ull) >> (64 - 19)); }
static void lock_add(uint32_t u, uint32_t v) {
    uint64_t k = lk(u, v);
    size_t h = lock_hash(k);
    while (lockkey[h] && lockkey[h] != k) h = (h + 1) & (LOCKCAP - 1);
    if (!lockkey[h]) { lockkey[h] = k; lock_count++; }
}
static int lock_has(uint32_t u, uint32_t v) {
    uint64_t k = lk(u, v);
    size_t h = lock_hash(k);
    while (lockkey[h]) { if (lockkey[h] == k) return 1; h = (h + 1) & (LOCKCAP - 1); }
    return 0;
}

/* ---------------- encode / follow (direction index per node) ---------------- */
static int encode_route(const uint32_t *path, int n, uint8_t *codes) {
    for (int i = 0; i + 1 < n; i++) {
        int k = -1;
        for (int d = 0; d < fdeg[path[i]]; d++) if (fnb[path[i]][d] == path[i + 1]) { k = d; break; }
        if (k < 0) return -1;
        codes[i] = (uint8_t)k;
    }
    return n - 1;
}
static int32_t follow_route(uint32_t start, const uint8_t *codes, int n) {
    uint32_t u = start;
    for (int i = 0; i < n; i++) {
        if (codes[i] >= fdeg[u]) return -1;
        uint32_t v = fnb[u][codes[i]];
        if (!t_has(u, v)) return -1;
        u = v;
    }
    return (int32_t)u;
}

/* ---------------- tree hash (FNV-1a over sorted edge list) ---------------- */
static uint64_t tree_hash(void) {
    uint64_t h = 1469598103934665603ull;
    for (uint32_t u = 0; u < N; u++)
        for (int k = 0; k < tdeg[u]; k++) {
            uint32_t v = tadj[u][k];
            if (u < v) {
                for (int b = 0; b < 4; b++) { h ^= (u >> (8 * b)) & 0xFF; h *= 1099511628211ull; }
                for (int b = 0; b < 4; b++) { h ^= (v >> (8 * b)) & 0xFF; h *= 1099511628211ull; }
            }
        }
    return h;
}

/* ---------------- flip (mover-weighted, lock-aware) ---------------- */
/* ---------------- flip log: the WAL beside a checkpoint ---------------- */
typedef struct { uint32_t ru, rv, au, av; } FlipEv;
enum { MAXLOG = 100000 };
static FlipEv g_flip_log[MAXLOG];
static long g_flip_nlog;
static int g_flip_logging;

static uint32_t flip_path[N];
static int flip_rem[N];
static long g_flip_ok, g_skip_nr0, g_skip_nocand;
static int flip(uint32_t mover) {
    for (int attempt = 0; attempt < 64; attempt++) {
        uint32_t u = rng_below(N);
        int dz = (int)(u / 1152u) - (int)(mover / 1152u);
        int dk = (int)((u / W) % 8u) - (int)((mover / W) % 8u);
        int dw = (int)(u % W) - (int)(mover % W);
        uint32_t d2 = (uint32_t)(dz * dz + dk * dk + dw * dw);
        if (rng_below(d2 + 1) != 0) continue;
        uint32_t cand[ND];
        int nc = 0;
        for (int k = 0; k < fdeg[u]; k++) if (!t_has(u, fnb[u][k])) cand[nc++] = fnb[u][k];
        if (!nc) { g_skip_nocand++; continue; }
        uint32_t v = cand[rng_below((uint32_t)nc)];
        int np = tree_path(u, v, flip_path);
        if (np < 2) continue;
        int nr = 0;
        for (int i = 0; i + 1 < np; i++) if (!lock_has(flip_path[i], flip_path[i + 1])) flip_rem[nr++] = i;
        if (!nr) { g_skip_nr0++; continue; }
        int ri = flip_rem[rng_below((uint32_t)nr)];
        if (g_flip_logging && g_flip_nlog < MAXLOG) {
            g_flip_log[g_flip_nlog].ru = flip_path[ri];
            g_flip_log[g_flip_nlog].rv = flip_path[ri + 1];
            g_flip_log[g_flip_nlog].au = u;
            g_flip_log[g_flip_nlog].av = v;
            g_flip_nlog++;
        }
        t_del(flip_path[ri], flip_path[ri + 1]);
        t_add(u, v);
        g_flip_ok++;
        return 1;
    }
    return 0;
}

static int tree_connected(void) {
    uint32_t seen[N / 32];
    memset(seen, 0, sizeof seen);
    static uint32_t stack[N];
    uint32_t sp = 0, count = 0;
    stack[sp++] = 0; seen[0 / 32] |= 1u << (0 % 32);
    while (sp) {
        uint32_t u = stack[--sp];
        count++;
        for (int k = 0; k < tdeg[u]; k++) {
            uint32_t v = tadj[u][k];
            if (!(seen[v / 32] & (1u << (v % 32)))) { seen[v / 32] |= 1u << (v % 32); stack[sp++] = v; }
        }
    }
    return count == N;
}

/* ---------------- checkpointed replay (LSM: snapshot + log) ---------------- */
/* A checkpoint is the whole state a reader needs to continue the exact same
 * rng stream: the tree, the rng state and the mover position. */
typedef struct {
    int epoch;
    uint64_t rng;
    uint32_t mover;
    int tdeg[N];
    uint32_t tadj[N][TD];
} Checkpoint;

static void cp_store(Checkpoint *cp, int epoch, uint32_t mover) {
    cp->epoch = epoch;
    cp->rng = rng_s;
    cp->mover = mover;
    memcpy(cp->tdeg, tdeg, sizeof tdeg);
    memcpy(cp->tadj, tadj, sizeof tadj);
}
static void cp_restore(const Checkpoint *cp, uint32_t *mover) {
    memcpy(tdeg, cp->tdeg, sizeof tdeg);
    memcpy(tadj, cp->tadj, sizeof tadj);
    rng_s = cp->rng;
    *mover = cp->mover;
}
static void run_epochs(uint64_t seed, int from, int to, uint32_t *mover,
                       Checkpoint *save_at, int save_epoch) {
    if (from == 0) { rng_seed(seed ^ 0xA5A5A5A5A5A5A5A5ull); *mover = rng_below(N); }
    for (int e = from; e < to; e++) {
        *mover = fnb[*mover][rng_below((uint32_t)fdeg[*mover])];
        flip(*mover);
        if (save_at && e + 1 == save_epoch) cp_store(save_at, e + 1, *mover);
    }
}

/* ---------------- onion + snake: BFS layers from the origin ---------------- */
/* The onion is the BFS layer order; the snake is the BFS visit order.  Every
 * cell is claimed exactly once, so growing from any origin set can never
 * duplicate a cell - a "collision" is a merge, not a copy. */
static void tree_onion(void) {
    t_clear();
    static uint32_t q[N];
    static int32_t pv[N];
    uint32_t qh = 0, qt = 0;
    for (uint32_t i = 0; i < N; i++) pv[i] = -2;
    q[qt++] = 0; pv[0] = -1;
    while (qh < qt) {
        uint32_t u = q[qh++];
        for (int k = 0; k < fdeg[u]; k++) {
            uint32_t v = fnb[u][k];
            if (pv[v] == -2) { pv[v] = (int32_t)u; q[qt++] = v; t_add(u, v); }
        }
    }
}

/* ---------------- multi-origin onion: several snakes meeting ---------------- */
static int onion_region[N];
static int onion_root(int x, int *comp) { while (comp[x] != x) x = comp[x]; return x; }
static int tree_onion_multi(int norig, const uint32_t *origins) {
    t_clear();
    static uint32_t q[N];
    static int32_t pv[N];
    uint32_t qh = 0, qt = 0;
    for (uint32_t i = 0; i < N; i++) { pv[i] = -2; onion_region[i] = -1; }
    for (int o = 0; o < norig; o++) { q[qt++] = origins[o]; pv[origins[o]] = -1; onion_region[origins[o]] = o; }
    while (qh < qt) {
        uint32_t u = q[qh++];
        for (int k = 0; k < fdeg[u]; k++) {
            uint32_t v = fnb[u][k];
            if (pv[v] == -2) { pv[v] = (int32_t)u; onion_region[v] = onion_region[u]; q[qt++] = v; t_add(u, v); }
        }
    }
    /* frontiers met: every boundary edge is a collision; stitch one per pair of components */
    int comp[64];
    for (int i = 0; i < norig; i++) comp[i] = i;
    long collisions = 0;
    int merged = 0;
    for (uint32_t u = 0; u < N; u++)
        for (int k = 0; k < fdeg[u]; k++) {
            uint32_t v = fnb[u][k];
            if (u >= v || t_has(u, v) || onion_region[u] == onion_region[v]) continue;
            collisions++;
            int a = onion_root(onion_region[u], comp), b = onion_root(onion_region[v], comp);
            if (a != b) { comp[a] = b; t_add(u, v); merged++; }
        }
    printf("  boundary collisions seen: %ld, merge edges added: %d\n", collisions, merged);
    return merged;
}

/* ---------------- onion ball growth: how big is one grape bunch? ---------------- */
static void print_onion_layers(int fam) {
    build_family(fam);
    static uint32_t q[N];
    static int dist[N];
    for (uint32_t i = 0; i < N; i++) dist[i] = -1;
    uint32_t qh = 0, qt = 0;
    q[qt++] = 0; dist[0] = 0;
    int maxd = 0;
    while (qh < qt) {
        uint32_t u = q[qh++];
        for (int k = 0; k < fdeg[u]; k++) {
            uint32_t v = fnb[u][k];
            if (dist[v] < 0) { dist[v] = dist[u] + 1; if (dist[v] > maxd) maxd = dist[v]; q[qt++] = v; }
        }
    }
    long ball = 0;
    printf("  [%s] eccentricity of the origin: %d\n", fam_name[fam], maxd);
    for (int r = 0; r <= maxd; r++) {
        long cnt = 0;
        for (uint32_t i = 0; i < N; i++) if (dist[i] == r) cnt++;
        ball += cnt;
        if (r == 0 || r == 1 || r == 2 || r == 4 || r == 8 || r == 16 || r == 32 || r == 64 || r == maxd)
            printf("    r=%3d: ball holds %6ld cells (%5.1f%% of the field)\n", r, ball, 100.0 * (double)ball / (double)N);
    }
}

/* ---------------- order locality: lines touched by one route ---------------- */
static uint32_t onion_pos[N];
static uint32_t dfs_pos[N];
static void onion_order_record(void) {
    build_family(FAM_ONION26);
    t_clear();
    static uint32_t q[N];
    static int32_t pv[N];
    uint32_t qh = 0, qt = 0;
    for (uint32_t i = 0; i < N; i++) pv[i] = -2;
    q[qt++] = 0; pv[0] = -1;
    while (qh < qt) {
        uint32_t u = q[qh++];
        onion_pos[u] = qh - 1; /* position in the visit order */
        for (int k = 0; k < fdeg[u]; k++) {
            uint32_t v = fnb[u][k];
            if (pv[v] == -2) { pv[v] = (int32_t)u; q[qt++] = v; t_add(u, v); }
        }
    }
    /* snake = depth-first order on the same tree: each subtree is contiguous */
    static uint32_t st[N];
    static int it[N];
    static uint8_t vis[N];
    memset(vis, 0, sizeof vis);
    uint32_t sp = 0, pos = 0;
    st[sp++] = 0; vis[0] = 1; it[0] = 0; dfs_pos[0] = pos++;
    while (sp) {
        uint32_t u = st[sp - 1];
        if (it[u] < tdeg[u]) {
            uint32_t v = tadj[u][it[u]++];
            if (!vis[v]) { vis[v] = 1; it[v] = 0; dfs_pos[v] = pos++; st[sp++] = v; }
        } else sp--;
    }
}
static void measure_order_locality(void) {
    onion_order_record();
    /* bijection check */
    static uint8_t seen[N];
    memset(seen, 0, sizeof seen);
    for (uint32_t i = 0; i < N; i++) seen[onion_pos[i]] = 1;
    uint32_t distinct = 0;
    for (uint32_t i = 0; i < N; i++) distinct += seen[i];
    printf("  onion order is a permutation: %s (%u/%u distinct)\n", distinct == N ? "yes" : "NO", distinct, N);

    enum { NPAIR = 300 };
    static uint32_t pa[NPAIR], pb[NPAIR];
    rng_seed(5);
    for (int i = 0; i < NPAIR; i++) { pa[i] = rng_below(N); pb[i] = rng_below(N); }
    static uint32_t path[N];
    static uint8_t lines[ (N + 63) / 64 ];
    static uint8_t pages[ (N + 4095) / 4096 ];

    const char *names[4] = { "identity", "stride-37", "onion(BFS)", "snake(DFS)" };
    for (int o = 0; o < 4; o++) {
        long total_lines = 0, total_pages = 0, total_cells = 0, mx = 0;
        for (int i = 0; i < NPAIR; i++) {
            if (pa[i] == pb[i]) continue;
            int np = tree_path(pa[i], pb[i], path);
            if (np <= 0) continue;
            memset(lines, 0, sizeof lines);
            memset(pages, 0, sizeof pages);
            for (int k = 0; k < np; k++) {
                uint32_t cell = path[k];
                uint32_t idx = (o == 0) ? cell : (o == 1) ? v6_slot(cell) : (o == 2) ? onion_pos[cell] : dfs_pos[cell];
                lines[idx / 64] = 1;
                pages[idx / 4096] = 1;
            }
            long cnt = 0;
            for (size_t l = 0; l < sizeof lines; l++) cnt += lines[l];
            long pcnt = 0;
            for (size_t l = 0; l < sizeof pages; l++) pcnt += pages[l];
            total_lines += cnt;
            total_pages += pcnt;
            total_cells += np;
            if (cnt > mx) mx = cnt;
        }
        printf("  %-9s order: mean %6.1f lines / %4.1f pages per route (mean %5.1f cells), max %ld lines\n",
               names[o], (double)total_lines / NPAIR, (double)total_pages / NPAIR,
               (double)total_cells / NPAIR, mx);
    }
}

/* ---------------- route metrics on the current tree ---------------- */
static void print_route_metrics(int fam) {
    rng_seed(5);
    long steps = 0, mx = 0, nsamp = 0;
    double stretch_sum = 0, stretch_max = 0;
    static uint32_t path[N];
    for (int i = 0; i < 300; i++) {
        uint32_t a = rng_below(N), b = rng_below(N);
        if (a == b) continue;
        int np = tree_path(a, b, path);
        if (np > 0) {
            steps += np - 1; if (np - 1 > mx) mx = (long)(np - 1);
            double plen = 0;
            for (int k = 0; k + 1 < np; k++) plen += coord_dist(fam, path[k], path[k + 1]);
            double direct = coord_dist(fam, a, b);
            if (direct > 0) {
                double st = plen / direct;
                stretch_sum += st; if (st > stretch_max) stretch_max = st;
            }
            nsamp++;
        }
    }
    printf("  route (%ld pairs): mean %.1f steps, max %ld | mean stretch %.2fx, max %.2fx\n",
           nsamp, (double)steps / (double)nsamp, mx, stretch_sum / (double)nsamp, stretch_max);
}

/* ---------------- bottom-up: quadtree spanning tree ---------------- */
/* 8x8 block: recurse 1 < 4 < 16 < 64 (each parent spans its 4 children),
 * 18x18 block grid above it.  Built small-to-big, fully deterministic. */
static void bu_span_children(uint32_t x0, uint32_t y0, uint32_t size, uint64_t *rs) {
    if (size <= 1) return;
    uint32_t h = size / 2;
    /* children: 0 = (x0,y0) 1 = (x0+h,y0) 2 = (x0,y0+h) 3 = (x0+h,y0+h) */
    int pairs[4][2] = { {0, 1}, {0, 2}, {1, 3}, {2, 3} };
    for (int i = 3; i > 0; i--) { int j = (int)(rng_below((uint32_t)i + 1)); int t = pairs[i][0]; pairs[i][0] = pairs[j][0]; pairs[j][0] = t; t = pairs[i][1]; pairs[i][1] = pairs[j][1]; pairs[j][1] = t; }
    (void)rs;
    for (int i = 0; i < 3; i++) { /* a spanning tree of the 2x2 child graph: 3 of the 4 sides */
        int a = pairs[i][0], b = pairs[i][1];
        uint32_t ax = x0 + (a & 1) * h, ay = y0 + (a >> 1) * h;
        uint32_t bx = x0 + (b & 1) * h, by = y0 + (b >> 1) * h;
        if (ax == bx) { /* same row, differ in column: shared vertical boundary */
            uint32_t xx = ax + rng_below(h);
            t_add(xx * W + (ay + h - 1), xx * W + by);
        } else {       /* same column, differ in row: shared horizontal boundary */
            uint32_t yy = ay + rng_below(h);
            t_add((ax + h - 1) * W + yy, bx * W + yy);
        }
    }
    bu_span_children(x0, y0, h, rs);
    bu_span_children(x0 + h, y0, h, rs);
    bu_span_children(x0, y0 + h, h, rs);
    bu_span_children(x0 + h, y0 + h, h, rs);
}

static void tree_bottomup(uint64_t seed) {
    rng_seed(seed);
    t_clear();
    /* inner quadtree spanning inside each 8x8 block */
    for (uint32_t br = 0; br < 18; br++)
        for (uint32_t bc = 0; bc < 18; bc++)
            bu_span_children(br * 8, bc * 8, 8, NULL);
    /* block graph 18x18, Kruskal 4-neighbour, one boundary edge per block edge */
    uint32_t bp[324];
    for (int i = 0; i < 324; i++) bp[i] = (uint32_t)i;
    uint32_t bu[1024], bv[1024];
    int nb = 0;
    for (uint32_t r = 0; r < 18; r++)
        for (uint32_t c = 0; c < 18; c++) {
            uint32_t id = r * 18 + c;
            if (r + 1 < 18) { bu[nb] = id; bv[nb] = (r + 1) * 18 + c; nb++; }
            if (c + 1 < 18) { bu[nb] = id; bv[nb] = r * 18 + (c + 1); nb++; }
        }
    for (int i = nb - 1; i > 0; i--) {
        int j = (int)rng_below((uint32_t)i + 1);
        uint32_t t = bu[i]; bu[i] = bu[j]; bu[j] = t;
        t = bv[i]; bv[i] = bv[j]; bv[j] = t;
    }
    for (int e = 0; e < nb; e++) {
        uint32_t a = bp[bu[e]], b = bp[bv[e]];
        while (bp[a] != a) { bp[a] = bp[bp[a]]; a = bp[a]; }
        while (bp[b] != b) { bp[b] = bp[bp[b]]; b = bp[b]; }
        if (a == b) continue;
        bp[a] = b;
        uint32_t ra = bu[e] / 18, ca = bu[e] % 18, rb = bv[e] / 18, cb = bv[e] % 18;
        if (ra == rb) { /* horizontal block neighbours share a vertical boundary */
            uint32_t xx = ra * 8 + rng_below(8);
            t_add(xx * W + (ca * 8 + 7), xx * W + (cb * 8));
        } else {
            uint32_t yy = ca * 8 + rng_below(8);
            t_add((ra * 8 + 7) * W + yy, (rb * 8) * W + yy);
        }
    }
}

/* ---------------- bond registration ---------------- */
static int bond_head[N];
static int bond_to[2 * 1024], bond_next[2 * 1024];
static int bond_n;

static void bonds_clear(void) { for (uint32_t i = 0; i < N; i++) bond_head[i] = -1; bond_n = 0; }
static void bond_add(uint32_t u, uint32_t v) {
    bond_to[bond_n] = (int)v; bond_next[bond_n] = bond_head[u]; bond_head[u] = bond_n++;
    bond_to[bond_n] = (int)u; bond_next[bond_n] = bond_head[v]; bond_head[v] = bond_n++;
}
static int bond_route(uint32_t s, uint32_t e) {
    static int32_t bp[N];
    uint32_t qh = 0, qt = 0;
    for (uint32_t i = 0; i < N; i++) bp[i] = -2;
    qbuf[qt++] = s; bp[s] = -1;
    while (qh < qt) {
        uint32_t u = qbuf[qh++];
        if (u == e) break;
        for (int k = 0; k < tdeg[u]; k++) { uint32_t v = tadj[u][k]; if (bp[v] == -2) { bp[v] = (int32_t)u; qbuf[qt++] = v; } }
        for (int b = bond_head[u]; b >= 0; b = bond_next[b]) { uint32_t v = (uint32_t)bond_to[b]; if (bp[v] == -2) { bp[v] = (int32_t)u; qbuf[qt++] = v; } }
    }
    if (bp[e] == -2) return -1;
    int n = 0;
    for (uint32_t x = e; x != s; x = (uint32_t)bp[x]) n++;
    return n;
}
static void run_family(int fam, uint64_t seed, int epochs, uint32_t fixed_pairs[64][2]) {
    printf("\n[%s]\n", fam_name[fam]);
    build_family(fam);
    long graph_edges = 0;
    for (uint32_t u = 0; u < N; u++) graph_edges += fdeg[u];
    printf("  graph: %ld undirected edges (avg degree %.2f)\n", graph_edges / 2, (double)graph_edges / N);

    if (fam == FAM_ONION || fam == FAM_ONION26) tree_onion(); else kruskal_tree(seed);
    printf("  tree: %ld edges (need %u) connected %d\n", t_nedges, N - 1, tree_connected());

    /* route cost, same pairs for every family; step count AND Euclidean stretch */
    rng_seed(5);
    long steps = 0, mx = 0, nsamp = 0;
    double stretch_sum = 0, stretch_max = 0;
    uint32_t path[N];
    for (int i = 0; i < 300; i++) {
        uint32_t a = rng_below(N), b = rng_below(N);
        if (a == b) continue;
        int np = tree_path(a, b, path);
        if (np > 0) {
            steps += np - 1; if (np - 1 > mx) mx = (long)(np - 1);
            double plen = 0;
            for (int k = 0; k + 1 < np; k++) plen += coord_dist(fam, path[k], path[k + 1]);
            double direct = coord_dist(fam, a, b);
            if (direct > 0) {
                double st = plen / direct;
                stretch_sum += st; if (st > stretch_max) stretch_max = st;
            }
            nsamp++;
        }
    }
    printf("  route (%ld random pairs): mean %.1f steps, max %ld | mean stretch %.2fx, max %.2fx\n",
           nsamp, (double)steps / (double)nsamp, mx, stretch_sum / (double)nsamp, stretch_max);

    /* lock 64 routes */
    lock_reset();
    for (int i = 0; i < 64; i++) {
        int np = tree_path(fixed_pairs[i][0], fixed_pairs[i][1], path);
        for (int k = 0; k + 1 < np; k++) lock_add(path[k], path[k + 1]);
    }
    printf("  locked: 64 routes -> %zu distinct edges\n", lock_count);

    /* encode unlocked keys at epoch 0 */
    static uint8_t free_codes[64][1024];
    static int free_len[64];
    uint32_t free_pairs[64][2];
    rng_seed(11);
    for (int i = 0; i < 64; i++) { free_pairs[i][0] = rng_below(N); free_pairs[i][1] = rng_below(N); }
    for (int i = 0; i < 64; i++) {
        int np = tree_path(free_pairs[i][0], free_pairs[i][1], path);
        free_len[i] = (np > 1 && np - 1 <= 1024) ? encode_route(path, np, free_codes[i]) : -1;
    }

    /* epochs of flips with a mover */
    rng_seed(seed ^ 0xA5A5A5A5A5A5A5A5ull);
    uint32_t mover = rng_below(N);
    int applied = 0;
    g_skip_nr0 = g_skip_nocand = 0;
    for (int e = 0; e < epochs; e++) {
        mover = fnb[mover][rng_below((uint32_t)fdeg[mover])];
        if (flip(mover)) applied++;
    }
    int locked_ok = 1;
    /* verify every locked edge is still a tree edge */
    for (uint32_t h = 0; h < LOCKCAP && locked_ok; h++) {
        uint64_t k = lockkey[h];
        if (!k) continue;
        uint32_t a = (uint32_t)(k >> 32), b = (uint32_t)k;
        if (!t_has(a, b)) locked_ok = 0;
    }
    int stale = 0;
    for (int i = 0; i < 64; i++)
        if (free_len[i] >= 0 && follow_route(free_pairs[i][0], free_codes[i], free_len[i]) != (int32_t)free_pairs[i][1]) stale++;

    printf("  after %d epochs (%d flips applied, %ld skipped no-removable-edge, %ld skipped no-candidate): edges %ld, connected %d, locked edges intact %d\n",
           epochs, applied, g_skip_nr0, g_skip_nocand, t_nedges, tree_connected(), locked_ok);
    printf("  unlocked old route keys now stale: %d/64 (the END address is still the identity)\n", stale);

    /* replay determinism: rebuild from scratch and compare hashes */
    uint64_t h1 = tree_hash();
    /* (rebuild at epoch 0 then replay again - same code path as a reader) */
    if (fam == FAM_ONION || fam == FAM_ONION26) tree_onion(); else kruskal_tree(seed);
    lock_reset();
    for (int i = 0; i < 64; i++) {
        int np = tree_path(fixed_pairs[i][0], fixed_pairs[i][1], path);
        for (int k = 0; k + 1 < np; k++) lock_add(path[k], path[k + 1]);
    }
    rng_seed(seed ^ 0xA5A5A5A5A5A5A5A5ull);
    mover = rng_below(N);
    for (int e = 0; e < epochs; e++) {
        mover = fnb[mover][rng_below((uint32_t)fdeg[mover])];
        flip(mover);
    }
    uint64_t h2 = tree_hash();
    printf("  replay hash %016llx == %016llx : %s\n",
           (unsigned long long)h1, (unsigned long long)h2, h1 == h2 ? "yes" : "NO");
}

int main(void) {
    const uint64_t SEED = 20261210ull;
    const int EPOCHS = 1000;

    rng_seed(99);
    uint32_t fixed_pairs[64][2];
    for (int i = 0; i < 64; i++) { fixed_pairs[i][0] = rng_below(N); fixed_pairs[i][1] = rng_below(N); }

    printf("=== SPANNING-FIELD PROBE: N=%u cells (144x144), seed %llu, %d epochs ===\n",
           N, (unsigned long long)SEED, EPOCHS);

    /* the stride used by the box families must be the real codec map at 37 */
    for (uint32_t i = 0; i < N; i++)
        if ((uint32_t)(((uint64_t)i * 37u) % N) != v6_slot(i)) { printf("stride check FAILED at %u\n", i); return 1; }
    printf("stride check: (i*37)%%20736 == v6_slot(i) on all %u cells\n", N);

    for (int fam = 0; fam < NFAM; fam++) run_family(fam, SEED, EPOCHS, fixed_pairs);

    /* --- adaptive stride: how much does the long-range stride matter? --- */
    printf("\n=== stride sweep (box6+HJ+stride s, epoch 0) ===\n");
    {
        const uint32_t strides[] = { 37, 41, 43, 47, 53, 97 };
        for (int si = 0; si < (int)(sizeof strides / sizeof strides[0]); si++) {
            g_stride = strides[si];
            build_family(FAM_BOX6_HJ37);
            kruskal_tree(SEED);
            printf("[s=%u]", strides[si]);
            print_route_metrics(FAM_BOX6_HJ37);
        }
        g_stride = 37;
    }

    /* --- onion ball growth (the grape bunch size) --- */
    printf("\n=== onion ball growth ===\n");
    print_onion_layers(FAM_ONION);
    print_onion_layers(FAM_ONION26);

    /* --- index bonds: registered bonds are 1-step shortcuts --- */
    printf("\n=== index bonds (box6 tree; each bond = 1-step shortcut) ===\n");
    build_family(FAM_BOX6);
    kruskal_tree(SEED);
    {
        const int bcounts[] = { 0, 16, 64, 256 };
        uint32_t pairs[300][2];
        rng_seed(5);
        for (int i = 0; i < 300; i++) { pairs[i][0] = rng_below(N); pairs[i][1] = rng_below(N); }
        rng_seed(99);
        uint32_t bu[256], bv[256];
        for (int i = 0; i < 256; i++) { bu[i] = rng_below(N); bv[i] = rng_below(N); }
        for (int bi = 0; bi < 4; bi++) {
            bonds_clear();
            for (int i = 0; i < bcounts[bi]; i++) bond_add(bu[i], bv[i]);
            long sum = 0, mx = 0;
            for (int i = 0; i < 300; i++) {
                if (pairs[i][0] == pairs[i][1]) continue;
                int d = bond_route(pairs[i][0], pairs[i][1]);
                if (d > 0) { sum += d; if (d > mx) mx = d; }
            }
            printf("  %3d bonds: mean %.1f steps, max %ld\n", bcounts[bi], (double)sum / 300.0, mx);
        }
    }

    /* --- bottom-up: quadtree spanning (1<4<16<64 in 8x8 blocks, 18x18 above) --- */
    printf("\n=== bottom-up tree (quadtree spanning) ===\n");
    tree_bottomup(SEED);
    printf("  tree: %ld edges (need %u), connected %d\n", t_nedges, N - 1, tree_connected());
    print_route_metrics(FAM_FLAT4);

    /* --- multi-origin onion: 8 origins = the initial 2^3 box --- */
    printf("\n=== multi-origin onion (8 origins = the 2^3 box, box6 graph) ===\n");
    {
        build_family(FAM_BOX6);
        uint32_t origins[8];
        int no = 0;
        for (uint32_t t = 0; t < 2; t++)
            for (uint32_t k = 0; k < 2; k++)
                for (uint32_t w = 0; w < 2; w++) origins[no++] = t * 1152u + k * W + w;
        int merged = tree_onion_multi(no, origins);
        printf("  origins %d, merge edges %d, tree %ld edges (need %u), connected %d\n",
               no, merged, t_nedges, N - 1, tree_connected());
        print_route_metrics(FAM_BOX6);
    }

    /* --- order locality: does baking in onion order keep a route in few lines? --- */
    printf("\n=== order locality (300 routes on the box26 onion tree, 64 B lines) ===\n");
    measure_order_locality();

    /* --- moving gate: the walker loops until the gate phase opens --- */
    printf("\n=== moving gate (wait for the gate phase, deterministic colours) ===\n");
    {
        static uint32_t path[N];
        kruskal_tree(SEED);
        int np = tree_path(0, N / 2, path);
        for (int k = 4; k <= 12; k += (k == 4 ? 2 : 6)) {
            uint32_t slide = 0;
            long wait_total = 0;
            long max_wait = 0;
            for (int i = 0; i + 1 < np; i++) {
                uint64_t key = lk(path[i], path[i + 1]);
                uint32_t colour = (uint32_t)((key * 0x9E3779B97F4A7C15ull) >> 59) % (uint32_t)k;
                long waited = 0;
                while ((colour + slide) % (uint32_t)k != 0) { slide++; waited++; }
                slide++; /* crossing consumes one tick */
                wait_total += waited;
                if (waited > max_wait) max_wait = waited;
            }
            printf("  gate period %2d: %d crossings, mean wait %.1f, max %ld ticks\n",
                   k, np - 1, (double)wait_total / (double)(np - 1), max_wait);
        }
    }

    /* --- 27-block view as identity: how unique is a local pattern? --- */
    printf("\n=== 27-block local signature as identity (box26 tree, epoch 0) ===\n");
    build_family(FAM_BOX26);
    kruskal_tree(SEED);
    {
        /* mask: which of the neighbours are tree edges (undirected)
         * trit: same, oriented 1 = parent / 2 = child relative to a BFS root */
        static int32_t par[N];
        uint32_t qh = 0, qt = 0;
        for (uint32_t i = 0; i < N; i++) par[i] = -2;
        qbuf[qt++] = 0; par[0] = -1;
        while (qh < qt) {
            uint32_t u = qbuf[qh++];
            for (int k = 0; k < tdeg[u]; k++) { uint32_t v = tadj[u][k]; if (par[v] == -2) { par[v] = (int32_t)u; qbuf[qt++] = v; } }
        }
        /* hash masks: 26-bit undirected, 52-bit directed (2 bits per neighbour) */
        static uint32_t hmask[1u << 16];
        memset(hmask, 0, sizeof hmask);
        long distinct_mask = 0, max_mask = 0;
        static uint64_t htrit[1u << 16];
        memset(htrit, 0, sizeof htrit);
        long distinct_trit = 0, max_trit = 0;
        /* open addressing, key stored next to the count */
        static uint32_t kmask[1u << 16];
        static uint64_t ktrit[1u << 16];
        memset(kmask, 0xFF, sizeof kmask);
        memset(ktrit, 0, sizeof ktrit);
        long seen_mask_slots = 0;
        for (uint32_t u = 0; u < N; u++) {
            uint32_t mask = 0;
            uint64_t trit = 0;
            for (int k = 0; k < fdeg[u]; k++) {
                uint32_t v = fnb[u][k];
                if (t_has(u, v)) {
                    int d = 0;
                    for (int j = 0; j < fdeg[u]; j++) if (fnb[u][j] == v) { d = j; break; }
                    mask |= 1u << d;
                    trit |= (uint64_t)(par[v] == (int32_t)u ? 2 : 1) << (2 * d);
                }
            }
            /* undirected mask */
            size_t h = (size_t)((mask * 2654435761u) >> 16) & 0xFFFF;
            while (kmask[h] != 0xFFFFFFFFu && kmask[h] != mask) h = (h + 1) & 0xFFFF;
            if (kmask[h] == 0xFFFFFFFFu) { kmask[h] = mask; hmask[h] = 0; seen_mask_slots++; }
            hmask[h]++;
            if (hmask[h] > max_mask) max_mask = hmask[h];
            /* directed trit pattern */
            size_t h2 = (size_t)((trit * 0x9E3779B97F4A7C15ull) >> 48) & 0xFFFF;
            while (ktrit[h2] != 0 && ktrit[h2] != trit) h2 = (h2 + 1) & 0xFFFF;
            if (ktrit[h2] == 0) ktrit[h2] = trit;
            htrit[h2]++;
            if (htrit[h2] > max_trit) max_trit = htrit[h2];
        }
        distinct_mask = seen_mask_slots;
        for (size_t i = 0; i < 0x10000; i++) if (ktrit[i]) distinct_trit++;
        printf("  undirected 26-bit edge mask : %ld distinct patterns, max multiplicity %ld\n", distinct_mask, max_mask);
        printf("  directed 26-position trits  : %ld distinct patterns, max multiplicity %ld\n", distinct_trit, max_trit);
        printf("  (a pattern names a CLASS of cells, not one cell)\n");
    }


    /* --- checkpointed replay: snapshot + log instead of epoch 0 every time --- */
    printf("\n=== checkpointed replay (LSM: snapshot + log) ===\n");
    {
        const int E = 1000;
        static Checkpoint cp;
        static uint32_t path2[N];
        uint32_t mv = 0;

        build_family(FAM_BOX6_HJ37);
        kruskal_tree(SEED);
        lock_reset();
        for (int i = 0; i < 64; i++) {
            int np = tree_path(fixed_pairs[i][0], fixed_pairs[i][1], path2);
            for (int k = 0; k + 1 < np; k++) lock_add(path2[k], path2[k + 1]);
        }

        clock_t t0 = clock();
        run_epochs(SEED, 0, E, &mv, NULL, 0);
        double t_full = (double)(clock() - t0) / CLOCKS_PER_SEC;
        uint64_t h_full = tree_hash();

        kruskal_tree(SEED);
        t0 = clock();
        run_epochs(SEED, 0, E / 2, &mv, &cp, E / 2);
        double t_half = (double)(clock() - t0) / CLOCKS_PER_SEC;

        cp_restore(&cp, &mv);
        t0 = clock();
        run_epochs(SEED, E / 2, E, &mv, NULL, 0);
        double t_resume = (double)(clock() - t0) / CLOCKS_PER_SEC;
        uint64_t h_res = tree_hash();

        printf("  full replay 0..%d          : %.2fs  hash %016llx\n", E, t_full, (unsigned long long)h_full);
        printf("  checkpoint at %d + resume : %.2fs + %.2fs = %.2fs  hash %016llx\n",
               E / 2, t_half, t_resume, t_half + t_resume, (unsigned long long)h_res);
        printf("  resumed tree == full replay: %s\n", h_full == h_res ? "yes" : "NO");
        printf("  checkpoint size: %.1f MB (tree + rng + mover + epoch); packed tree alone %u B\n",
               (double)sizeof(Checkpoint) / (1024.0 * 1024.0), (N - 1) * 4);
        printf("  with a checkpoint every X epochs, replay work is at most X epochs\n");
    }

    /* --- delta checkpoint: snapshot + flip log instead of a snapshot every X --- */
    printf("\n=== delta checkpoint (snapshot + flip log = WAL) ===\n");
    {
        const int E = 1000;
        static Checkpoint cp2;
        static uint32_t path2[N];
        uint32_t mv = 0;

        build_family(FAM_BOX6_HJ37);
        kruskal_tree(SEED);
        lock_reset();
        for (int i = 0; i < 64; i++) {
            int np = tree_path(fixed_pairs[i][0], fixed_pairs[i][1], path2);
            for (int k = 0; k + 1 < np; k++) lock_add(path2[k], path2[k + 1]);
        }
        g_flip_logging = 0;
        run_epochs(SEED, 0, E / 2, &mv, &cp2, E / 2);
        g_flip_logging = 1;
        g_flip_nlog = 0;
        run_epochs(SEED, E / 2, E, &mv, NULL, 0);
        g_flip_logging = 0;
        uint64_t h_full = tree_hash();

        cp_restore(&cp2, &mv);
        for (long i = 0; i < g_flip_nlog; i++) {
            t_del(g_flip_log[i].ru, g_flip_log[i].rv);
            t_add(g_flip_log[i].au, g_flip_log[i].av);
        }
        uint64_t h_wal = tree_hash();

        printf("  %ld flips logged for epochs %d..%d: %ld B at 16 B/flip (8 B packed)\n",
               g_flip_nlog, E / 2, E, g_flip_nlog * 16);
        printf("  checkpoint + WAL hash %016llx == full replay %016llx : %s\n",
               (unsigned long long)h_wal, (unsigned long long)h_full, h_wal == h_full ? "yes" : "NO");
        printf("  per-epoch cost: WAL %.2f B/epoch vs full snapshot %.1f B/epoch at X=%d\n",
               16.0 * (double)g_flip_nlog / (double)(E / 2),
               (double)((N - 1) * 4) / (double)(E / 2), E / 2);
        printf("  break-even: WAL pays while X < %.0f epochs\n",
               (double)((N - 1) * 4) / (16.0 * (double)g_flip_nlog / (double)(E / 2)));
    }

    /* --- lock saturation: where does churn stop? --- */
    printf("\n=== lock saturation (box6+HJ+37, 1000 epochs) ===\n");
    {
        static uint32_t lp[4096][2];
        static uint32_t path2[N];
        rng_seed(99);
        for (int i = 0; i < 4096; i++) { lp[i][0] = rng_below(N); lp[i][1] = rng_below(N); }
        build_family(FAM_BOX6_HJ37);
        for (int lc = 64; lc <= 4096; lc *= 4) {
            kruskal_tree(SEED);
            lock_reset();
            for (int i = 0; i < lc; i++) {
                int np = tree_path(lp[i][0], lp[i][1], path2);
                for (int k = 0; k + 1 < np; k++) lock_add(path2[k], path2[k + 1]);
            }
            size_t locked_edges = lock_count;
            uint32_t mv = 0;
            g_flip_ok = 0;
            run_epochs(SEED, 0, 1000, &mv, NULL, 0);
            printf("  %4d locked routes -> %5zu locked edges (%4.1f%% of the tree) | %ld flips applied / 1000 epochs\n",
                   lc, locked_edges, 100.0 * (double)locked_edges / (double)(N - 1), g_flip_ok);
        }
    }

    printf("\n=== stored metadata (the tree itself is never stored) ===\n");
    printf("  packed tree, 1 epoch snapshot : %u edges x 4 B (2 x uint16) = %u B\n",
           N - 1, (N - 1) * 4);
    printf("  replay metadata (seed,epoch,64 pointer pairs as JSON): ~%d B\n",
           64 + 64 * 2 * 6);
    printf("  ratio tree-storage / metadata : ~%.0fx\n", (double)((N - 1) * 4) / (double)(64 + 64 * 2 * 6));
    return 0;
}
