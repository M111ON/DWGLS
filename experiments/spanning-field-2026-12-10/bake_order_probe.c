/* bake_order_probe.c - reorder a REAL tensor by tree-derived bake orders and
 * prove the roundtrip is byte-identical.
 *
 * The locality metric from spanning_field_probe.c depends only on the
 * permutation, never on the payload bytes (MAP not COMPRESS), so a real model
 * cannot change it.  What a real payload CAN test is the bake itself: apply the
 * order per 20736-byte capo, invert it, and compare every byte.
 *
 * Orders compared: identity (control), stride-37 (the current bake), onion
 * (BFS), snake (DFS).  Every order is a permutation of 0..20735.
 *
 * Build: gcc -O2 -std=gnu11 -I../../core -o bake_order_probe bake_order_probe.c
 * Run:   ./bake_order_probe [model.gguf]
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>

#include "gguf_reader.h"

#define N 20736u
#define W 144u
#define ND 30
#define TD 34

/* ---------------- box26 graph ---------------- */
static int fdeg[N];
static uint32_t fnb[N][ND];
static void fam_add(uint32_t u, uint32_t v) {
    for (int k = 0; k < fdeg[u]; k++) if (fnb[u][k] == v) return;
    fnb[u][fdeg[u]++] = v;
    fnb[v][fdeg[v]++] = u;
}
static void build_box26(void) {
    memset(fdeg, 0, sizeof fdeg);
    for (uint32_t i = 0; i < N; i++) {
        int t = (int)(i / 1152u), k = (int)((i / W) % 8u), w = (int)(i % W);
        for (int dz = -1; dz <= 1; dz++)
            for (int dk = -1; dk <= 1; dk++)
                for (int dw = -1; dw <= 1; dw++) {
                    if (!dz && !dk && !dw) continue;
                    fam_add(i, (uint32_t)(((t + dz + 18) % 18) * 1152
                              + ((k + dk + 8) % 8) * (int)W
                              + ((w + dw + 144) % 144)));
                }
    }
}

/* ---------------- tree + orders ---------------- */
static int tdeg[N];
static uint32_t tadj[N][TD];
static void t_clear(void) { memset(tdeg, 0, sizeof tdeg); }
static void t_add(uint32_t u, uint32_t v) { tadj[u][tdeg[u]++] = v; tadj[v][tdeg[v]++] = u; }

static uint32_t onion_pos[N], dfs_pos[N];

static void build_orders(void) {
    build_box26();
    t_clear();
    static uint32_t q[N];
    static int32_t pv[N];
    uint32_t qh = 0, qt = 0;
    for (uint32_t i = 0; i < N; i++) pv[i] = -2;
    q[qt++] = 0; pv[0] = -1;
    while (qh < qt) {
        uint32_t u = q[qh++];
        onion_pos[u] = qh - 1;
        for (int k = 0; k < fdeg[u]; k++) {
            uint32_t v = fnb[u][k];
            if (pv[v] == -2) { pv[v] = (int32_t)u; q[qt++] = v; t_add(u, v); }
        }
    }
    /* snake = depth-first order of the same tree */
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

static uint32_t slot_of(int order, uint32_t cell) {
    switch (order) {
    case 0: return cell;
    case 1: return (uint32_t)(((uint64_t)cell * 37u) % N);
    case 2: return onion_pos[cell];
    default: return dfs_pos[cell];
    }
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    const char *path = argc > 1 ? argv[1] : "I:\\model\\qwen2.5-0.5b-instruct-q8_0.gguf";
    GgufReader r;
    memset(&r, 0, sizeof r);
    if (gguf_open(path, &r) != 0) { printf("cannot open %s\n", path); return 1; }

    /* pick the first tensor that holds at least one capo */
    uint32_t idx = 0;
    int found = 0;
    for (uint32_t i = 0; i < r.n_tensors; i++)
        if (r.sizes[i] >= N) { idx = i; found = 1; break; }
    if (!found) { printf("no tensor >= %u bytes\n", N); gguf_close(&r); return 1; }
    printf("model : %s\n", path);
    printf("tensor: %s  dtype %u  size %u bytes  (%u capos + %u tail)\n",
           r.names[idx], r.dtypes[idx], r.sizes[idx], r.sizes[idx] / N, r.sizes[idx] % N);

    uint8_t *buf = (uint8_t *)malloc(r.sizes[idx]);
    if (!buf || gguf_read_tensor(path, &r, idx, buf, r.sizes[idx]) != 0) {
        printf("read failed\n"); gguf_close(&r); free(buf); return 1;
    }
    uint32_t tsize = r.sizes[idx]; /* gguf_close frees r.sizes - keep the value */
    gguf_close(&r);
    printf("tensor read ok\n");

    build_orders();
    printf("orders built\n");
    static uint8_t tmp[N], back[N];
    const char *names[4] = { "identity", "stride-37", "onion(BFS)", "snake(DFS)" };
    uint32_t capos = tsize / N;
    for (int o = 0; o < 4; o++) {
        long bad = 0;
        for (uint32_t c = 0; c < capos; c++) {
            const uint8_t *src = buf + (size_t)c * N;
            for (uint32_t i = 0; i < N; i++) tmp[slot_of(o, i)] = src[i];
            for (uint32_t i = 0; i < N; i++) back[i] = tmp[slot_of(o, i)];
            if (memcmp(back, src, N) != 0) bad++;
        }
        printf("  %-9s order: %u capos, byte-identical %s (%ld bad)\n",
               names[o], capos, bad == 0 ? "yes" : "NO", bad);
    }
    free(buf);
    return 0;
}
