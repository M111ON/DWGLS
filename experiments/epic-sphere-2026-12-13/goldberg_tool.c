/* goldberg_tool.c - Goldberg / RDH page addressing, C version.
 *
 * Builds the class-I geodesic sphere (T = m^2) from the icosahedron with an
 * exact integer-key dedupe, takes its dual (the Goldberg polyhedron), and walks
 * the 1/12 page: one pentagon plus the hexagon rings around it.
 *
 *   geodesic: V = 10m^2+2, F = 20m^2, E = 30m^2
 *   Goldberg: V = 20m^2,   F = 10m^2+2, E = 30m^2   (12 pentagons)
 *   72 = 12 pentagons x (itself + 5 neighbours), independent of T
 *
 * Every value has a closed form, so the run checks the construction against
 * the formulas instead of trusting it.
 *
 * Build: gcc -O2 -std=gnu11 -o goldberg_tool.exe goldberg_tool.c -lm
 * Run:   ./goldberg_tool.exe
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

/* ---------------------------------------------------------------- hash map */
typedef struct {
    int64_t *k;     /* cap * 3 quantized coordinates */
    int32_t *val;   /* cap, -1 = empty */
    int32_t cap, mask, n;
} Map;

static uint64_t mix64(uint64_t h) {
    h ^= h >> 33; h *= 0xff51afd7ed558ccdULL;
    h ^= h >> 33; h *= 0xc4ceb9fe1a85ec53ULL;
    h ^= h >> 33; return h;
}

static void map_init(Map *M, int want) {
    int cap = 16;
    while (cap < want * 2) cap <<= 1;
    M->cap = cap; M->mask = cap - 1; M->n = 0;
    M->k = calloc((size_t)cap * 3, sizeof(int64_t));
    M->val = malloc((size_t)cap * sizeof(int32_t));
    for (int i = 0; i < cap; i++) M->val[i] = -1;
}

static void map_free(Map *M) { free(M->k); free(M->val); }

static int map_add(Map *M, int64_t x, int64_t y, int64_t z, int *isnew) {
    uint64_t h = mix64((uint64_t)x * 0x9E3779B97F4A7C15ULL
                     ^ (uint64_t)y * 0xC2B2AE3D27D4EB4FULL
                     ^ (uint64_t)z * 0x165667B19E3779F9ULL);
    int i = (int)(h & (uint64_t)M->mask);
    while (M->val[i] >= 0) {
        if (M->k[3 * i] == x && M->k[3 * i + 1] == y && M->k[3 * i + 2] == z) {
            *isnew = 0;
            return M->val[i];
        }
        i = (i + 1) & M->mask;
    }
    M->k[3 * i] = x; M->k[3 * i + 1] = y; M->k[3 * i + 2] = z;
    M->val[i] = M->n;
    *isnew = 1;
    return M->n++;
}

/* --------------------------------------------------------------- geometry */
typedef struct { double x, y, z; } Vec;

static Vec vnorm(Vec p) {
    double L = sqrt(p.x * p.x + p.y * p.y + p.z * p.z);
    p.x /= L; p.y /= L; p.z /= L;
    return p;
}

static Vec vadd(Vec a, Vec b) { Vec r = {a.x + b.x, a.y + b.y, a.z + b.z}; return r; }
static Vec vscale(Vec a, double s) { Vec r = {a.x * s, a.y * s, a.z * s}; return r; }

static void icosahedron(Vec *V, int (*F)[3]) {
    double t = (1.0 + sqrt(5.0)) / 2.0;
    double raw[12][3] = {{-1, t, 0}, {1, t, 0}, {-1, -t, 0}, {1, -t, 0},
                        {0, -1, t}, {0, 1, t}, {0, -1, -t}, {0, 1, -t},
                        {t, 0, -1}, {t, 0, 1}, {-t, 0, -1}, {-t, 0, 1}};
    for (int i = 0; i < 12; i++) {
        V[i].x = raw[i][0]; V[i].y = raw[i][1]; V[i].z = raw[i][2];
        V[i] = vnorm(V[i]);
    }
    int f[20][3] = {{0, 11, 5}, {0, 5, 1}, {0, 1, 7}, {0, 7, 10}, {0, 10, 11},
                    {1, 5, 9}, {5, 11, 4}, {11, 10, 2}, {10, 7, 6}, {7, 1, 8},
                    {3, 9, 4}, {3, 4, 2}, {3, 2, 6}, {3, 6, 8}, {3, 8, 9},
                    {4, 9, 5}, {2, 4, 11}, {6, 2, 10}, {8, 6, 7}, {9, 8, 1}};
    memcpy(F, f, sizeof f);
}

/* ------------------------------------------------------------ geodesic --- */
typedef struct {
    int nv, nf, ne;
    Vec *P;          /* vertices */
    int (*F)[3];     /* faces */
} Mesh;

static Mesh geodesic(int m) {
    Vec ico[12];
    int IF[20][3];
    icosahedron(ico, IF);

    int expect_v = 10 * m * m + 2, expect_f = 20 * m * m;
    Map M;
    map_init(&M, expect_v);
    Vec *P = malloc((size_t)expect_v * sizeof(Vec));
    int(*F)[3] = malloc((size_t)expect_f * 3 * sizeof(int));
    int nf = 0;

    for (int f = 0; f < 20; f++) {
        Vec A = ico[IF[f][0]], B = ico[IF[f][1]], C = ico[IF[f][2]];
        int *g = malloc((size_t)(m + 1) * (m + 1) * sizeof(int));
        for (int i = 0; i <= m; i++) {
            for (int j = 0; j <= m - i; j++) {
                Vec p = vadd(vadd(vscale(A, (double)i), vscale(B, (double)j)),
                             vscale(C, (double)(m - i - j)));
                p = vnorm(p);
                int64_t kx = (int64_t)llround(p.x * 1e12);
                int64_t ky = (int64_t)llround(p.y * 1e12);
                int64_t kz = (int64_t)llround(p.z * 1e12);
                int isnew;
                int id = map_add(&M, kx, ky, kz, &isnew);
                if (isnew) P[id] = p;
                g[i * (m + 1) + j] = id;
            }
        }
        for (int i = 0; i < m; i++) {
            for (int j = 0; j < m - i; j++) {
                F[nf][0] = g[i * (m + 1) + j];
                F[nf][1] = g[(i + 1) * (m + 1) + j];
                F[nf][2] = g[i * (m + 1) + j + 1];
                nf++;
                if (i + j < m - 1) {
                    F[nf][0] = g[(i + 1) * (m + 1) + j];
                    F[nf][1] = g[(i + 1) * (m + 1) + j + 1];
                    F[nf][2] = g[i * (m + 1) + j + 1];
                    nf++;
                }
            }
        }
        free(g);
    }
    Mesh out = {M.n, nf, 0, P, F};
    out.ne = 3 * nf / 2;
    map_free(&M);
    return out;
}

/* ------------------------------------------------------------ page walk --- */
typedef struct {
    int hex_ring[4];     /* hexagons at ring 1, 2, 3 (BFS on the dual) */
    int pent_ok;
} Page;

static int cmp_i64(const void *a, const void *b) {
    int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
    return x < y ? -1 : x > y;
}

static Page page_from_pentagon(const Mesh *G, int cap) {
    int nv = G->nv, n = 3 * G->nf;
    int64_t *k = malloc((size_t)n * sizeof(int64_t));
    int idx = 0;
    for (int f = 0; f < G->nf; f++) {
        for (int e = 0; e < 3; e++) {
            int a = G->F[f][e], b = G->F[f][(e + 1) % 3];
            int lo = a < b ? a : b, hi = a < b ? b : a;
            k[idx++] = (int64_t)lo * cap + hi;
        }
    }
    qsort(k, (size_t)n, sizeof(int64_t), cmp_i64);

    int *vadj = calloc((size_t)nv * 8, sizeof(int));
    int *vdeg = calloc((size_t)nv, sizeof(int));
    for (int i = 0; i < n; i++) {
        if (i && k[i] == k[i - 1]) continue;              /* unique edges */
        int lo = (int)(k[i] / cap), hi = (int)(k[i] % cap);
        vadj[lo * 8 + vdeg[lo]++] = hi;
        vadj[hi * 8 + vdeg[hi]++] = lo;
    }
    free(k);

    Page pg = {{0, 0, 0}, 0};
    int pent_v = -1, npent = 0;
    for (int v = 0; v < nv; v++) {
        if (vdeg[v] == 5) { npent++; if (pent_v < 0) pent_v = v; }
    }
    pg.pent_ok = (npent == 12);

    int *seen = calloc((size_t)nv, sizeof(int));
    int *cur = malloc((size_t)nv * sizeof(int));
    int *nxt = malloc((size_t)nv * sizeof(int));
    int nc = 1;
    cur[0] = pent_v;
    seen[pent_v] = 1;
    for (int r = 0; r < 3; r++) {
        int nn = 0;
        for (int i = 0; i < nc; i++) {
            for (int d = 0; d < vdeg[cur[i]]; d++) {
                int y = vadj[cur[i] * 8 + d];
                if (!seen[y]) { seen[y] = 1; nxt[nn++] = y; }
            }
        }
        pg.hex_ring[r] = nn;
        int *t = cur;
        cur = nxt;
        nxt = t;
        nc = nn;
    }
    free(cur); free(nxt); free(seen); free(vadj); free(vdeg);
    return pg;
}

int main(int argc, char **argv) {
    int fails = 0;
    if (argc > 1 && !strcmp(argv[1], "--bench")) {
        int m = 8, reps = 200;
        clock_t t0 = clock();
        for (int r = 0; r < reps; r++) {
            Mesh G = geodesic(m);
            free(G.P);
            free(G.F);
        }
        clock_t t1 = clock();
        Mesh G = geodesic(m);
        for (int r = 0; r < reps; r++) {
            Page pg = page_from_pentagon(&G, 8192);
            (void)pg;
        }
        clock_t t2 = clock();
        free(G.P);
        free(G.F);
        double us1 = 1e6 * (double)(t1 - t0) / CLOCKS_PER_SEC / reps;
        double us2 = 1e6 * (double)(t2 - t1) / CLOCKS_PER_SEC / reps;
        printf("m=8 (T=64, V=642, F=1280): geodesic %.2f us | page walk %.2f us\n", us1, us2);
        return 0;
    }
    printf("Goldberg class-I family (T = m^2), C implementation\n");
    printf("  %2s %4s %6s %6s %6s %6s %6s %4s %3s  %-14s %s\n",
           "m", "T", "geoV", "geoF", "goldV", "goldF", "E", "pent", "chi",
           "hex rings", "time");
    for (int m = 1; m <= 8; m++) {
        clock_t t0 = clock();
        Mesh G = geodesic(m);
        Page pg = page_from_pentagon(&G, 4096);
        double ms = 1000.0 * (double)(clock() - t0) / CLOCKS_PER_SEC;

        int T = m * m;
        int goldV = G.nf, goldF = G.nv;
        int chi = goldV - G.ne + goldF;
        int ok = G.nv == 10 * T + 2 && G.nf == 20 * T && G.ne == 30 * T
              && pg.pent_ok && chi == 2;
        if (m >= 3) {
            ok = ok && pg.hex_ring[0] == 5 && pg.hex_ring[1] == 10
                    && pg.hex_ring[2] == 15;
        }
        if (!ok) fails++;
        printf("  %2d %4d %6d %6d %6d %6d %6d %4d %3d  %2d/%-2d/%-2d %-8s %.1f ms\n",
               m, T, G.nv, G.nf, goldV, goldF, G.ne, pg.pent_ok ? 12 : -1, chi,
               pg.hex_ring[0], pg.hex_ring[1], pg.hex_ring[2],
               ok ? "PASS" : "FAIL", ms);
        free(G.P);
        free(G.F);
    }
    printf("\n  72 = 12 pentagons x (itself + 5 neighbours) = 12 x 6, every T > 1\n");
    printf("  T = 4 reproduces the hexagon-cube counts 42/80/120\n");
    printf("  T = 16 gives V = 162\n");
    printf("\n%s\n", fails ? "FAIL" : "PASS");
    return fails ? 1 : 0;
}
