/* ust_flip_probe.c - uniform spanning trees (Wilson), Kruskal bias,
 * invariant-preserving edge flips, and a replayable flip (tombstone) chain.
 *
 * Origin: Gemini PoC "Edge-Flip Spanning Tree Maze & Continuous Tile Handoff"
 * (8x8 grid, randomized Kruskal + cycle-exchange flips).  This probe keeps the
 * structure and replaces the generator with a real UST (Wilson 1996), then
 * measures the difference against exact marginals instead of trusting names.
 *
 * No consumer yet: experiment only (experiments/ust-flip-2026-12-08/).
 * Build: gcc -O2 -std=c11 -o ust_flip_probe ust_flip_probe.c -lm
 * Run:   ./ust_flip_probe [samples]
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>

#define N 8
#define V (N * N)
#define MAXE (2 * N * (N - 1))

/* ---------- deterministic RNG ---------- */
static uint64_t rng_state = 0x9E3779B97F4A7C15ull;
static uint32_t rnd(uint32_t n) {
    rng_state ^= rng_state << 13;
    rng_state ^= rng_state >> 7;
    rng_state ^= rng_state << 17;
    return (uint32_t)(rng_state % n);
}

/* ---------- 8x8 grid ---------- */
static int adj[V][4], deg[V];
static int eu[MAXE], ev[MAXE], ne;
static void build_grid(void) {
    ne = 0;
    for (int r = 0; r < N; r++) for (int c = 0; c < N; c++) {
        int i = r * N + c;
        deg[i] = 0;
        if (r > 0)   adj[i][deg[i]++] = i - N;
        if (r < N - 1) adj[i][deg[i]++] = i + N;
        if (c > 0)   adj[i][deg[i]++] = i - 1;
        if (c < N - 1) adj[i][deg[i]++] = i + 1;
    }
    for (int u = 0; u < V; u++)
        for (int k = 0; k < deg[u]; k++) {
            int v = adj[u][k];
            if (u < v) { eu[ne] = u; ev[ne] = v; ne++; }
        }
}

/* ---------- tree as 64-bit adjacency bitmask ---------- */
static void t_add(uint64_t *t, int u, int v) { t[u] |= 1ull << v; t[v] |= 1ull << u; }
static void t_del(uint64_t *t, int u, int v) { t[u] &= ~(1ull << v); t[v] &= ~(1ull << u); }
static int  t_has(const uint64_t *t, int u, int v) { return (int)((t[u] >> v) & 1u); }
static int  t_edges(const uint64_t *t) {
    int e = 0;
    for (int u = 0; u < V; u++) e += __builtin_popcountll(t[u]);
    return e / 2;
}
static int t_connected(const uint64_t *t) {
    uint64_t seen = 1ull, frontier = 1ull;
    while (frontier) {
        uint64_t nxt = 0;
        for (int u = 0; u < V; u++)
            if ((frontier >> u) & 1u) nxt |= t[u];
        nxt &= ~seen;
        seen |= nxt;
        frontier = nxt;
    }
    return seen == ~0ull;
}

/* ---------- generators ---------- */
static void tree_wilson(uint64_t *t) {
    memset(t, 0, V * sizeof(uint64_t));
    int in[V] = {0}, next[V], order[V], n = 0;
    int root = (int)rnd(V);
    in[root] = 1;
    for (int v = 0; v < V; v++) if (v != root) order[n++] = v;
    for (int i = n - 1; i > 0; i--) { int j = (int)rnd((uint32_t)i + 1); int tmp = order[i]; order[i] = order[j]; order[j] = tmp; }
    for (int k = 0; k < n; k++) {
        int v = order[k];
        if (in[v]) continue;
        int u = v;
        while (!in[u]) { next[u] = adj[u][rnd((uint32_t)deg[u])]; u = next[u]; }
        u = v;
        while (!in[u]) { in[u] = 1; t_add(t, u, next[u]); u = next[u]; }
    }
}

static int dsu_par[V];
static int dsu_find(int x) { while (dsu_par[x] != x) { dsu_par[x] = dsu_par[dsu_par[x]]; x = dsu_par[x]; } return x; }
static void tree_kruskal(uint64_t *t) {
    memset(t, 0, V * sizeof(uint64_t));
    int idx[MAXE];
    for (int i = 0; i < ne; i++) idx[i] = i;
    for (int i = ne - 1; i > 0; i--) { int j = (int)rnd((uint32_t)i + 1); int tmp = idx[i]; idx[i] = idx[j]; idx[j] = tmp; }
    for (int i = 0; i < V; i++) dsu_par[i] = i;
    for (int k = 0; k < ne; k++) {
        int e = idx[k], a = dsu_find(eu[e]), b = dsu_find(ev[e]);
        if (a != b) { dsu_par[a] = b; t_add(t, eu[e], ev[e]); }
    }
}

/* ---------- exact tree counts (Kirchhoff) ----------
 * Bareiss overflows i128: the intermediate products are far wider than the
 * final tau.  Compute the determinant modulo two primes and CRT them back -
 * exact because tau < P1*P2. */
typedef __int128 i128;
#define P1 2305843009213693951ull   /* 2^61-1, prime */
#define P2 1000000007ull            /* prime          */

static uint64_t modpow(uint64_t b, uint64_t e, uint64_t p) {
    uint64_t r = 1;
    b %= p;
    while (e) {
        if (e & 1u) r = (uint64_t)((__uint128_t)r * b % p);
        b = (uint64_t)((__uint128_t)b * b % p);
        e >>= 1;
    }
    return r;
}
static uint64_t det_mod(uint64_t *M, int n, uint64_t p) {
    uint64_t det = 1;
    for (int k = 0; k < n; k++) {
        int sw = -1;
        for (int i = k; i < n; i++) if (M[i * n + k]) { sw = i; break; }
        if (sw < 0) return 0;
        if (sw != k) {
            for (int j = 0; j < n; j++) { uint64_t tmp = M[k * n + j]; M[k * n + j] = M[sw * n + j]; M[sw * n + j] = tmp; }
            det = (p - det) % p;
        }
        uint64_t piv = M[k * n + k];
        det = (uint64_t)((__uint128_t)det * piv % p);
        uint64_t inv = modpow(piv, p - 2, p);
        for (int i = k + 1; i < n; i++) {
            uint64_t f = (uint64_t)((__uint128_t)M[i * n + k] * inv % p);
            if (!f) continue;
            for (int j = k; j < n; j++)
                M[i * n + j] = (uint64_t)((M[i * n + j] + (p - f) * (__uint128_t)M[k * n + j]) % p);
        }
    }
    return det;
}
static i128 crt2(uint64_t r1, uint64_t r2) {
    uint64_t diff = (uint64_t)((r2 + P2 - r1 % P2) % P2);
    uint64_t inv = modpow(P1 % P2, P2 - 2, P2);
    uint64_t k = (uint64_t)((__uint128_t)diff * inv % P2);
    return (i128)r1 + (i128)P1 * (i128)k;
}
static char *i128_str(i128 x, char *buf) {
    char tmp[64];
    int n = 0, neg = 0, k = 0;
    if (x < 0) { neg = 1; x = -x; }
    if (x == 0) tmp[n++] = '0';
    while (x > 0) { tmp[n++] = (char)('0' + (int)(x % 10)); x /= 10; }
    if (neg) buf[k++] = '-';
    while (n) buf[k++] = tmp[--n];
    buf[k] = 0;
    return buf;
}

/* tau(G) with cu<0, or tau(G/e) contracting edge (cu,cv) */
static i128 tau_of(int cu, int cv) {
    static uint64_t L[V * V], M[V * V];
    int keep[V], nv = 0;
    for (int x = 0; x < V; x++) keep[x] = -1;
    for (int x = 0; x < V; x++) {
        if (cv >= 0 && x == cv) continue;
        keep[x] = nv++;
    }
    if (cv >= 0) keep[cv] = keep[cu];
    int m = nv - 1;
    uint64_t r[2];
    uint64_t primes[2] = { P1, P2 };
    for (int pi = 0; pi < 2; pi++) {
        uint64_t p = primes[pi];
        memset(L, 0, sizeof(uint64_t) * (size_t)nv * (size_t)nv);
        for (int e = 0; e < ne; e++) {
            int a = eu[e], b = ev[e];
            if (cv >= 0 && ((a == cu && b == cv) || (a == cv && b == cu))) continue;
            int ia = keep[a], ib = keep[b];
            if (ia == ib) continue;
            L[ia * nv + ib] = (L[ia * nv + ib] + p - 1) % p;
            L[ib * nv + ia] = (L[ib * nv + ia] + p - 1) % p;
            L[ia * nv + ia] = (L[ia * nv + ia] + 1) % p;
            L[ib * nv + ib] = (L[ib * nv + ib] + 1) % p;
        }
        for (int i = 0; i < m; i++)
            for (int j = 0; j < m; j++) M[i * m + j] = L[i * nv + j];
        r[pi] = det_mod(M, m, p);
    }
    return crt2(r[0], r[1]);
}

/* ---------- tree path (BFS inside the tree) ---------- */
static int tree_path(const uint64_t *t, int src, int dst, int *path) {
    int prev[V], q[V], qh = 0, qt = 0;
    for (int i = 0; i < V; i++) prev[i] = -2;
    q[qt++] = src; prev[src] = -1;
    while (qh < qt) {
        int u = q[qh++];
        if (u == dst) break;
        for (int k = 0; k < deg[u]; k++) {
            int v = adj[u][k];
            if (t_has(t, u, v) && prev[v] == -2) { prev[v] = u; q[qt++] = v; }
        }
    }
    if (prev[dst] == -2) return -1;
    int n = 0, cur = dst;
    while (cur != src) { path[n++] = cur; cur = prev[cur]; }
    path[n++] = src;
    for (int i = 0; i < n / 2; i++) { int tmp = path[i]; path[i] = path[n - 1 - i]; path[n - 1 - i] = tmp; }
    return n;
}

/* ---------- main ---------- */
int main(int argc, char **argv) {
    long samples = (argc > 1) ? atol(argv[1]) : 20000;
    build_grid();
    printf("=== UST-FLIP PROBE: %dx%d grid (%d nodes, %d edges) ===\n", N, N, V, ne);

    i128 tau = tau_of(-1, -1);
    char buf[64];
    printf("\n-- exact counts (Kirchhoff) --\n  tau(G) = %s\n", i128_str(tau, buf));

    /* exact edge marginals P(e in UST) = tau(G/e) / tau(G) */
    static long double p_exact[MAXE];
    for (int e = 0; e < ne; e++)
        p_exact[e] = (long double)tau_of(eu[e], ev[e]) / (long double)tau;

    static uint64_t t[V];
    static long cnt_w[MAXE], cnt_k[MAXE];
    memset(cnt_w, 0, sizeof cnt_w);
    memset(cnt_k, 0, sizeof cnt_k);
    for (long s = 0; s < samples; s++) {
        tree_wilson(t);
        for (int e = 0; e < ne; e++) if (t_has(t, eu[e], ev[e])) cnt_w[e]++;
        tree_kruskal(t);
        for (int e = 0; e < ne; e++) if (t_has(t, eu[e], ev[e])) cnt_k[e]++;
    }
    double maxw = 0, maxk = 0, rms_w = 0, rms_k = 0;
    for (int e = 0; e < ne; e++) {
        double pw = (double)cnt_w[e] / (double)samples - (double)p_exact[e];
        double pk = (double)cnt_k[e] / (double)samples - (double)p_exact[e];
        if (pw < 0) pw = -pw;
        if (pk < 0) pk = -pk;
        if (pw > maxw) maxw = pw;
        if (pk > maxk) maxk = pk;
        rms_w += pw * pw;
        rms_k += pk * pk;
    }
    rms_w = sqrt(rms_w / ne);
    rms_k = sqrt(rms_k / ne);
    printf("\n-- marginal deviation vs exact P(e) (samples=%ld) --\n", samples);
    printf("  Wilson : max |dev| = %.5f   rms = %.5f\n", maxw, rms_w);
    printf("  Kruskal: max |dev| = %.5f   rms = %.5f\n", maxk, rms_k);
    printf("  (Wilson should sit at the sampling noise ~1/sqrt(samples)=%.5f; Kruskal should be clearly above)\n",
           1.0 / sqrt((double)samples));

    /* ---------- flip chain with a locked solution path ---------- */
    tree_wilson(t);
    uint64_t t0[V];
    memcpy(t0, t, sizeof t0);

    int path[V], np = tree_path(t, 0, N - 1, path);   /* left edge -> right edge */
    uint64_t locked[V];
    memset(locked, 0, sizeof locked);
    for (int i = 0; i < np - 1; i++) { locked[path[i]] |= 1ull << path[i + 1]; locked[path[i + 1]] |= 1ull << path[i]; }
    printf("\n-- flip chain --\n  locked solution path: %d nodes, %d edges\n", np, np - 1);

    typedef struct { int ru, rv, au, av; } FlipEv;
    enum { FLIPS = 1000 };
    static FlipEv log[FLIPS];
    int nlog = 0, bad_inv = 0;
    for (int it = 0; it < FLIPS; it++) {
        int cand[MAXE], nc = 0;
        for (int e = 0; e < ne; e++) if (!t_has(t, eu[e], ev[e])) cand[nc++] = e;
        if (!nc) break;
        int e = cand[rnd((uint32_t)nc)];
        int u = eu[e], v = ev[e];
        int cp[V], cpn = tree_path(t, u, v, cp);
        int rem[V], nrem = 0;
        for (int i = 0; i < cpn - 1; i++)
            if (!((locked[cp[i]] >> cp[i + 1]) & 1u)) rem[nrem++] = i;
        if (!nrem) continue;
        int ri = rem[rnd((uint32_t)nrem)];
        int a = cp[ri], b = cp[ri + 1];
        t_del(t, a, b);
        t_add(t, u, v);
        log[nlog].ru = a; log[nlog].rv = b; log[nlog].au = u; log[nlog].av = v; nlog++;
        if (t_edges(t) != V - 1 || !t_connected(t)) bad_inv++;
    }
    int locked_ok = 1;
    for (int u = 0; u < V; u++)
        for (int v = u + 1; v < V; v++)
            if (((locked[u] >> v) & 1u) && !t_has(t, u, v)) locked_ok = 0;
    printf("  %d flips applied, invariant violations: %d, locked path intact: %s\n",
           nlog, bad_inv, locked_ok ? "yes" : "NO");

    /* replay the chain backwards: remove the added edge, restore the removed one */
    for (int i = nlog - 1; i >= 0; i--) {
        t_del(t, log[i].au, log[i].av);
        t_add(t, log[i].ru, log[i].rv);
    }
    int replay_ok = (memcmp(t, t0, sizeof t0) == 0);
    printf("  LIFO replay restores the initial tree bit-identical: %s\n", replay_ok ? "yes" : "NO");

    printf("\n=== RESULT: %s ===\n",
           (bad_inv == 0 && locked_ok && replay_ok && maxw < 0.02 && maxk > maxw) ? "ALL PASS" : "CHECK");
    return 0;
}
