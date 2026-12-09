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
enum { FAM_FLAT4, FAM_FLAT8, FAM_BOX6, FAM_BOX6_HJ, FAM_BOX6_37, FAM_BOX6_HJ37, FAM_BOX26, FAM_BOX26_HJ37, NFAM };
static const char *fam_name[NFAM] = {
    "flat4 (144x144 grid)", "flat8 (+diagonals)", "box6 (18x8x144 axes)",
    "box6+HJ", "box6+stride37", "box6+HJ+stride37",
    "box26 (6 faces + 12 edges + 8 corners = 13 axes)", "box26+HJ+stride37"
};

static int fdeg[N];
static uint32_t fnb[N][ND];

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
            int full26 = (fam == FAM_BOX26 || fam == FAM_BOX26_HJ37);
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
            if (fam == FAM_BOX6_HJ || fam == FAM_BOX6_HJ37 || fam == FAM_BOX26_HJ37)
                fam_add(i, t * 1152u + k * W + hj3_jump(w));                               /* HJ     */
            if (fam == FAM_BOX6_37 || fam == FAM_BOX6_HJ37 || fam == FAM_BOX26_HJ37)
                fam_add(i, v6_slot(i));                                                       /* stride37 */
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
static uint32_t flip_path[N];
static int flip_rem[N];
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
        if (!nc) continue;
        uint32_t v = cand[rng_below((uint32_t)nc)];
        int np = tree_path(u, v, flip_path);
        if (np < 2) continue;
        int nr = 0;
        for (int i = 0; i + 1 < np; i++) if (!lock_has(flip_path[i], flip_path[i + 1])) flip_rem[nr++] = i;
        if (!nr) continue;
        int ri = flip_rem[rng_below((uint32_t)nr)];
        t_del(flip_path[ri], flip_path[ri + 1]);
        t_add(u, v);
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

/* ---------------- one family receipt ---------------- */
static void run_family(int fam, uint64_t seed, int epochs, uint32_t fixed_pairs[64][2]) {
    printf("\n[%s]\n", fam_name[fam]);
    build_family(fam);
    long graph_edges = 0;
    for (uint32_t u = 0; u < N; u++) graph_edges += fdeg[u];
    printf("  graph: %ld undirected edges (avg degree %.2f)\n", graph_edges / 2, (double)graph_edges / N);

    kruskal_tree(seed);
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

    printf("  after %d epochs (%d flips applied): edges %ld, connected %d, locked edges intact %d\n",
           epochs, applied, t_nedges, tree_connected(), locked_ok);
    printf("  unlocked old route keys now stale: %d/64 (the END address is still the identity)\n", stale);

    /* replay determinism: rebuild from scratch and compare hashes */
    uint64_t h1 = tree_hash();
    /* (rebuild at epoch 0 then replay again - same code path as a reader) */
    kruskal_tree(seed);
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
    for (int fam = 0; fam < NFAM; fam++) run_family(fam, SEED, EPOCHS, fixed_pairs);

    /* metadata accounting: what is actually STORED */
    printf("\n=== stored metadata (the tree itself is never stored) ===\n");
    printf("  packed tree, 1 epoch snapshot : %u edges x 4 B (2 x uint16) = %u B\n",
           N - 1, (N - 1) * 4);
    printf("  replay metadata (seed,epoch,64 pointer pairs as JSON): ~%d B\n",
           64 + 64 * 2 * 6);
    printf("  ratio tree-storage / metadata : ~%.0fx\n", (double)((N - 1) * 4) / (double)(64 + 64 * 2 * 6));
    return 0;
}
