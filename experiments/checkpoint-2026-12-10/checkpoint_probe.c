/* checkpoint_probe.c - checkpoint interval vs replay work on the real 20736 field.
 *
 * Question: a checkpoint is the whole state a reader needs to continue the
 * exact same rng stream (tree adjacency + rng state + mover + epoch).  How
 * often should one be taken?  Smaller X = less replay, more storage.
 *
 * Fixed here: E = 10000 epochs, the box6+HJ+stride37 field graph (the same
 * family as experiments/spanning-field-2026-12-10/spanning_field_probe.c,
 * copied primitives only - that file is not included or edited), seed
 * 20261210, no locked edges.
 *
 * Swept: X in {100, 250, 500, 1000, 2500, 5000}.
 *
 * Per X, measured:
 *   - K = E/X checkpoints (at epochs 0, X, 2X, ..., E-X; a checkpoint at E is
 *     never reachable-forward from a target < E, so it is not kept)
 *   - packed storage K * CP_BYTES, CP_BYTES = 20735 edges * 4 B (2 x uint16)
 *     + 16 B state (rng 8 + mover 4 + epoch 4)
 *   - replay work to a uniformly random target epoch: mean / max epochs
 *   - wall time to answer one query = unpack checkpoint + replay to target
 *   - NVERIFY sampled targets: resumed tree hash == the full-replay hash
 *     recorded at that epoch during the single continuous run 0..E
 *
 * The tree hash is canonical (per node, higher neighbours sorted) because a
 * packed edge list cannot preserve the live adjacency order - the tree is
 * the same set of edges, so the hash must not depend on insertion order.
 *
 * No consumer yet: experiment only (experiments/checkpoint-2026-12-10/).
 * Build: gcc -O2 -std=gnu11 -I../../core -o checkpoint_probe checkpoint_probe.c
 */
#include <stdio.h>
#include <stdint.h>
#include <inttypes.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>

#ifdef _WIN32
#include <windows.h>
#endif

#include "geo_hyper_jump.h"
#include "kis_codec_v6.h"

#define N 20736u
#define W 144u
#define ND 30   /* max graph degree: 26 (full cube) + HJ + stride37 */
#define TD 34   /* max tree degree */
#define NEDGE (N - 1)

#define EPOCHS 10000
#define SEED 20261210ull
#define NVERIFY 3
#define NQUERY 100

/* ---------------- high-resolution clock ---------------- */
static double now_sec(void) {
#ifdef _WIN32
    static LARGE_INTEGER freq;
    static int init;
    LARGE_INTEGER c;
    if (!init) { QueryPerformanceFrequency(&freq); init = 1; }
    QueryPerformanceCounter(&c);
    return (double)c.QuadPart / (double)freq.QuadPart;
#else
    return (double)clock() / (double)CLOCKS_PER_SEC;
#endif
}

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
/* separate stream: choose sample targets without touching the main stream */
static uint64_t mix64(uint64_t *s) {
    *s += 0x9E3779B97F4A7C15ull;
    uint64_t z = *s;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}

/* ---------------- field graph: box6 + HJ + stride37 ---------------- */
static int fdeg[N];
static uint32_t fnb[N][ND];
static const uint32_t G_STRIDE = 37;

static void fam_add(uint32_t u, uint32_t v) {
    for (int k = 0; k < fdeg[u]; k++) if (fnb[u][k] == v) return;
    fnb[u][fdeg[u]++] = v;
    fnb[v][fdeg[v]++] = u;
}
static void build_field(void) {
    memset(fdeg, 0, sizeof fdeg);
    for (uint32_t i = 0; i < N; i++) {
        /* the field's own box: i = t*1152 + k*144 + w  (18 tes x 8 cube x 144) */
        uint32_t t = i / 1152u, k = (i / W) % 8u, w = i % W;
        fam_add(i, t * 1152u + k * W + (w + 1) % W);                    /* ring   */
        fam_add(i, t * 1152u + ((k + 1) % 8u) * W + w);                  /* cube   */
        fam_add(i, ((t + 1) % 18u) * 1152u + k * W + w);                 /* stack  */
        fam_add(i, t * 1152u + k * W + hj3_jump(w));                     /* HJ     */
        fam_add(i, (uint32_t)(((uint64_t)i * G_STRIDE) % N));            /* stride */
    }
}

/* ---------------- spanning tree ---------------- */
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

/* ---------------- flip (mover-weighted; no locked edges in this probe) ---------------- */
static uint32_t flip_path[N];
static long g_flip_ok;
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
        int ri = (int)rng_below((uint32_t)(np - 1));
        t_del(flip_path[ri], flip_path[ri + 1]);
        t_add(u, v);
        g_flip_ok++;
        return 1;
    }
    return 0;
}

/* ---------------- canonical tree hash (FNV-1a over sorted edge list) ----------------
 * Per node the higher neighbours are sorted, so the hash depends only on the
 * edge SET - a packed checkpoint restores the same set in another order. */
static uint64_t tree_hash(void) {
    uint64_t h = 1469598103934665603ull;
    uint32_t hi[TD];
    for (uint32_t u = 0; u < N; u++) {
        int n = 0;
        for (int k = 0; k < tdeg[u]; k++) if (tadj[u][k] > u) hi[n++] = tadj[u][k];
        for (int i = 1; i < n; i++) {
            uint32_t x = hi[i]; int j = i - 1;
            while (j >= 0 && hi[j] > x) { hi[j + 1] = hi[j]; j--; }
            hi[j + 1] = x;
        }
        for (int k = 0; k < n; k++) {
            uint32_t v = hi[k];
            for (int b = 0; b < 4; b++) { h ^= (u >> (8 * b)) & 0xFF; h *= 1099511628211ull; }
            for (int b = 0; b < 4; b++) { h ^= (v >> (8 * b)) & 0xFF; h *= 1099511628211ull; }
        }
    }
    return h;
}

/* ---------------- packed checkpoint ----------------
 * 20735 edges as 2 x uint16 + 16 B state.  sizeof(PackedCp) is 82960 because
 * of 8-byte alignment padding; the packed format itself is CP_BYTES. */
typedef struct {
    uint64_t rng;
    uint32_t mover;
    int32_t  epoch;
    uint16_t eu[NEDGE], ev[NEDGE];
} PackedCp;

#define CP_BYTES ((size_t)NEDGE * 4u + 16u)

static void cp_pack(PackedCp *cp, int epoch, uint32_t mover) {
    cp->rng = rng_s;
    cp->mover = mover;
    cp->epoch = epoch;
    long n = 0;
    for (uint32_t u = 0; u < N; u++)
        for (int k = 0; k < tdeg[u]; k++) {
            uint32_t v = tadj[u][k];
            if (u < v) { cp->eu[n] = (uint16_t)u; cp->ev[n] = (uint16_t)v; n++; }
        }
    if (n != (long)NEDGE) { fprintf(stderr, "pack: %ld edges, expected %u\n", n, NEDGE); exit(1); }
}
static void cp_unpack(const PackedCp *cp, uint32_t *mover) {
    t_clear();
    for (long i = 0; i < (long)NEDGE; i++) t_add(cp->eu[i], cp->ev[i]);
    rng_s = cp->rng;
    *mover = cp->mover;
}

/* ---------------- replay epochs [from, to) ---------------- */
static void replay(int from, int to, uint32_t *mover) {
    for (int e = from; e < to; e++) {
        *mover = fnb[*mover][rng_below((uint32_t)fdeg[*mover])];
        flip(*mover);
    }
}

/* ---------------- one interval X ---------------- */
static void sweep_one(int X, int E) {
    const int K = E / X;
    PackedCp *cps = (PackedCp *)malloc((size_t)K * sizeof(PackedCp));
    if (!cps) { fprintf(stderr, "oom\n"); exit(1); }

    /* state at epoch 0 = Kruskal tree + seeded rng + first mover */
    kruskal_tree(SEED);
    rng_seed(SEED ^ 0xA5A5A5A5A5A5A5A5ull);
    uint32_t mover = rng_below(N);
    cp_pack(&cps[0], 0, mover);

    /* verification targets: NVERIFY uniform samples, sorted, separate stream */
    int tgt[NVERIFY];
    uint64_t ts = 0xC0FFEE123456789ull ^ (uint64_t)X;
    for (int i = 0; i < NVERIFY; i++) tgt[i] = (int)(mix64(&ts) % (uint64_t)E);
    for (int i = 1; i < NVERIFY; i++) {
        int x = tgt[i], j = i - 1;
        while (j >= 0 && tgt[j] > x) { tgt[j + 1] = tgt[j]; j--; }
        tgt[j + 1] = x;
    }
    uint64_t h_at[NVERIFY];
    int ti = 0;
    if (tgt[0] == 0) { h_at[0] = tree_hash(); ti = 1; }

    /* the single continuous run 0..E: stores checkpoints, records hashes */
    double t0 = now_sec();
    for (int e = 0; e < E; e++) {
        mover = fnb[mover][rng_below((uint32_t)fdeg[mover])];
        flip(mover);
        int ep = e + 1;
        if (ep % X == 0 && ep < E) cp_pack(&cps[ep / X], ep, mover);
        while (ti < NVERIFY && tgt[ti] == ep) { h_at[ti] = tree_hash(); ti++; }
    }
    double t_build = now_sec() - t0;

    /* verification: resume from nearest checkpoint, compare with full replay */
    int all_ok = 1;
    for (int i = 0; i < NVERIFY; i++) {
        int c = tgt[i] / X, base = c * X;
        uint32_t mv;
        cp_unpack(&cps[c], &mv);
        replay(base, tgt[i], &mv);
        uint64_t h = tree_hash();
        int ok = (h == h_at[i]);
        all_ok &= ok;
        printf("    X=%4d target %5d (cp %5d + replay %4d): %016" PRIx64 " vs %016" PRIx64 " : %s\n",
               X, tgt[i], base, tgt[i] - base, h, h_at[i], ok ? "yes" : "NO");
    }

    /* independent cross-check for one interval: a fresh full replay from 0 */
    if (X == 1000) {
        kruskal_tree(SEED);
        rng_seed(SEED ^ 0xA5A5A5A5A5A5A5A5ull);
        uint32_t mv2 = rng_below(N);
        replay(0, tgt[0], &mv2);
        printf("    X=%4d fresh full replay 0..%d reproduces %016" PRIx64 " : %s\n",
               X, tgt[0], h_at[0], tree_hash() == h_at[0] ? "yes" : "NO");
    }

    /* timed queries: unpack + replay, uniform targets, separate stream */
    uint64_t qs = 0xABCDEF987654321ull ^ (uint64_t)X;
    double tsum = 0, tmax = 0, rsum = 0;
    long rsum_ep = 0, rmax_ep = 0;
    for (int q = 0; q < NQUERY; q++) {
        int t = (int)(mix64(&qs) % (uint64_t)E);
        int c = t / X, base = c * X;
        uint32_t mv;
        double a = now_sec();
        cp_unpack(&cps[c], &mv);
        replay(base, t, &mv);
        double dt = now_sec() - a;
        int rep = t - base;
        tsum += dt; if (dt > tmax) tmax = dt;
        rsum_ep += rep; if (rep > rmax_ep) rmax_ep = rep;
        rsum += (double)rep;
    }

    printf("%5d | %11d | %13.3f | %8.1f (%5.1f) | %7ld (%4d) | %7.3f / %7.3f | build %5.2fs%s\n",
           X, K, (double)K * (double)CP_BYTES / (1024.0 * 1024.0),
           rsum / NQUERY, (double)(X - 1) / 2.0,
           rmax_ep, X - 1,
           tsum / NQUERY * 1000.0, tmax * 1000.0,
           t_build, all_ok ? "" : "  <-- HASH MISMATCH");

    free(cps);
}

int main(void) {
    printf("=== CHECKPOINT PROBE: N=%u cells (144x144), box6+HJ+stride37, seed %" PRIu64 ", E=%d ===\n",
           N, SEED, EPOCHS);
    printf("packed checkpoint: %" PRIu64 " B (%u edges x 4 B + 16 B state)   working adjacency: %.2f MB\n\n",
           (uint64_t)CP_BYTES, NEDGE,
           ((double)sizeof tdeg + (double)sizeof tadj) / (1024.0 * 1024.0));

    /* the stride used by the field graph must be the real codec map at 37 */
    for (uint32_t i = 0; i < N; i++)
        if ((uint32_t)(((uint64_t)i * 37u) % N) != v6_slot(i)) { printf("stride check FAILED at %u\n", i); return 1; }
    printf("stride check: (i*37)%%20736 == v6_slot(i) on all %u cells\n", N);

    build_field();
    printf("field graph: ");
    {
        long ge = 0;
        for (uint32_t u = 0; u < N; u++) ge += fdeg[u];
        printf("%ld undirected edges (avg degree %.2f)\n", ge / 2, (double)ge / N);
    }

    printf("\n%5s | %11s | %13s | %17s | %15s | %21s |\n",
           "X", "checkpoints", "storage (MB)", "mean replay (ep)", "max replay (ep)", "time/query (ms)");
    printf("------+-------------+---------------+-------------------+-----------------+-----------------------\n");

    const int xs[] = { 100, 250, 500, 1000, 2500, 5000 };
    for (int i = 0; i < (int)(sizeof xs / sizeof xs[0]); i++) sweep_one(xs[i], EPOCHS);

    printf("\nformula: storage ~ (E/X) * %" PRIu64 " B = (E/X) * 81 KB   |   replay <= X-1 epochs (mean (X-1)/2)\n",
           (uint64_t)CP_BYTES);
    printf("knee: doubling X halves storage but doubles worst-case latency; the product is constant.\n");
    return 0;
}
