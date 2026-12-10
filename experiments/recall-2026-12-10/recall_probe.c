/* recall_probe.c - REGISTER -> CHURN -> RECALL over the 20736-cell box field.
 *
 * Why: the spanning-field probe showed that after churn an unlocked route key
 * goes stale while the END address still reads the right byte.  This probe asks
 * the next question exactly: after churn, what can still be recalled, and how?
 *
 * The primitives below are an independent copy of the ones in
 * experiments/spanning-field-2026-12-10/spanning_field_probe.c (that file is
 * NOT included or edited): splitmix64 rng, the box6 family on the field's own
 * 18 x 8 x 144 box (ring (w+1)%144, cube (k+1)%8, stack (t+1)%18), seeded
 * Kruskal tree, locked-edge hash set, direction-code route keys, mover-weighted
 * flips with 1/(d^2+1) acceptance, bond registration.
 *
 * Protocol:
 *   1. REGISTER  64 pairs (start, end) from rng_seed(99) (same stream as the
 *                spanning-field probe); lock every edge of their epoch-0 routes;
 *                encode each route as direction codes.
 *                Also register the same 64 pairs as bonds (direct edges).
 *                Control: 64 further pairs from rng_seed(11), encoded but NOT
 *                locked, so churn can actually break their keys.
 *   2. CHURN      1000 epochs: mover walks one graph edge, flip(mover).
 *                After EVERY epoch: tree invariant (n-1 edges + connected).
 *   3. RECALL     per registered pair:
 *                  (a) follow the epoch-0 key. A step that is no longer a tree
 *                      edge -> INVALID. A walk that ends elsewhere -> MISDIRECTED.
 *                  (b) re-route start->end on the current tree (BFS).
 *                  (c) BFS on the current tree plus the 64 registered bonds.
 *                (b) and (c) must always end at the registered END.
 *
 * No consumer yet: experiment only (experiments/recall-2026-12-10/).
 * Build: gcc -O2 -std=gnu11 -Wall -Wextra -o recall_probe recall_probe.c
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <inttypes.h>

#define N 20736u
#define W 144u
#define TD 34
#define NP 64
#define MAXE (N * 3u) /* box6: every node has exactly 3 undirected edges */

/* ---------------- splitmix64 (same stream as spanning_field_probe.c) ---------------- */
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

/* ---------------- box6 family: the field's own 18 x 8 x 144 box ---------------- */
static int fdeg[N];
static uint32_t fnb[N][8];

static void fam_add(uint32_t u, uint32_t v) {
    for (int k = 0; k < fdeg[u]; k++) if (fnb[u][k] == v) return;
    fnb[u][fdeg[u]++] = v;
    fnb[v][fdeg[v]++] = u;
}

static void build_box6(void) {
    memset(fdeg, 0, sizeof fdeg);
    for (uint32_t i = 0; i < N; i++) {
        uint32_t t = i / 1152u, k = (i / W) % 8u, w = i % W;
        fam_add(i, t * 1152u + k * W + (w + 1) % W);      /* ring  (w+1)%144 */
        fam_add(i, t * 1152u + ((k + 1) % 8u) * W + w);    /* cube  (k+1)%8   */
        fam_add(i, ((t + 1) % 18u) * 1152u + k * W + w);   /* stack (t+1)%18  */
    }
}

/* ---------------- tree ---------------- */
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

static uint32_t edge_u[MAXE], edge_v[MAXE];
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
/* follow a key and report how many steps were walked before the walk broke */
static int32_t follow_route_steps(uint32_t start, const uint8_t *codes, int n, int *walked) {
    uint32_t u = start;
    int i;
    for (i = 0; i < n; i++) {
        if (codes[i] >= fdeg[u]) { *walked = i; return -1; }
        uint32_t v = fnb[u][codes[i]];
        if (!t_has(u, v)) { *walked = i; return -1; }
        u = v;
    }
    *walked = n;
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
static long g_flip_ok;
static long g_fail_dist, g_fail_cand, g_fail_path, g_fail_locked;
static int flip(uint32_t mover) {
    for (int attempt = 0; attempt < 64; attempt++) {
        uint32_t u = rng_below(N);
        int dz = (int)(u / 1152u) - (int)(mover / 1152u);
        int dk = (int)((u / W) % 8u) - (int)((mover / W) % 8u);
        int dw = (int)(u % W) - (int)(mover % W);
        uint32_t d2 = (uint32_t)(dz * dz + dk * dk + dw * dw);
        if (rng_below(d2 + 1) != 0) { g_fail_dist++; continue; }
        uint32_t cand[6];
        int nc = 0;
        for (int k = 0; k < fdeg[u]; k++) if (!t_has(u, fnb[u][k])) cand[nc++] = fnb[u][k];
        if (!nc) { g_fail_cand++; continue; }
        uint32_t v = cand[rng_below((uint32_t)nc)];
        int np = tree_path(u, v, flip_path);
        if (np < 2) { g_fail_path++; continue; }
        int nr = 0;
        for (int i = 0; i + 1 < np; i++) if (!lock_has(flip_path[i], flip_path[i + 1])) flip_rem[nr++] = i;
        if (!nr) { g_fail_locked++; continue; }
        int ri = flip_rem[rng_below((uint32_t)nr)];
        t_del(flip_path[ri], flip_path[ri + 1]);
        t_add(u, v);
        g_flip_ok++;
        return 1;
    }
    return 0;
}

static int tree_connected(void) {
    static uint32_t seen[N / 32];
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

/* ---------------- bond registration (the 64 pairs as direct edges) ---------------- */
static int bond_head[N];
static int bond_to[2 * NP], bond_next[2 * NP];
static int bond_n;

static void bonds_clear(void) { for (uint32_t i = 0; i < N; i++) bond_head[i] = -1; bond_n = 0; }
static void bond_add(uint32_t u, uint32_t v) {
    bond_to[bond_n] = (int)v; bond_next[bond_n] = bond_head[u]; bond_head[u] = bond_n++;
    bond_to[bond_n] = (int)u; bond_next[bond_n] = bond_head[v]; bond_head[v] = bond_n++;
}
static int bond_has(uint32_t u, uint32_t v) {
    for (int b = bond_head[u]; b >= 0; b = bond_next[b]) if ((uint32_t)bond_to[b] == v) return 1;
    return 0;
}

/* BFS shortest path on tree + bonds; leaves parents in bprev, returns distance */
static int32_t bprev[N];
static int bond_bfs(uint32_t s, uint32_t e) {
    for (uint32_t i = 0; i < N; i++) bprev[i] = -2;
    uint32_t qh = 0, qt = 0;
    qbuf[qt++] = s; bprev[s] = -1;
    while (qh < qt) {
        uint32_t u = qbuf[qh++];
        if (u == e) break;
        for (int k = 0; k < tdeg[u]; k++) {
            uint32_t v = tadj[u][k];
            if (bprev[v] == -2) { bprev[v] = (int32_t)u; qbuf[qt++] = v; }
        }
        for (int b = bond_head[u]; b >= 0; b = bond_next[b]) {
            uint32_t v = (uint32_t)bond_to[b];
            if (bprev[v] == -2) { bprev[v] = (int32_t)u; qbuf[qt++] = v; }
        }
    }
    if (bprev[e] == -2) return -1;
    int d = 0;
    for (uint32_t x = e; x != s; x = (uint32_t)bprev[x]) d++;
    return d;
}
/* walk the BFS parents back from e: 1 = path starts at s and has exactly d steps */
static int verify_bfs(uint32_t s, uint32_t e, int d, int *used_bond) {
    int st = 0;
    uint32_t x = e;
    *used_bond = 0;
    while (x != s) {
        if (bprev[x] == -2 || st > (int)N) return 0;
        uint32_t p = (uint32_t)bprev[x];
        if (bond_has(p, x)) *used_bond = 1;
        x = p; st++;
    }
    return x == s && st == d;
}

/* one recall row: ends at the registered END / no path / path but wrong end */
typedef struct { long valid, invalid, misdirected; long steps; } Recall;

int main(void) {
    const uint64_t SEED = 20261210ull;
    const int EPOCHS = 1000;

    build_box6();
    long graph_edges = 0;
    for (uint32_t u = 0; u < N; u++) graph_edges += fdeg[u];
    graph_edges /= 2;

    kruskal_tree(SEED);
    uint64_t h0 = tree_hash();
    printf("=== RECALL PROBE: REGISTER -> CHURN -> RECALL ===\n");
    printf("field %u cells (18 tes x 8 cube x 144), box6 graph (ring/cube/stack), seed %" PRIu64 ", %d epochs\n",
           N, SEED, EPOCHS);
    printf("graph: %ld undirected edges (avg degree %.2f)\n", graph_edges,
           (double)(2 * graph_edges) / (double)N);
    printf("epoch-0 tree: %ld edges (need %u), connected %d, hash %016" PRIx64 "\n",
           t_nedges, N - 1, tree_connected(), h0);

    /* ---- 1. REGISTER: 64 pairs, lock their epoch-0 routes, encode keys ---- */
    static uint32_t pair_s[NP], pair_e[NP];
    rng_seed(99);
    for (int i = 0; i < NP; i++) { pair_s[i] = rng_below(N); pair_e[i] = rng_below(N); }

    static uint8_t key[NP][N];
    static int keylen[NP];
    static uint32_t path[N];
    lock_reset();
    long ksum = 0, kmax = 0;
    int kenc = 0;
    for (int i = 0; i < NP; i++) {
        int np = tree_path(pair_s[i], pair_e[i], path);
        keylen[i] = -1;
        if (np >= 1 && np - 1 <= (int)N) {
            int enc = encode_route(path, np, key[i]);
            if (enc >= 0) { keylen[i] = enc; ksum += enc; if (enc > kmax) kmax = enc; kenc++; }
        }
        for (int k = 0; k + 1 < np; k++) lock_add(path[k], path[k + 1]);
    }
    printf("\nregister: %d pairs, routes locked -> %" PRIu64 " distinct edges (%.1f%% of the tree)\n",
           NP, (uint64_t)lock_count,
           100.0 * (double)lock_count / (double)(N - 1));
    printf("  epoch-0 keys: mean %ld steps, max %ld, encoded %d/%d\n",
           ksum / (kenc ? kenc : 1), kmax, kenc, NP);

    /* control: 64 pairs encoded but NOT locked (churn can break these keys) */
    static uint32_t ctl_s[NP], ctl_e[NP];
    static uint8_t ckey[NP][N];
    static int ckeylen[NP];
    rng_seed(11);
    for (int i = 0; i < NP; i++) { ctl_s[i] = rng_below(N); ctl_e[i] = rng_below(N); }
    long csum = 0, cmax = 0;
    int cenc = 0;
    for (int i = 0; i < NP; i++) {
        int np = tree_path(ctl_s[i], ctl_e[i], path);
        ckeylen[i] = -1;
        if (np >= 1 && np - 1 <= (int)N) {
            int enc = encode_route(path, np, ckey[i]);
            if (enc >= 0) { ckeylen[i] = enc; csum += enc; if (enc > cmax) cmax = enc; cenc++; }
        }
    }
    printf("control (NOT locked): %d pairs, epoch-0 keys mean %ld steps, max %ld, encoded %d/%d\n",
           NP, csum / (cenc ? cenc : 1), cmax, cenc, NP);

    /* register the same 64 pairs as bonds */
    bonds_clear();
    for (int i = 0; i < NP; i++) bond_add(pair_s[i], pair_e[i]);
    printf("bonds registered: %d\n", NP);

    /* ---- 2. CHURN: 1000 epochs, invariant checked after every one ---- */
    rng_seed(SEED ^ 0xA5A5A5A5A5A5A5A5ull);
    uint32_t mover = rng_below(N);
    long applied = 0, violations = 0;
    for (int e = 0; e < EPOCHS; e++) {
        mover = fnb[mover][rng_below((uint32_t)fdeg[mover])];
        if (flip(mover)) applied++;
        if (t_nedges != (long)(N - 1) || !tree_connected()) {
            violations++;
            if (violations <= 5)
                printf("  INVARIANT VIOLATION at epoch %d: edges %ld connected %d\n",
                       e + 1, t_nedges, tree_connected());
        }
    }
    uint64_t h1 = tree_hash();
    printf("\nchurn: %d epochs, %ld flips applied (%ld epochs refused), hash %016" PRIx64 " -> %016" PRIx64 "\n",
           EPOCHS, applied, (long)EPOCHS - applied, h0, h1);
    printf("  refusal reasons (failed attempts): distance 1/(d^2+1) %ld, no non-tree candidate %ld, path<2 %ld, all path edges locked %ld\n",
           g_fail_dist, g_fail_cand, g_fail_path, g_fail_locked);
    printf("  tree invariant after every epoch (n-1 edges + connected): %d checks, %ld violations\n",
           EPOCHS, violations);

    size_t locked_present = 0;
    for (uint32_t h = 0; h < LOCKCAP; h++) {
        uint64_t k = lockkey[h];
        if (!k) continue;
        uint32_t a = (uint32_t)(k >> 32), b = (uint32_t)k;
        if (t_has(a, b)) locked_present++;
    }
    printf("  locked edges still tree edges after churn: %" PRIu64 "/%" PRIu64 "\n",
           (uint64_t)locked_present, (uint64_t)lock_count);

    /* ---- 3. RECALL ---- */
    Recall A = {0, 0, 0, 0}, B = {0, 0, 0, 0}, C = {0, 0, 0, 0};
    Recall K = {0, 0, 0, 0}, Kb = {0, 0, 0, 0}, Kc = {0, 0, 0, 0};
    long a_fail_steps = 0, k_fail_steps = 0, c_bond_used = 0, kc_bond_used = 0, same_as_shortest = 0;
    for (int i = 0; i < NP; i++) {
        uint32_t s = pair_s[i], e = pair_e[i];

        /* (a) the epoch-0 route key */
        int walked = 0;
        int32_t r = -1;
        if (keylen[i] >= 0) r = follow_route_steps(s, key[i], keylen[i], &walked);
        if (keylen[i] < 0 || r < 0) { A.invalid++; a_fail_steps += walked; }
        else if (r != (int32_t)e) A.misdirected++;
        else { A.valid++; A.steps += walked; }

        /* (b) re-route start -> end on the current tree */
        int np = tree_path(s, e, path);
        if (np < 0) B.invalid++;
        else if (path[0] != s || path[np - 1] != e) B.misdirected++;
        else {
            B.valid++; B.steps += np - 1;
            int same = 0;
            if (keylen[i] == np - 1) {
                same = 1;
                uint32_t u = s;
                for (int k = 0; k < np - 1; k++) {
                    u = fnb[u][key[i][k]];
                    if (u != path[k + 1]) { same = 0; break; }
                }
            }
            if (same) same_as_shortest++;
        }

        /* (c) BFS on the current tree + the 64 registered bonds */
        int d = bond_bfs(s, e);
        if (d < 0) C.invalid++;
        else {
            int used = 0;
            if (!verify_bfs(s, e, d, &used)) C.misdirected++;
            else { C.valid++; C.steps += d; if (used) c_bond_used++; }
        }

        /* controls: same pair streams, never locked, no direct bond */
        walked = 0;
        r = -1;
        if (ckeylen[i] >= 0) r = follow_route_steps(ctl_s[i], ckey[i], ckeylen[i], &walked);
        if (ckeylen[i] < 0 || r < 0) { K.invalid++; k_fail_steps += walked; }
        else if (r != (int32_t)ctl_e[i]) K.misdirected++;
        else { K.valid++; K.steps += walked; }

        np = tree_path(ctl_s[i], ctl_e[i], path);
        if (np < 0) Kb.invalid++;
        else if (path[0] != ctl_s[i] || path[np - 1] != ctl_e[i]) Kb.misdirected++;
        else { Kb.valid++; Kb.steps += np - 1; }

        d = bond_bfs(ctl_s[i], ctl_e[i]);
        if (d < 0) Kc.invalid++;
        else {
            int used = 0;
            if (!verify_bfs(ctl_s[i], ctl_e[i], d, &used)) Kc.misdirected++;
            else { Kc.valid++; Kc.steps += d; if (used) kc_bond_used++; }
        }
    }

    printf("\nrecall table (%d registered pairs; valid = ends at the registered END)\n", NP);
    printf("%-42s %6s %14s %12s %10s\n", "method", "valid", "stale-invalid", "misdirected", "mean steps");
    printf("%-42s %6ld %14ld %12ld %10.1f\n", "(a) epoch-0 route key (locked pairs)",
           A.valid, A.invalid, A.misdirected, A.valid ? (double)A.steps / (double)A.valid : 0.0);
    printf("%-42s %6ld %14ld %12ld %10.1f\n", "(b) re-route start->end on current tree",
           B.valid, B.invalid, B.misdirected, B.valid ? (double)B.steps / (double)B.valid : 0.0);
    printf("%-42s %6ld %14ld %12ld %10.1f\n", "(c) BFS tree + 64 registered bonds",
           C.valid, C.invalid, C.misdirected, C.valid ? (double)C.steps / (double)C.valid : 0.0);

    printf("\ncontrol table (%d pairs never locked, no direct bond)\n", NP);
    printf("%-42s %6s %14s %12s %10s\n", "method", "valid", "stale-invalid", "misdirected", "mean steps");
    printf("%-42s %6ld %14ld %12ld %10.1f\n", "(a') epoch-0 route key",
           K.valid, K.invalid, K.misdirected, K.valid ? (double)K.steps / (double)K.valid : 0.0);
    printf("%-42s %6ld %14ld %12ld %10.1f\n", "(b') re-route start->end on current tree",
           Kb.valid, Kb.invalid, Kb.misdirected, Kb.valid ? (double)Kb.steps / (double)Kb.valid : 0.0);
    printf("%-42s %6ld %14ld %12ld %10.1f\n", "(c') BFS tree + 64 registered bonds",
           Kc.valid, Kc.invalid, Kc.misdirected, Kc.valid ? (double)Kc.steps / (double)Kc.valid : 0.0);

    printf("\n(a) key steps walked before the walk broke (invalid keys): mean %.1f\n",
           A.invalid ? (double)a_fail_steps / (double)A.invalid : 0.0);
    printf("(a') control steps walked before the walk broke (invalid keys): mean %.1f\n",
           K.invalid ? (double)k_fail_steps / (double)K.invalid : 0.0);
    printf("(b) ends at registered END: %ld/%d\n", B.valid, NP);
    printf("(c) ends at registered END: %ld/%d\n", C.valid, NP);
    printf("(c) shortest path used a registered bond: %ld/%d\n", c_bond_used, NP);
    printf("(c') control shortest path used a registered bond: %ld/%d\n", kc_bond_used, NP);
    printf("(a) epoch-0 key still equals the current shortest path: %ld/%d\n", same_as_shortest, NP);
    printf("\nverdict: locked keys %ld/%d valid; re-route %ld/%d and bonded BFS %ld/%d reach the registered END.\n",
           A.valid, NP, B.valid, NP, C.valid, NP);
    return 0;
}
