/* route_compare.c - one vector set, two routing strategies, one yardstick.
 *
 * Both routers run on the SAME nomic embeddings and the SAME anchor table, so
 * the only difference is how buckets are chosen:
 *
 *   flat top-b : rank every bucket by centroid distance, take the best b
 *                (the classic anchor pruning - what ANN does at its core)
 *   tree BFS   : expand the spanning tree from the query's own bucket,
 *                breadth-first, take the first b buckets (the spanning field)
 *
 * Candidates from the chosen buckets are re-ranked exactly (dot product on
 * L2-normalised vectors = cosine), then scored against BEIR qrels and against
 * the exact brute-force top-10.  Metrics: recall@10, nDCG@10, hit@10 and the
 * actual share of the corpus scanned, so the comparison is at matched work.
 *
 * Inputs (all produced by embed_scifact.py + qrels.txt):
 *   docs.f32     N x dim float32
 *   queries.f32  Q x dim float32
 *   qrels.txt    "qidx  n  doc1 doc2 ..." per line (only queries with qrels)
 *
 * Build: gcc -O2 -std=gnu11 -I../../core -o route_compare route_compare.c -lm
 * Run:   ./route_compare build/docs.f32 build/queries.f32 build/qrels.txt 768 64
 */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

#include "anchor_route.h"

#define MAXK 512
#define TOPN 10

static int N, NDIM, NQ;
static float *X;      /* docs  */
static float *Q;      /* queries */

static int K;               /* anchors */
static float *C;            /* K x NDIM centroids */
static int *lab;            /* N bucket labels */
static int *bcount, *boff, *bmem;   /* bucket membership (CSR) */

/* bucket graph + spanning tree */
static uint8_t *gadj;
static int *gdeg, *gnb;      /* gnb[u*MAXK + i] */
static int *tpar;           /* BFS parent, -1 at root */
static int *tnb, *tdeg;     /* tree adjacency (undirected) */
static int *torder;         /* BFS order */
static int troot;


static double dot(const float *a, const float *b) {
    double s = 0;
    for (int i = 0; i < NDIM; i++) s += (double)a[i] * (double)b[i];
    return s;
}
static double dist2(const float *a, const float *b) {
    double s = 0;
    for (int i = 0; i < NDIM; i++) { double d = (double)a[i] - (double)b[i]; s += d * d; }
    return s;
}

static int load_f32(const char *path, float **out, int expect_dim) {
    FILE *f = fopen(path, "rb");
    if (!f) { printf("cannot open %s\n", path); return -1; }
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz <= 0 || sz % (long)(expect_dim * 4)) { fclose(f); printf("bad size %s\n", path); return -1; }
    long n = sz / (long)(expect_dim * 4);
    float *p = (float *)malloc((size_t)sz);
    if (!p || fread(p, 1, (size_t)sz, f) != (size_t)sz) { fclose(f); free(p); return -1; }
    fclose(f);
    *out = p;
    return (int)n;
}

/* ---------------- bucket graph: kNN over centroids + MST ---------------- */
typedef struct { double w; int u, v; } Edge;
static Edge *elist;
static int nedge;
static int edge_cmp(const void *a, const void *b) {
    const Edge *x = (const Edge *)a, *y = (const Edge *)b;
    if (x->w < y->w) return -1;
    if (x->w > y->w) return 1;
    if (x->u != y->u) return (x->u > y->u) - (x->u < y->u);
    return (x->v > y->v) - (x->v < y->v);
}
static void gadd(int u, int v) {
    if (u == v || gadj[(size_t)u * K + v]) return;
    gadj[(size_t)u * K + v] = gadj[(size_t)v * K + u] = 1;
    gnb[(size_t)u * MAXK + gdeg[u]++] = v;
    gnb[(size_t)v * MAXK + gdeg[v]++] = u;
}
static void gsort(void) {
    for (int u = 0; u < K; u++)
        for (int a = 1; a < gdeg[u]; a++) {
            int x = gnb[(size_t)u * MAXK + a], b = a - 1;
            while (b >= 0 && gnb[(size_t)u * MAXK + b] > x) { gnb[(size_t)u * MAXK + b + 1] = gnb[(size_t)u * MAXK + b]; b--; }
            gnb[(size_t)u * MAXK + b + 1] = x;
        }
}
static void build_bucket_graph(int knn) {
    for (int i = 0; i < K; i++)
        for (int a = 0; a < knn; a++) {
            int best = -1;
            double bd = 1e300;
            for (int j = 0; j < K; j++) {
                if (j == i || gadj[(size_t)i * K + j]) continue;
                double d = dist2(C + (size_t)i * NDIM, C + (size_t)j * NDIM);
                if (d < bd || (d == bd && j < best)) { bd = d; best = j; }
            }
            if (best < 0) break;
            gadd(i, best);
        }
    /* MST over centroids guarantees connectivity */
    nedge = 0;
    for (int u = 0; u < K; u++)
        for (int q = 0; q < gdeg[u]; q++) {
            int v = gnb[(size_t)u * MAXK + q];
            if (v < u) continue;
            elist[nedge].w = dist2(C + (size_t)u * NDIM, C + (size_t)v * NDIM);
            elist[nedge].u = u; elist[nedge].v = v; nedge++;
        }
    qsort(elist, (size_t)nedge, sizeof(Edge), edge_cmp);
    int *par = (int *)malloc((size_t)K * sizeof(int));
    for (int i = 0; i < K; i++) par[i] = i;
    for (int i = 0; i < nedge; i++) {
        int a = elist[i].u, b = elist[i].v, ra = a, rb = b;
        while (par[ra] != ra) ra = par[ra];
        while (par[rb] != rb) rb = par[rb];
        if (ra == rb) continue;
        par[ra] = rb;
        gadd(a, b);
    }
    free(par);
    gsort();
}
static void build_tree(void) {
    int *seen = (int *)calloc((size_t)K, sizeof(int));
    int *q = (int *)malloc((size_t)K * sizeof(int));
    int qh = 0, qt = 0;
    for (int i = 0; i < K; i++) tpar[i] = -2;
    tpar[troot] = -1; seen[troot] = 1; q[qt++] = troot;
    while (qh < qt) {
        int u = q[qh++];
        for (int i = 0; i < gdeg[u]; i++) {
            int v = gnb[(size_t)u * MAXK + i];
            if (seen[v]) continue;
            seen[v] = 1; tpar[v] = u; q[qt++] = v;
        }
    }
    memcpy(torder, q, (size_t)K * sizeof(int));
    for (int u = 0; u < K; u++) tdeg[u] = 0;
    for (int v = 0; v < K; v++) {
        int u = tpar[v];
        if (u < 0) continue;
        tnb[(size_t)u * K + tdeg[u]++] = v;
        tnb[(size_t)v * K + tdeg[v]++] = u;
    }
    free(q); free(seen);
}

/* ---------------- metrics ---------------- */
static double dcg(const double *g, int n) {
    double s = 0;
    for (int i = 0; i < n; i++) s += g[i] / log2((double)i + 2.0);
    return s;
}

typedef struct { double rec, ndcg, hit, scan, bhit; long n; } Acc;

static int top10(const float *q, const int *cand, int nc, int *out) {
    double bd[TOPN];
    int bi[TOPN], m = 0;
    for (int i = 0; i < TOPN; i++) { bd[i] = -1e300; bi[i] = -1; }
    for (int t = 0; t < nc; t++) {
        int d = cand[t];
        double s = dot(q, X + (size_t)d * NDIM);
        if (m < TOPN || s > bd[TOPN - 1]) {
            int p = (m < TOPN) ? m++ : TOPN - 1;
            while (p > 0 && s > bd[p - 1]) { bd[p] = bd[p - 1]; bi[p] = bi[p - 1]; p--; }
            bd[p] = s; bi[p] = d;
        }
    }
    for (int i = 0; i < m; i++) out[i] = bi[i];
    return m;
}

static void score_query(const float *q, const int *cand, int nc,
                        const int *rel, int nrel, Acc *acc) {
    int got[TOPN];
    int m = top10(q, cand, nc, got);
    int hit = 0;
    double gains[TOPN];
    for (int i = 0; i < m; i++) {
        gains[i] = 0;
        for (int r = 0; r < nrel; r++) if (got[i] == rel[r]) { gains[i] = 1; hit++; break; }
    }
    int ideal = nrel < TOPN ? nrel : TOPN;
    double idcg = 0;
    for (int i = 0; i < ideal; i++) idcg += 1.0 / log2((double)i + 2.0);
    acc->rec += nrel ? (double)hit / (double)(nrel < TOPN ? nrel : TOPN) : 0;
    acc->ndcg += idcg > 0 ? dcg(gains, m) / idcg : 0;
    acc->hit += hit > 0;
    acc->scan += (double)nc / (double)N;
    acc->n++;
}

/* ---------------- best-first frontier over the tree ---------------- */
static int heap[MAXK], hn;
static double hkey[MAXK];
static void hpush(int v, double key) {
    int i = hn++;
    heap[i] = v; hkey[i] = key;
    while (i > 0) {
        int p = (i - 1) / 2;
        if (hkey[p] <= hkey[i]) break;
        int tv = heap[p]; heap[p] = heap[i]; heap[i] = tv;
        double tk = hkey[p]; hkey[p] = hkey[i]; hkey[i] = tk;
        i = p;
    }
}
static int hpop(void) {
    int r = heap[0];
    hn--;
    if (hn > 0) {
        heap[0] = heap[hn]; hkey[0] = hkey[hn];
        int i = 0;
        for (;;) {
            int l = 2 * i + 1, rr = l + 1, m = i;
            if (l < hn && hkey[l] < hkey[m]) m = l;
            if (rr < hn && hkey[rr] < hkey[m]) m = rr;
            if (m == i) break;
            int tv = heap[m]; heap[m] = heap[i]; heap[i] = tv;
            double tk = hkey[m]; hkey[m] = hkey[i]; hkey[i] = tk;
            i = m;
        }
    }
    return r;
}

/* ---------------- data dump for the molab visualisation ---------------- */
static double d_scan[16], d_rec[3][16], d_ndcg[3][16];
static int d_n;

static void dump_data(const char *prefix) {
    char p[512];
    FILE *f;
    snprintf(p, sizeof p, "%s_centroids.f32", prefix);
    f = fopen(p, "wb");
    if (f) { fwrite(C, sizeof(float), (size_t)K * NDIM, f); fclose(f); }
    snprintf(p, sizeof p, "%s_nodes.csv", prefix);
    f = fopen(p, "w");
    if (f) {
        fprintf(f, "id,size\n");
        for (int k = 0; k < K; k++) fprintf(f, "%d,%d\n", k, bcount[k]);
        fclose(f);
    }
    snprintf(p, sizeof p, "%s_edges.csv", prefix);
    f = fopen(p, "w");
    if (f) {
        fprintf(f, "u,v,dist,tree\n");
        for (int u = 0; u < K; u++)
            for (int v = u + 1; v < K; v++)
                if (gadj[(size_t)u * K + v])
                    fprintf(f, "%d,%d,%.6f,%d\n", u, v,
                            sqrt(dist2(C + (size_t)u * NDIM, C + (size_t)v * NDIM)),
                            (tpar[u] == v || tpar[v] == u) ? 1 : 0);
        fclose(f);
    }
    snprintf(p, sizeof p, "%s_routes.csv", prefix);
    f = fopen(p, "w");
    if (f) {
        fprintf(f, "b,scan,flat_rec,flat_ndcg,bfs_rec,bfs_ndcg,best_rec,best_ndcg\n");
        for (int i = 0; i < d_n; i++)
            fprintf(f, "%d,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f\n", (int)d_scan[i + 16],
                    d_scan[i], d_rec[0][i], d_ndcg[0][i], d_rec[1][i], d_ndcg[1][i],
                    d_rec[2][i], d_ndcg[2][i]);
        fclose(f);
    }
    printf("dumped %s_{centroids.f32,nodes.csv,edges.csv,routes.csv}\n", prefix);
}

int main(int argc, char **argv) {
    if (argc < 5) {
        printf("usage: %s docs.f32 queries.f32 qrels.txt dim [K]\n", argv[0]);
        return 1;
    }
    setvbuf(stdout, NULL, _IONBF, 0);
    NDIM = atoi(argv[4]);
    K = (argc > 5) ? atoi(argv[5]) : 64;
    if (K > MAXK) { printf("K > MAXK\n"); return 1; }
    int nd = load_f32(argv[1], &X, NDIM);
    int nq = load_f32(argv[2], &Q, NDIM);
    if (nd <= 0 || nq <= 0) return 1;
    N = nd; NQ = nq;

    /* qrels: qidx n idx... */
    int *rq = (int *)malloc((size_t)NQ * sizeof(int));
    int **rel = (int **)calloc((size_t)NQ, sizeof(int *));
    int *nrel = (int *)calloc((size_t)NQ, sizeof(int));
    int nqr = 0;
    FILE *f = fopen(argv[3], "r");
    if (!f) { printf("cannot open %s\n", argv[3]); return 1; }
    int qi, n;
    while (fscanf(f, "%d %d", &qi, &n) == 2) {
        if (qi < 0 || qi >= NQ || n < 0) { printf("bad qrels line\n"); return 1; }
        rel[qi] = (int *)malloc((size_t)n * sizeof(int));
        nrel[qi] = n;
        for (int i = 0; i < n; i++) if (fscanf(f, "%d", &rel[qi][i]) != 1) return 1;
        rq[nqr++] = qi;
    }
    fclose(f);

    printf("=== ROUTE COMPARE: %d docs x %d dim, %d queries (%d with qrels), K=%d anchors ===\n",
           N, NDIM, NQ, nqr, K);

    /* ---- anchors + labels + membership ---- */
    C = (float *)malloc((size_t)K * NDIM * sizeof(float));
    lab = (int *)malloc((size_t)N * sizeof(int));
    if (anch_train(X, N, NDIM, K, C, lab) != 0) { printf("anch_train failed\n"); return 1; }
    bcount = (int *)calloc((size_t)K, sizeof(int));
    boff = (int *)malloc((size_t)(K + 1) * sizeof(int));
    for (int i = 0; i < N; i++) bcount[lab[i]]++;
    boff[0] = 0;
    for (int k = 0; k < K; k++) boff[k + 1] = boff[k] + bcount[k];
    bmem = (int *)malloc((size_t)N * sizeof(int));
    {
        int *fill = (int *)calloc((size_t)K, sizeof(int));
        for (int i = 0; i < N; i++) bmem[boff[lab[i]] + fill[lab[i]]++] = i;
        free(fill);
    }

    /* ---- bucket graph + onion tree, root = bucket nearest the centroid mean ---- */
    gadj = (uint8_t *)calloc((size_t)K * K, 1);
    gdeg = (int *)calloc((size_t)K, sizeof(int));
    gnb = (int *)malloc((size_t)K * MAXK * sizeof(int));
    elist = (Edge *)malloc((size_t)(K * (K - 1) / 2 + 8) * sizeof(Edge));
    tpar = (int *)malloc((size_t)K * sizeof(int));
    torder = (int *)malloc((size_t)K * sizeof(int));
    tnb = (int *)malloc((size_t)K * K * sizeof(int));
    tdeg = (int *)calloc((size_t)K, sizeof(int));
    build_bucket_graph(6);
    {
        float *mean = (float *)calloc((size_t)NDIM, sizeof(float));
        for (int i = 0; i < N; i++)
            for (int d = 0; d < NDIM; d++) mean[d] += X[(size_t)i * NDIM + d];
        for (int d = 0; d < NDIM; d++) mean[d] /= (float)N;
        double bd = 1e300;
        for (int k = 0; k < K; k++) {
            double d = dist2(mean, C + (size_t)k * NDIM);
            if (d < bd) { bd = d; troot = k; }
        }
        free(mean);
    }
    build_tree();
    printf("bucket graph: root %d, tree parent set for %d buckets\n", troot, K);

    /* ---- exact ceiling ---- */
    Acc exact = {0};
    {
        int *all = (int *)malloc((size_t)N * sizeof(int));
        for (int i = 0; i < N; i++) all[i] = i;
        for (int i = 0; i < nqr; i++) {
            int qi2 = rq[i];
            score_query(Q + (size_t)qi2 * NDIM, all, N, rel[qi2], nrel[qi2], &exact);
        }
        free(all);
    }
    printf("\n%-22s %8s %8s %8s %8s\n", "router", "recall@10", "nDCG@10", "hit@10", "scan");
    printf("%-22s %8.4f %8.4f %8.4f %8.1f%%\n", "exact (ceiling)",
           exact.rec / exact.n, exact.ndcg / exact.n, exact.hit / exact.n, 100.0 * exact.scan / exact.n);

    const int bs[] = { 1, 2, 4, 8, 16, 32 };
    int bmax = (argc > 6) ? atoi(argv[6]) : 32;
    const char *dump = (argc > 7) ? argv[7] : NULL;
    int only = 0;
    int *cand = (int *)malloc((size_t)N * sizeof(int));
    int *bset = (int *)malloc((size_t)K * sizeof(int));
    int *bdist = (int *)malloc((size_t)K * sizeof(int));
    for (int bi = 0; bi < (int)(sizeof bs / sizeof bs[0]); bi++) {
        int b = bs[bi];
        if (b > K || b > bmax) continue;
        Acc flat = {0}, tree = {0}, best = {0};
        for (int i = 0; i < nqr; i++) {
            int qi2 = rq[i];
            const float *q = Q + (size_t)qi2 * NDIM;
            int qb = anch_assign(q, C, K, NDIM);

            /* flat: b nearest buckets */
            for (int k = 0; k < K; k++) bdist[k] = k;
            for (int a = 0; a < b; a++)
                for (int c2 = a + 1; c2 < K; c2++)
                    if (dist2(q, C + (size_t)bdist[c2] * NDIM) < dist2(q, C + (size_t)bdist[a] * NDIM)) {
                        int t = bdist[a]; bdist[a] = bdist[c2]; bdist[c2] = t;
                    }
            int nc = 0;
            for (int a = 0; a < b; a++)
                for (int m = boff[bdist[a]]; m < boff[bdist[a] + 1]; m++) cand[nc++] = bmem[m];
            score_query(q, cand, nc, rel[qi2], nrel[qi2], &flat);

            /* tree: BFS from the query bucket, first b buckets */
            if (only != 1) {
            int qh = 0, qt = 0;
            int *seen = (int *)calloc((size_t)K, sizeof(int));
            bset[qt++] = qb; seen[qb] = 1;
            while (qh < qt && qt < b) {
                int u = bset[qh++];
                for (int e = 0; e < gdeg[u] && qt < b; e++) {
                    int v = gnb[(size_t)u * MAXK + e];
                    if (!seen[v]) { seen[v] = 1; bset[qt++] = v; }
                }
            }
            nc = 0;
            for (int a = 0; a < qt; a++)
                for (int m = boff[bset[a]]; m < boff[bset[a] + 1]; m++) cand[nc++] = bmem[m];
            score_query(q, cand, nc, rel[qi2], nrel[qi2], &tree);
            free(seen);
            }

            /* tree best-first: stay connected, but always expand the nearest frontier */
            if (only != 2) {
                int seen2[MAXK] = {0};
                hn = 0;
                seen2[qb] = 1;
                for (int e = 0; e < tdeg[qb]; e++) {
                    int v = tnb[(size_t)qb * K + e];
                    if (!seen2[v]) { seen2[v] = 1; hpush(v, dist2(q, C + (size_t)v * NDIM)); }
                }
                int got = 0;
                bset[got++] = qb;
                while (hn > 0 && got < b) {
                    int u = hpop();
                    bset[got++] = u;
                    for (int e = 0; e < tdeg[u]; e++) {
                        int v = tnb[(size_t)u * K + e];
                        if (!seen2[v]) { seen2[v] = 1; hpush(v, dist2(q, C + (size_t)v * NDIM)); }
                    }
                }
                nc = 0;
                for (int a = 0; a < got; a++)
                    for (int m = boff[bset[a]]; m < boff[bset[a] + 1]; m++) cand[nc++] = bmem[m];
                score_query(q, cand, nc, rel[qi2], nrel[qi2], &best);
            }
        }
        if (d_n < 16) {
            d_scan[d_n] = 100.0 * flat.scan / flat.n;
            d_scan[d_n + 16] = (double)b;
            d_rec[0][d_n] = flat.rec / flat.n; d_ndcg[0][d_n] = flat.ndcg / flat.n;
            d_rec[1][d_n] = tree.rec / tree.n; d_ndcg[1][d_n] = tree.ndcg / tree.n;
            d_rec[2][d_n] = best.rec / best.n; d_ndcg[2][d_n] = best.ndcg / best.n;
            d_n++;
        }
        printf("%-22s %8.4f %8.4f %8.4f %8.1f%%\n", "flat top-b", flat.rec / flat.n, flat.ndcg / flat.n, flat.hit / flat.n, 100.0 * flat.scan / flat.n);
        printf("%-22s %8.4f %8.4f %8.4f %8.1f%%\n", "tree BFS (spanning)", tree.rec / tree.n, tree.ndcg / tree.n, tree.hit / tree.n, 100.0 * tree.scan / tree.n);
        printf("%-22s %8.4f %8.4f %8.4f %8.1f%%\n", "tree best-first", best.rec / best.n, best.ndcg / best.n, best.hit / best.n, 100.0 * best.scan / best.n);
    }
    if (dump) dump_data(dump);
    return 0;
}
