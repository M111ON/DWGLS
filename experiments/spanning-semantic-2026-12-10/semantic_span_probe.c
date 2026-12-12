/* semantic_span_probe.c - spanning-tree routing over the SEMANTIC bucket graph.
 *
 * Why: the owner's direction for the spanning field is semantic-side, not
 * full-tensor (docs/SPANNING-FIELD-2026-12-10.md).  The lattice probe proved
 * the mechanism on the 20736 field; this probe runs the same mechanism on the
 * real anchor table that the ANN/KV router uses: nodes = anchor centroids,
 * graph = kNN over centroid L2 distance, tree = f(seed, epoch, locks).
 *
 * Step-cost model (decided here, see docs/SPANNING-SEMANTIC-2026-12-10.md):
 * a hop between buckets costs ONE bucket lookup - O(dim) centroid arithmetic,
 * independent of how far apart the centroids are.  So `steps` is the operative
 * cost and `stretch` (Euclidean path / straight line) is reported only as a
 * diagnostic.  This is the opposite call from a sensor walk, where travel is
 * distance-proportional.
 *
 * Measured receipts:
 *   - anchor file identity (K, dim, ntrained, FNV checksum via anch_load)
 *   - pairwise centroid distance stats (the graph is real, not a lattice)
 *   - per family x tree: mean/max steps, mean stretch over ALL K(K-1)/2 pairs
 *   - register -> lock -> churn -> recall: locked keys survive, control keys
 *     go stale but the END address stays correct, bonds give 1-step routes
 *   - totem registry: retire a lock, then replay the walk from the
 *     registry (the key is the way, the END is the identity)
 *   - invariants after every epoch (K-1 edges, connected, locked intact)
 *   - replay determinism (tree hash twice per run)
 *
 * No consumer yet: experiment only (experiments/spanning-semantic-2026-12-10/).
 * Build: gcc -O2 -std=gnu11 -I../../core -o semantic_span_probe semantic_span_probe.c
 * Run:   ./semantic_span_probe "I:/tools/ann/data/memcore/kv_anchors.bin"
 */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <inttypes.h>

#include "anchor_route.h"   /* anch_load, ANCHR_MAXK, ANCHR_MAXD */
#include "geo_light_index.h" /* LIXEntry = the 40-byte state card */
#include "kv_cold_base.h"    /* KVCB base + KVD token suffix (llama-free file ops) */

#define MAXN 512
#define NP   64   /* registered pairs, same count as the lattice recall probe */

/* ---------------- splitmix64 (same stream as the lattice probe) ---------- */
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
static double rng_unit(void) { return (double)(rng_next() >> 11) / 9007199254740992.0; }

/* ---------------- anchors ---------------- */
static float C[MAXN * ANCHR_MAXD];
static int K, DIM;

static double gdist[MAXN][MAXN];

static void dist_matrix(void) {
    for (int i = 0; i < K; i++)
        for (int j = i + 1; j < K; j++) {
            const float *a = C + (size_t)i * DIM, *b = C + (size_t)j * DIM;
            double d = 0;
            for (int t = 0; t < DIM; t++) { double e = (double)a[t] - b[t]; d += e * e; }
            d = sqrt(d);
            gdist[i][j] = gdist[j][i] = d;
        }
}

/* ---------------- graph families ---------------- */
static uint16_t gnb[MAXN][MAXN];   /* neighbour lists, sorted ascending */
static uint8_t  gadj[MAXN][MAXN];
static int      gdeg[MAXN];

static void graph_clear(void) {
    memset(gdeg, 0, sizeof gdeg);
    memset(gadj, 0, sizeof gadj);
}
static void graph_add(int u, int v) {
    if (u == v || gadj[u][v]) return;
    gadj[u][v] = gadj[v][u] = 1;
    gnb[u][gdeg[u]++] = (uint16_t)v;
    gnb[v][gdeg[v]++] = (uint16_t)u;
}
/* sorted lists = the fixed key alphabet (a code indexes this list) */
static void graph_sort(void) {
    for (int u = 0; u < K; u++)
        for (int a = 1; a < gdeg[u]; a++) {
            uint16_t x = gnb[u][a];
            int b = a - 1;
            while (b >= 0 && gnb[u][b] > x) { gnb[u][b + 1] = gnb[u][b]; b--; }
            gnb[u][b + 1] = x;
        }
}
static long graph_edges(void) {
    long e = 0;
    for (int u = 0; u < K; u++) e += gdeg[u];
    return e / 2;
}

typedef struct { double w; uint16_t u, v; } Edge;
static Edge elist[MAXN * MAXN / 2];
static int  nedge;

static int edge_cmp(const void *a, const void *b) {
    const Edge *x = (const Edge *)a, *y = (const Edge *)b;
    if (x->w < y->w) return -1;
    if (x->w > y->w) return 1;
    if (x->u != y->u) return (x->u > y->u) - (x->u < y->u);
    return (x->v > y->v) - (x->v < y->v);
}

/* minimum spanning tree of the current graph (Kruskal by centroid distance) */
static uint8_t mst[MAXN][MAXN];
static void graph_mst(void) {
    memset(mst, 0, sizeof mst);
    nedge = 0;
    for (int u = 0; u < K; u++)
        for (int q = 0; q < gdeg[u]; q++) {
            int v = gnb[u][q];
            if (v < u) continue;
            elist[nedge].w = (float)gdist[u][v];
            elist[nedge].u = (uint16_t)u;
            elist[nedge].v = (uint16_t)v;
            nedge++;
        }
    qsort(elist, (size_t)nedge, sizeof(Edge), edge_cmp);
    int par[MAXN];
    for (int i = 0; i < K; i++) par[i] = i;
    for (int i = 0; i < nedge; i++) {
        int a = elist[i].u, b = elist[i].v, ra = a, rb = b;
        while (par[ra] != ra) ra = par[ra];
        while (par[rb] != rb) rb = par[rb];
        if (ra == rb) continue;
        par[ra] = rb;
        mst[a][b] = mst[b][a] = 1;
    }
}

static void build_family(int fam) {
    /* fam: 0 = knn6, 1 = knn16, 2 = complete, 3 = bucket ring; all + MST */
    graph_clear();
    if (fam == 2) {
        for (int i = 0; i < K; i++)
            for (int j = i + 1; j < K; j++) graph_add(i, j);
    } else if (fam == 3) {
        for (int i = 0; i < K; i++) graph_add(i, (i + 1) % K);
    } else {
        int k = (fam == 0) ? 6 : 16;
        for (int i = 0; i < K; i++) {
            for (int a = 0; a < k; a++) {
                int best = -1;
                double bd = 1e300;
                for (int j = 0; j < K; j++) {
                    if (j == i || gadj[i][j]) continue;
                    if (gdist[i][j] < bd || (gdist[i][j] == bd && j < best)) { bd = gdist[i][j]; best = j; }
                }
                if (best < 0) break;
                graph_add(i, best);
            }
        }
    }
    graph_mst();
    for (int u = 0; u < K; u++)
        for (int v = u + 1; v < K; v++)
            if (mst[u][v]) graph_add(u, v);
    graph_sort();
}

/* ---------------- tree ---------------- */
static uint8_t tadj[MAXN][MAXN];
static int     tdeg[MAXN];
static long    tnedges;

static void tree_clear(void) { memset(tadj, 0, sizeof tadj); memset(tdeg, 0, sizeof tdeg); tnedges = 0; }
static void tree_add(int u, int v) {
    if (tadj[u][v]) return;
    tadj[u][v] = tadj[v][u] = 1;
    tdeg[u]++; tdeg[v]++; tnedges++;
}
static void tree_del(int u, int v) {
    if (!tadj[u][v]) return;
    tadj[u][v] = tadj[v][u] = 0;
    tdeg[u]--; tdeg[v]--; tnedges--;
}

static int tree_connected(void) {
    int seen[MAXN] = {0}, st[MAXN], sp = 0, cnt = 0;
    st[sp++] = 0; seen[0] = 1;
    while (sp) {
        int u = st[--sp]; cnt++;
        for (int q = 0; q < tdeg[u]; q++)
            for (int v = 0; v < K; v++)
                if (tadj[u][v] && !seen[v]) { seen[v] = 1; st[sp++] = v; }
    }
    return cnt == K;
}

/* BFS path in the tree; returns number of nodes (0 = disconnected) */
static int tree_path(int s, int e, int *path) {
    int par[MAXN], seen[MAXN] = {0}, q[MAXN], qh = 0, qt = 0;
    par[s] = -1; seen[s] = 1; q[qt++] = s;
    while (qh < qt) {
        int u = q[qh++];
        if (u == e) break;
        for (int v = 0; v < K; v++)
            if (tadj[u][v] && !seen[v]) { seen[v] = 1; par[v] = u; q[qt++] = v; }
    }
    if (!seen[e]) return 0;
    int np = 0, cur = e;
    while (cur != -1) { path[np++] = cur; cur = par[cur]; }
    for (int a = 0, b = np - 1; a < b; a++, b--) { int t = path[a]; path[a] = path[b]; path[b] = t; }
    return np;
}

static void tree_kruskal(void) {
    tree_clear();
    nedge = 0;
    for (int u = 0; u < K; u++)
        for (int q = 0; q < gdeg[u]; q++) {
            int v = gnb[u][q];
            if (v < u) continue;
            elist[nedge].w = gdist[u][v];
            elist[nedge].u = (uint16_t)u;
            elist[nedge].v = (uint16_t)v;
            nedge++;
        }
    qsort(elist, (size_t)nedge, sizeof(Edge), edge_cmp);
    int par[MAXN];
    for (int i = 0; i < K; i++) par[i] = i;
    for (int i = 0; i < nedge; i++) {
        int a = elist[i].u, b = elist[i].v, ra = a, rb = b;
        while (par[ra] != ra) ra = par[ra];
        while (par[rb] != rb) rb = par[rb];
        if (ra == rb) continue;
        par[ra] = rb;
        tree_add(a, b);
    }
}

/* onion = BFS from the root (layer order); snake = DFS preorder (placement) */
static int g_root;
static void tree_onion(void) {
    tree_clear();
    int seen[MAXN] = {0}, q[MAXN], qh = 0, qt = 0;
    seen[g_root] = 1; q[qt++] = g_root;
    while (qh < qt) {
        int u = q[qh++];
        for (int qq = 0; qq < gdeg[u]; qq++) {
            int v = gnb[u][qq];
            if (seen[v]) continue;
            seen[v] = 1; q[qt++] = v;
            tree_add(u, v);
        }
    }
}
static void tree_snake(void) {
    tree_clear();
    int seen[MAXN] = {0}, st[MAXN], sp = 0;
    seen[g_root] = 1; st[sp++] = g_root;
    while (sp) {
        int u = st[--sp];
        /* push neighbours farthest-first so nearest is popped first */
        for (int qq = gdeg[u] - 1; qq >= 0; qq--) {
            int v = gnb[u][qq];
            if (seen[v]) continue;
            seen[v] = 1;
            tree_add(u, v);
            st[sp++] = v;
        }
    }
}

/* ---------------- route metrics over ALL pairs ---------------- */
static void print_route_metrics(const char *label) {
    double sum = 0, smax = 0, sst = 0;
    long np = 0, nst = 0;
    int path[MAXN];
    for (int i = 0; i < K; i++)
        for (int j = i + 1; j < K; j++) {
            int n = tree_path(i, j, path);
            if (n <= 0) continue;
            double steps = n - 1;
            double len = 0;
            for (int t = 0; t + 1 < n; t++) len += gdist[path[t]][path[t + 1]];
            sum += steps; np++;
            if (steps > smax) smax = steps;
            if (gdist[i][j] > 1e-9) { sst += len / gdist[i][j]; nst++; }
        }
    printf("  %-18s mean %6.2f steps  max %4.0f  mean stretch %6.2fx  (pairs %ld)\n",
           label, np ? sum / (double)np : 0.0, smax,
           nst ? sst / (double)nst : 0.0, np);
}

/* ---------------- locks (refcounted: an edge can be shared by routes) -- */
static uint8_t  lk[MAXN][MAXN];
static uint16_t lkref[MAXN][MAXN];
static long lkcount;
static void lock_reset(void) { memset(lk, 0, sizeof lk); memset(lkref, 0, sizeof lkref); lkcount = 0; }
static void lock_add(int u, int v) {
    if (u > v) { int t = u; u = v; v = t; }
    if (lkref[u][v]++ == 0) { lk[u][v] = lk[v][u] = 1; lkcount++; }
}
static void lock_del(int u, int v) {
    if (u > v) { int t = u; u = v; v = t; }
    if (!lkref[u][v]) return;
    if (--lkref[u][v] == 0) { lk[u][v] = lk[v][u] = 0; lkcount--; }
}

/* ---------------- route keys (chain identity) ---------------- */
typedef struct { uint16_t n, start, end; uint16_t code[MAXN]; } Key;

static int key_encode(int s, int e, Key *k) {
    int path[MAXN];
    int n = tree_path(s, e, path);
    if (n <= 0) return -1;
    k->start = (uint16_t)s; k->end = (uint16_t)e; k->n = (uint16_t)(n - 1);
    for (int t = 0; t + 1 < n; t++) {
        int u = path[t], v = path[t + 1], idx = -1;
        for (int q = 0; q < gdeg[u]; q++) if (gnb[u][q] == v) { idx = q; break; }
        if (idx < 0) return -1;
        k->code[t] = (uint16_t)idx;
    }
    return 0;
}
/* replay indexes a FIXED neighbour list: it can only break, never misdirect */
static int key_replay(const Key *k, int *end_out) {
    int cur = k->start;
    for (int t = 0; t < k->n; t++) {
        int v = gnb[cur][k->code[t]];
        if (!tadj[cur][v]) { *end_out = cur; return 0; }  /* stale */
        cur = v;
    }
    *end_out = cur;
    return 1;  /* complete */
}

/* ---------------- bonds (registered 1-step shortcuts) ---------------- */
static uint8_t bond[MAXN][MAXN];
static int bond_route(int s, int e) {
    int dist[MAXN], q[MAXN], qh = 0, qt = 0;
    for (int i = 0; i < K; i++) dist[i] = -1;
    dist[s] = 0; q[qt++] = s;
    while (qh < qt) {
        int u = q[qh++];
        if (u == e) return dist[u];
        for (int v = 0; v < K; v++)
            if ((tadj[u][v] || bond[u][v]) && dist[v] < 0) { dist[v] = dist[u] + 1; q[qt++] = v; }
    }
    return -1;
}

/* ---------------- tree hash (replay determinism) ---------------- */
static uint64_t tree_hash(void) {
    uint64_t h = 1469598103934665603ull;
    for (int u = 0; u < K; u++)
        for (int v = u + 1; v < K; v++)
            if (tadj[u][v]) { h ^= (uint64_t)(u * MAXN + v); h *= 1099511628211ull; }
    return h;
}

/* ---------------- churn: cycle flip, locked edges are never removed ----- */
static double g_medge = 1.0;
static long churn(int epochs, uint64_t seed) {
    long applied = 0;
    rng_seed(seed);
    for (int ep = 0; ep < epochs; ep++) {
        int u = (int)rng_below((uint32_t)K);
        if (gdeg[u] == 0) continue;
        int v = gnb[u][rng_below((uint32_t)gdeg[u])];
        if (tadj[u][v]) continue;
        int path[MAXN];
        int n = tree_path(u, v, path);
        if (n < 2) continue;
        int cand[MAXN], nc = 0;
        for (int t = 0; t + 1 < n; t++)
            if (!lk[path[t]][path[t + 1]]) cand[nc++] = t;
        if (!nc) continue;
        int pick = cand[rng_below((uint32_t)nc)];
        double d = gdist[u][v] / g_medge;
        if (rng_unit() < 1.0 / (d * d + 1.0)) {
            tree_del(path[pick], path[pick + 1]);
            tree_add(u, v);
            applied++;
        }
    }
    return applied;
}

/* ═══════════════ end-to-end wiring: state card -> route -> KV base ═════════
 * The light index (LIXEntry, 40 wire bytes, CRC-32) is the state card: it
 * carries coordinates + hashes + counters, never payload.  The payload is the
 * KVCB base plus the KVD token suffix.  Recall = query bucket -> totem route
 * (replay, or re-route when the key went stale) -> card -> base file -> suffix
 * -> reconstructed live state, compared byte-exactly to the registered hash.
 * The llama-dependent hold/resume is untouched (already proven in
 * tools/kv_cold_*); this proves the file-level chain. */
#define NWSESS    32
#define WS_MAXSUF 64
#define FNV_OFF   14695981039346656037ull
#define FNV_PRIME 1099511628211ull

static uint64_t mix64(uint64_t x) {
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    return x ^ (x >> 31);
}
static uint64_t fnv_update(uint64_t h, const void *p, size_t n) {
    const uint8_t *b = (const uint8_t *)p;
    for (size_t i = 0; i < n; i++) { h ^= b[i]; h *= FNV_PRIME; }
    return h;
}
/* deterministic synthetic payload: the real blob is opaque llama state */
static void make_base(uint32_t sid, uint8_t *buf, uint32_t n) {
    uint64_t s = mix64((uint64_t)sid * 0x2545F4914F6CDD1Dull + 7);
    for (uint32_t i = 0; i < n; i++) { s = mix64(s); buf[i] = (uint8_t)(s >> 33); }
}
static void tok_chunk(int32_t tok, uint32_t pos, uint8_t out[16]) {
    uint64_t z = mix64(((uint64_t)(uint32_t)tok << 32) ^ ((uint64_t)pos * 0x9E3779B97F4A7C15ull));
    memcpy(out, &z, 8);
    z = mix64(z);
    memcpy(out + 8, &z, 8);
}
/* live(t_n) = base@t0 ++ chunks of the token suffix (model of teacher-decode) */
static uint64_t live_hash(const uint8_t *base, uint32_t bn, const int32_t *suf, uint32_t ns) {
    uint64_t h = fnv_update(FNV_OFF, base, bn);
    for (uint32_t i = 0; i < ns; i++) { uint8_t ch[16]; tok_chunk(suf[i], i, ch); h = fnv_update(h, ch, 16); }
    return h;
}

typedef struct {
    uint32_t sid;
    uint16_t start, end, keylen;
    uint16_t key[MAXN];
    uint64_t base_hash, live_hash;
    uint32_t base_size, suffix_n;
    int32_t  suffix[WS_MAXSUF];
} WTotem;

#define WTOT_MAGIC 0x574D5454u /* "WTMT" */
static int wtot_save(const char *path, const WTotem *t, int n) {
    FILE *f = fopen(path, "wb");
    if (!f) return -1;
    uint32_t hdr[2] = { WTOT_MAGIC, (uint32_t)n };
    int rc = (fwrite(hdr, sizeof hdr, 1, f) == 1 &&
              fwrite(t, sizeof(WTotem), (size_t)n, f) == (size_t)n) ? 0 : -1;
    fclose(f);
    return rc;
}
static int wtot_load(const char *path, WTotem *t, int cap) {
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    uint32_t hdr[2];
    int rc = -1;
    if (fread(hdr, sizeof hdr, 1, f) == 1 && hdr[0] == WTOT_MAGIC &&
        hdr[1] <= (uint32_t)cap && fread(t, sizeof(WTotem), hdr[1], f) == hdr[1]) rc = (int)hdr[1];
    fclose(f);
    return rc;
}

static void wiring_phase(const char *dir) {
    char path[512];
    printf("\n=== WIRE: state card (LIXEntry) -> totem route -> KV base (KVCB/KVD) -> recall ===\n");
    build_family(0);
    tree_kruskal();
    lock_reset();

    static WTotem tot[NWSESS];
    static uint8_t cardlog[64 * LIX_REC_WIRE];
    uint32_t ncards = 0;
    int nreg = 0;
    size_t payload_bytes = 0;

    rng_seed(1234);
    for (int i = 0; i < NWSESS; i++) {
        WTotem *t = &tot[i];
        memset(t, 0, sizeof *t);
        t->sid = (uint32_t)i;
        t->start = (uint16_t)rng_below((uint32_t)K);
        do { t->end = (uint16_t)rng_below((uint32_t)K); } while (t->end == t->start);
        Key kk;
        if (key_encode(t->start, t->end, &kk) != 0) continue;
        t->keylen = kk.n;
        memcpy(t->key, kk.code, (size_t)kk.n * sizeof(uint16_t));
        int rpath[MAXN], np = tree_path(t->start, t->end, rpath);
        for (int q = 0; q + 1 < np; q++) lock_add(rpath[q], rpath[q + 1]);

        uint32_t bn = 4096u + rng_below(4096u);          /* 4-8 KiB opaque base */
        uint8_t *base = (uint8_t *)malloc(bn);
        make_base(t->sid, base, bn);
        t->base_size = bn;
        t->base_hash = fnv_update(FNV_OFF, base, bn);
        t->suffix_n = 4u + rng_below(12u);
        for (uint32_t q = 0; q < t->suffix_n; q++) t->suffix[q] = (int32_t)(rng_below(32000u) + 1u);
        t->live_hash = live_hash(base, bn, t->suffix, t->suffix_n);

        KVColdBase kb;
        kvcb_init(&kb);
        kb.blob = base; kb.size = bn; kb.n_tokens = 10; kb.have = 1;
        snprintf(path, sizeof path, "%s/sem_sess_%u.kvc", dir, t->sid);
        if (kvcb_save(&kb, path) != 0) printf("  save base FAILED %s\n", path);
        kvcb_clear(&kb);                                 /* frees base */
        snprintf(path, sizeof path, "%s/sem_sess_%u.kvd", dir, t->sid);
        if (kvcb_spill(t->suffix, t->suffix_n, 10, path) != 0) printf("  spill FAILED %s\n", path);
        payload_bytes += bn + (size_t)t->suffix_n * 4u;

        char nm[64];
        int nl = snprintf(nm, sizeof nm, "sess-%02u", t->sid);
        LIXEntry c;
        memset(&c, 0, sizeof c);
        c.name_hash = lix_hash(nm, (uint32_t)nl);
        c.field_slot = lix_slot_of(t->end);              /* GJ place of the totem END */
        c.hj_cluster = lix_cluster_of(c.field_slot);
        c.store_off = t->sid;                            /* which base file */
        c.store_size = bn;
        if (lix_log_append(cardlog, sizeof cardlog, &ncards, &c) == 0) nreg++;
    }
    snprintf(path, sizeof path, "%s/sem_totems.bin", dir);
    int trc = wtot_save(path, tot, NWSESS);
    snprintf(path, sizeof path, "%s/sem_cards.bin", dir);
    FILE *cf = fopen(path, "wb");
    if (cf) { fwrite(cardlog, LIX_REC_WIRE, ncards, cf); fclose(cf); }
    printf("register: %d routes locked, %d cards, %u payload bytes; totems saved %s\n",
           nreg, ncards, (unsigned)payload_bytes, trc == 0 ? "OK" : "FAIL");

    long fl = churn(1500, 20261210ull ^ 0x123456789ABCDEFull);
    int retired = 0;
    for (int i = 0; i < NWSESS; i += 2) {                /* retire half: keep the walk */
        int rpath[MAXN], np = tree_path(tot[i].start, tot[i].end, rpath);
        for (int q = 0; q + 1 < np; q++) lock_del(rpath[q], rpath[q + 1]);
        retired++;
    }
    fl += churn(500, 20261210ull ^ 0xFEDCBA9876543210ull);
    printf("churn: %ld flips; %d locks retired; tree %ld edges, connected %d\n",
           fl, retired, tnedges, tree_connected());

    /* ---- recall, reading ONLY the files written above ---- */
    static WTotem rt[NWSESS];
    snprintf(path, sizeof path, "%s/sem_totems.bin", dir);
    int nr = wtot_load(path, rt, NWSESS);
    snprintf(path, sizeof path, "%s/sem_cards.bin", dir);
    static uint8_t clog2[64 * LIX_REC_WIRE];
    uint32_t ncr = 0;
    FILE *cf2 = fopen(path, "rb");
    if (cf2) { ncr = (uint32_t)fread(clog2, LIX_REC_WIRE, 64, cf2); fclose(cf2); }
    LIXEntry cards[64];
    int nc = lix_log_replay(clog2, ncr, cards, 64);

    int rvalid = 0, rstale = 0, rend = 0, rre = 0;
    int card_ok = 0, base_ok = 0, suf_ok = 0, live_ok = 0;
    for (int i = 0; i < nr; i++) {
        WTotem *t = &rt[i];
        Key kk;
        kk.start = t->start; kk.end = t->end; kk.n = t->keylen;
        memcpy(kk.code, t->key, (size_t)t->keylen * sizeof(uint16_t));
        int end;
        if (key_replay(&kk, &end)) { rvalid++; if (end == t->end) rend++; }
        else {
            rstale++;
            Key nk;
            if (key_encode(t->start, t->end, &nk) == 0 && key_replay(&nk, &end) && end == t->end) rre++;
        }
        char nm[64];
        int nl = snprintf(nm, sizeof nm, "sess-%02u", t->sid);
        uint64_t nh = lix_hash(nm, (uint32_t)nl);
        LIXEntry *card = NULL;
        for (int c = 0; c < nc; c++) if (cards[c].name_hash == nh) { card = &cards[c]; break; }
        if (card) card_ok++;

        KVColdBase kb;
        kvcb_init(&kb);
        snprintf(path, sizeof path, "%s/sem_sess_%u.kvc", dir, t->sid);
        int lr = kvcb_load(&kb, path);
        int32_t *dt = NULL;
        uint32_t nd = 0;
        int32_t bn0 = 0;
        snprintf(path, sizeof path, "%s/sem_sess_%u.kvd", dir, t->sid);
        int ur = kvcb_unspill(&dt, &nd, &bn0, path);
        int bh = (lr == 0) && (fnv_update(FNV_OFF, kb.blob, kb.size) == t->base_hash);
        if (bh && card && card->store_size == kb.size) base_ok++;
        if (ur == 0 && nd == t->suffix_n && bn0 == kb.n_tokens) suf_ok++;
        if (bh && ur == 0 && live_hash(kb.blob, (uint32_t)kb.size, dt, nd) == t->live_hash) live_ok++;
        free(dt);
        kvcb_clear(&kb);
    }
    printf("recall from files: %d totems loaded, %d cards replayed (CRC-32 checked)\n", nr, nc);
    printf("  route replay : valid %d (END ok %d) · stale %d · re-routed from registry %d\n",
           rvalid, rend, rstale, rre);
    printf("  state chain  : card %d · base verified %d · suffix reapplied %d · live byte-exact %d (of %d)\n",
           card_ok, base_ok, suf_ok, live_ok, nr);

    /* ---- tamper: KVCB/KVD carry no checksum, so the card layer must refuse */
    {
        int sid = 0;
        snprintf(path, sizeof path, "%s/sem_sess_%u.kvc", dir, sid);
        FILE *f = fopen(path, "rb+");
        if (f) { fseek(f, (long)sizeof(KVCBFileHdr) + 32, SEEK_SET); int ch = fgetc(f);
                 fseek(f, (long)sizeof(KVCBFileHdr) + 32, SEEK_SET); fputc(ch ^ 0xFF, f); fclose(f); }
        KVColdBase kb;
        kvcb_init(&kb);
        int lr = kvcb_load(&kb, path);
        int bh = (lr == 0) ? (fnv_update(FNV_OFF, kb.blob, kb.size) == tot[sid].base_hash) : -1;
        printf("tamper base byte: kvcb_load %s · base hash %s · verdict %s\n",
               lr == 0 ? "ACCEPTS (no internal checksum)" : "rejects",
               bh == 1 ? "matches" : "MISMATCH",
               (lr == 0 && bh != 1) ? "REFUSED by card layer (correct)" : "WRONG");
        kvcb_clear(&kb);
        uint8_t *bb = (uint8_t *)malloc(tot[sid].base_size);
        make_base(tot[sid].sid, bb, tot[sid].base_size);
        KVColdBase kb2;
        kvcb_init(&kb2);
        kb2.blob = bb; kb2.size = tot[sid].base_size; kb2.n_tokens = 10; kb2.have = 1;
        kvcb_save(&kb2, path);
        kvcb_clear(&kb2);
    }
    {
        int sid = 1;
        snprintf(path, sizeof path, "%s/sem_sess_%u.kvd", dir, sid);
        FILE *f = fopen(path, "rb+");
        if (f) { fseek(f, (long)sizeof(KVDFileHdr), SEEK_SET); int ch = fgetc(f);
                 fseek(f, (long)sizeof(KVDFileHdr), SEEK_SET); fputc(ch ^ 0xFF, f); fclose(f); }
        KVColdBase kb;
        kvcb_init(&kb);
        snprintf(path, sizeof path, "%s/sem_sess_%u.kvc", dir, sid);
        kvcb_load(&kb, path);
        int32_t *dt = NULL;
        uint32_t nd = 0;
        int32_t bn0 = 0;
        snprintf(path, sizeof path, "%s/sem_sess_%u.kvd", dir, sid);
        kvcb_unspill(&dt, &nd, &bn0, path);
        uint64_t lh = live_hash(kb.blob, (uint32_t)kb.size, dt, nd);
        printf("tamper suffix token: live hash %s · verdict %s\n",
               lh == tot[sid].live_hash ? "matches" : "MISMATCH",
               lh != tot[sid].live_hash ? "REFUSED by live hash (correct)" : "WRONG");
        free(dt);
        kvcb_clear(&kb);
        kvcb_spill(tot[sid].suffix, tot[sid].suffix_n, 10, path);
    }
}

/* ---------------- main ---------------- */
static const char *FAM_NAME[4] = { "knn6+MST", "knn16+MST", "complete", "bucket ring+MST" };

int main(int argc, char **argv) {
    const char *ap = (argc > 1) ? argv[1] : "build/kv_anchors.bin";
    const char *dir = (argc > 2) ? argv[2] : "build";
    const uint64_t SEED = 20261210ull;
    const int EPOCHS = 2000;

    int dim = 0, ntr = 0;
    K = anch_load(ap, C, ANCHR_MAXK, ANCHR_MAXD, &dim, &ntr);
    if (K <= 0) { printf("anch_load failed: %d (%s)\n", K, ap); return 1; }
    DIM = dim;
    if (K > MAXN) { printf("K %d > MAXN %d\n", K, MAXN); return 1; }

    printf("=== SEMANTIC SPANNING PROBE: anchor table as the bucket graph ===\n");
    printf("file %s\n", ap);
    printf("anchors K=%d dim=%d ntrained=%d  (anch_load verified magic+FNV checksum)\n", K, DIM, ntr);

    dist_matrix();
    {
        double mn = 1e300, mx = 0, sum = 0;
        long n = 0;
        for (int i = 0; i < K; i++)
            for (int j = i + 1; j < K; j++) {
                double d = gdist[i][j];
                if (d < mn) mn = d;
                if (d > mx) mx = d;
                sum += d; n++;
            }
        printf("centroid L2: min %.4f  mean %.4f  max %.4f  (ratio %.2fx, %ld pairs)\n",
               mn, sum / (double)n, mx, mx / (mn > 0 ? mn : 1), n);
        g_medge = sum / (double)n;
    }

    /* root = bucket nearest the centroid mean (deterministic, no rng) */
    {
        double mean[ANCHR_MAXD] = {0};
        for (int i = 0; i < K; i++)
            for (int t = 0; t < DIM; t++) mean[t] += C[(size_t)i * DIM + t];
        for (int t = 0; t < DIM; t++) mean[t] /= K;
        double bd = 1e300; g_root = 0;
        for (int i = 0; i < K; i++) {
            double d = 0;
            for (int t = 0; t < DIM; t++) { double e = mean[t] - C[(size_t)i * DIM + t]; d += e * e; }
            if (d < bd) { bd = d; g_root = i; }
        }
    }

    /* --- family x tree metrics (all pairs) --- */
    printf("\n=== step-cost model: hop = one bucket lookup (O(dim), distance-independent)\n");
    printf("    -> steps is the operative cost; stretch is diagnostic only ===\n");
    for (int fam = 0; fam < 4; fam++) {
        build_family(fam);
        int maxdeg = 0;
        for (int u = 0; u < K; u++) if (gdeg[u] > maxdeg) maxdeg = gdeg[u];
        printf("\n[family %d %s] graph %ld edges, max degree %d\n", fam, FAM_NAME[fam], graph_edges(), maxdeg);
        tree_kruskal();
        printf("  tree kruskal: %ld edges (need %d), connected %d\n", tnedges, K - 1, tree_connected());
        print_route_metrics("kruskal");
        tree_onion();
        printf("  tree onion(root %d): %ld edges, connected %d\n", g_root, tnedges, tree_connected());
        print_route_metrics("onion (BFS)");
        tree_snake();
        printf("  tree snake(DFS): %ld edges, connected %d\n", tnedges, tree_connected());
        print_route_metrics("snake (DFS)");
    }

    /* --- register -> lock -> churn -> recall on knn6 --- */
    build_family(0);
    tree_kruskal();
    printf("\n=== RECALL: register -> lock -> churn -> recall (family knn6+MST, %d epochs) ===\n", EPOCHS);
    printf("epoch-0 tree: %ld edges (need %d), connected %d, hash %016" PRIx64 "\n",
           tnedges, K - 1, tree_connected(), tree_hash());

    static int ps[NP], pe[NP];
    static Key key[NP], ckey[NP];
    rng_seed(99);
    for (int i = 0; i < NP; i++) {
        ps[i] = (int)rng_below((uint32_t)K);
        do { pe[i] = (int)rng_below((uint32_t)K); } while (pe[i] == ps[i] && K > 1);
    }
    lock_reset();
    int kenc = 0; long ksum = 0, kmax = 0;
    for (int i = 0; i < NP; i++) {
        if (key_encode(ps[i], pe[i], &key[i]) == 0) {
            kenc++; ksum += key[i].n; if (key[i].n > kmax) kmax = key[i].n;
            int path[MAXN], n = tree_path(ps[i], pe[i], path);
            for (int t = 0; t + 1 < n; t++) lock_add(path[t], path[t + 1]);
        }
    }
    printf("register: %d pairs, %d keys, mean %ld steps max %ld; locked edges %ld (%.1f%% of tree)\n",
           NP, kenc, ksum / (kenc ? kenc : 1), kmax, lkcount,
           100.0 * (double)lkcount / (double)(K - 1));

    static int cs[NP], ce[NP];
    rng_seed(11);
    int cenc = 0; long csum = 0;
    for (int i = 0; i < NP; i++) {
        cs[i] = (int)rng_below((uint32_t)K);
        ce[i] = (int)rng_below((uint32_t)K);
        if (cs[i] != ce[i] && key_encode(cs[i], ce[i], &ckey[i]) == 0) { cenc++; csum += ckey[i].n; }
    }
    printf("control (NOT locked): %d pairs, %d keys, mean %ld steps\n",
           NP, cenc, csum / (cenc ? cenc : 1));

    long applied = churn(EPOCHS, SEED ^ 0xA5A5A5A5A5A5A5A5ull);
    printf("churn: %ld flips applied / %d epochs; tree %ld edges, connected %d, hash %016" PRIx64 "\n",
           applied, EPOCHS, tnedges, tree_connected(), tree_hash());

    long locked_intact = 0, locked_bad = 0;
    for (int u = 0; u < K; u++)
        for (int v = u + 1; v < K; v++)
            if (lk[u][v]) { if (tadj[u][v]) locked_intact++; else locked_bad++; }

    int lvalid = 0, linv = 0, lmis = 0, cvalid = 0, cinv = 0;
    for (int i = 0; i < NP; i++) {
        int end;
        int ok = key_replay(&key[i], &end);
        if (ok) { lvalid++; if (end != key[i].end) lmis++; } else linv++;
        if (cenc && i < cenc) {
            int ce2;
            if (key_replay(&ckey[i], &ce2)) cvalid++; else cinv++;
        }
    }
    printf("recall locked  : valid %d  stale-invalid %d  misdirected %d  (of %d)\n", lvalid, linv, lmis, kenc);
    printf("recall control : valid %d  stale-invalid %d  (of %d)\n", cvalid, cinv, cenc);
    printf("locked edges intact after churn: %ld / %ld (bad %ld)\n", locked_intact, locked_intact + locked_bad, locked_bad);

    /* --- totem registry: retire the lock, keep the walk ------------- */
    typedef struct { Key k; uint8_t live; } Totem;
    static Totem totem[NP];
    int ntotem = 0;
    for (int i = 0; i < NP; i++) {
        if (i % 2 || key[i].n == 0) continue;   /* retire half */
        totem[ntotem].k = key[i];
        totem[ntotem].live = 1;
        ntotem++;
        int path[MAXN], n = tree_path(key[i].start, key[i].end, path);
        for (int t = 0; t + 1 < n; t++) lock_del(path[t], path[t + 1]);
    }
    printf("\nregistry: %d totems written, locks now %ld (retired half)\n", ntotem, lkcount);

    applied = churn(500, SEED ^ 0x5A5A5A5A5A5A5A5Aull);
    printf("churn after retire: %ld flips; tree %ld edges, connected %d\n",
           applied, tnedges, tree_connected());

    int told_valid = 0, told_stale = 0, tnew_valid = 0, tend_ok = 0;
    for (int i = 0; i < ntotem; i++) {
        int end;
        if (key_replay(&totem[i].k, &end)) told_valid++; else told_stale++;
        Key nk;
        if (key_encode(totem[i].k.start, totem[i].k.end, &nk) == 0) {
            int end2;
            if (key_replay(&nk, &end2)) { tnew_valid++; if (end2 == totem[i].k.end) tend_ok++; }
        }
    }
    printf("registry replay: old key valid %d / stale %d ; re-route from registry valid %d, END correct %d (of %d)\n",
           told_valid, told_stale, tnew_valid, tend_ok, ntotem);

    /* --- bonds: registered pointer pairs are 1-step shortcuts ------------ */
    printf("\nbonds (pointer pairs as extra route edges, tree from the churned state):\n");
    {
        const int bcounts[] = { 0, 8, 16, 32 };
        static uint16_t bu[32], bv[32];
        rng_seed(5);
        for (int i = 0; i < 32; i++) {
            bu[i] = (uint16_t)rng_below((uint32_t)K);
            do { bv[i] = (uint16_t)rng_below((uint32_t)K); } while (bv[i] == bu[i]);
        }
        for (int bi = 0; bi < 4; bi++) {
            memset(bond, 0, sizeof bond);
            for (int i = 0; i < bcounts[bi]; i++) bond[bu[i]][bv[i]] = bond[bv[i]][bu[i]] = 1;
            long sum = 0, cnt = 0;
            for (int i = 0; i < K; i++)
                for (int j = i + 1; j < K; j++) {
                    int d = bond_route(i, j);
                    if (d >= 0) { sum += d; cnt++; }
                }
            printf("  %2d bonds: mean %.2f steps over %ld pairs\n",
                   bcounts[bi], cnt ? (double)sum / (double)cnt : 0.0, cnt);
        }
        memset(bond, 0, sizeof bond);
    }

    /* --- lock saturation: where does churn stop? ------------------------- */
    printf("\nlock saturation (knn6 tree, 1000 epochs each):\n");
    printf("  %-8s %-8s %-8s %s\n", "routes", "locked", "share", "flips/1000");
    {
        const int pcounts[] = { 8, 16, 32, 64 };
        for (int pi = 0; pi < 4; pi++) {
            build_family(0);
            tree_kruskal();
            lock_reset();
            rng_seed(99);
            for (int i = 0; i < pcounts[pi]; i++) {
                int a = (int)rng_below((uint32_t)K), b;
                do { b = (int)rng_below((uint32_t)K); } while (b == a);
                int path[MAXN], n = tree_path(a, b, path);
                for (int t = 0; t + 1 < n; t++) lock_add(path[t], path[t + 1]);
            }
            long fl = churn(1000, SEED ^ 0xA5A5A5A5A5A5A5A5ull);
            printf("  %-8d %-8ld %-8.1f%% %ld\n", pcounts[pi], lkcount,
                   100.0 * (double)lkcount / (double)(K - 1), fl);
        }
        lock_reset();
    }

    /* --- invariant + determinism ------------------------------------------------- */
    printf("\ninvariants: tree %ld edges (need %d) %s · connected %s · locked intact %s · misdirected %s\n",
           tnedges, K - 1, tnedges == K - 1 ? "OK" : "FAIL",
           tree_connected() ? "OK" : "FAIL",
           locked_bad == 0 ? "OK" : "FAIL",
           lmis == 0 ? "OK(0 by construction)" : "FAIL");
    {
        build_family(0); tree_kruskal();
        long a1 = churn(EPOCHS, SEED ^ 0xA5A5A5A5A5A5A5A5ull);
        uint64_t h1 = tree_hash();
        build_family(0); tree_kruskal();
        long a2 = churn(EPOCHS, SEED ^ 0xA5A5A5A5A5A5A5A5ull);
        uint64_t h2 = tree_hash();
        printf("replay determinism: hash %016" PRIx64 " == %016" PRIx64 " %s (flips %ld / %ld)\n",
               h1, h2,
               h1 == h2 ? "IDENTICAL" : "DIFFERS", a1, a2);
    }

    wiring_phase(dir);
    return 0;
}
