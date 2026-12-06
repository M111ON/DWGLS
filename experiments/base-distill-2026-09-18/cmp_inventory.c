// cmp_inventory.c — name-matched join of two GGUF tensor tables
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include "gguf_reader.h"

static int find_by_name(GgufReader *R, const char *name) {
    for (uint32_t i = 0; i < R->n_tensors; i++)
        if (strcmp(R->names[i], name) == 0) return (int)i;
    return -1;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s <a.gguf> <b.gguf>\n", argv[0]); return 1; }
    GgufReader A, B;
    if (gguf_open(argv[1], &A) != 0) { fprintf(stderr, "open A fail\n"); return 1; }
    if (gguf_open(argv[2], &B) != 0) { fprintf(stderr, "open B fail\n"); return 1; }
    printf("A=%s n=%u\nB=%s n=%u\n", argv[1], A.n_tensors, argv[2], B.n_tensors);

    int onlyA = 0, onlyB = 0, match = 0, type_diff = 0, shape_diff = 0, size_diff = 0;
    for (uint32_t i = 0; i < A.n_tensors; i++) {
        int j = find_by_name(&B, A.names[i]);
        if (j < 0) {
            if (onlyA < 10) printf("ONLY-A: %s t=%u sz=%u\n", A.names[i], A.dtypes[i], A.sizes[i]);
            onlyA++;
            continue;
        }
        match++;
        int ty = (A.dtypes[i] != B.dtypes[j]);
        int sh = 0;
        if (A.n_dims[i] != B.n_dims[j]) sh = 1;
        else for (int d = 0; d < A.n_dims[i]; d++)
            if (A.dims[(size_t)i*4+d] != B.dims[(size_t)j*4+d]) { sh = 1; break; }
        int sz = (A.sizes[i] != B.sizes[j]);
        type_diff += !!ty; shape_diff += !!sh; size_diff += !!sz;
        if ((ty || sh || sz) && (type_diff + shape_diff + size_diff) <= 20)
            printf("DIFF %s: A t=%u sz=%u | B t=%u sz=%u%s%s%s\n", A.names[i],
                A.dtypes[i], A.sizes[i], B.dtypes[j], B.sizes[j],
                ty?" TYPE":"", sh?" SHAPE":"", sz?" SIZE":"");
    }
    for (uint32_t j = 0; j < B.n_tensors; j++) {
        if (find_by_name(&A, B.names[j]) < 0) {
            if (onlyB < 10) printf("ONLY-B: %s t=%u sz=%u\n", B.names[j], B.dtypes[j], B.sizes[j]);
            onlyB++;
        }
    }
    printf("SUMMARY match=%d onlyA=%d onlyB=%d type_diff=%d shape_diff=%d size_diff=%d\n",
        match, onlyA, onlyB, type_diff, shape_diff, size_diff);
    gguf_close(&A); gguf_close(&B);
    return 0;
}
