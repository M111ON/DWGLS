// cmp_delta.c — byte-level delta per layer, name-matched join of two GGUFs
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include "gguf_reader.h"

static int find_by_name(GgufReader *R, const char *name) {
    for (uint32_t i = 0; i < R->n_tensors; i++)
        if (strcmp(R->names[i], name) == 0) return (int)i;
    return -1;
}

// layer id: parse "blk.N." → N, else -1 (global)
static int layer_of(const char *name) {
    if (strncmp(name, "blk.", 4) != 0) return -1;
    return atoi(name + 4);
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s <a.gguf> <b.gguf>\n", argv[0]); return 1; }
    GgufReader A, B;
    if (gguf_open(argv[1], &A) != 0) { fprintf(stderr, "open A fail\n"); return 1; }
    if (gguf_open(argv[2], &B) != 0) { fprintf(stderr, "open B fail\n"); return 1; }

    // assume max 128 layers
    uint64_t Lbytes[128] = {0}, Ldiff[128] = {0};
    uint32_t Lcnt[128] = {0};
    uint64_t Gbytes = 0, Gdiff = 0;
    uint32_t Gcnt = 0, match = 0, skipped = 0;

    for (uint32_t i = 0; i < A.n_tensors; i++) {
        int j = find_by_name(&B, A.names[i]);
        if (j < 0) continue;
        if (A.sizes[i] != B.sizes[j]) { skipped++; continue; }
        match++;
        const uint8_t *pa = A.base + A.data_offset + A.offsets[i];
        const uint8_t *pb = B.base + B.data_offset + B.offsets[j];
        uint64_t diff = 0;
        for (uint32_t k = 0; k < A.sizes[i]; k++)
            if (pa[k] != pb[k]) diff++;
        int L = layer_of(A.names[i]);
        if (L >= 0 && L < 128) { Lbytes[L] += A.sizes[i]; Ldiff[L] += diff; Lcnt[L]++; }
        else { Gbytes += A.sizes[i]; Gdiff += diff; Gcnt++; }
    }
    printf("match=%d skipped(size)=%d\n", match, skipped);
    printf("--- per-layer diff%% (of matched bytes) ---\n");
    for (int L = 0; L < 128; L++) {
        if (!Lcnt[L]) continue;
        double pct = Lbytes[L] ? 100.0 * (double)Ldiff[L] / (double)Lbytes[L] : 0;
        printf("blk.%2d  tensors=%2u  bytes=%10llu  diff=%10llu  %5.2f%%\n",
            L, Lcnt[L],
            (unsigned long long)Lbytes[L], (unsigned long long)Ldiff[L], pct);
    }
    double gpct = Gbytes ? 100.0 * (double)Gdiff / (double)Gbytes : 0;
    printf("global  tensors=%2u  bytes=%10llu  diff=%10llu  %5.2f%%\n",
        Gcnt, (unsigned long long)Gbytes, (unsigned long long)Gdiff, gpct);
    gguf_close(&A); gguf_close(&B);
    return 0;
}
