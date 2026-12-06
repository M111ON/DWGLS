// cmp_fdelta.c — float-space delta per layer, name-matched join of two GGUFs.
// Dequant routines copied verbatim from llama.cpp ggml/src/ggml-quants.c
// (dequantize_row_q4_K, dequantize_row_q6_K, get_scale_min_k4) — reference oracle,
// NOT code under test. fp16 bits from tw_tensor_capture.h approach.
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>
#include "gguf_reader.h"

// ---- fp16 -> fp32 (same math as tw_tensor_capture.h _tw_half_to_float) ----
static float half_to_float(uint16_t h) {
    uint32_t sign = (h >> 15) & 1, exp = (h >> 10) & 0x1F, mant = h & 0x3FF;
    float r;
    if (exp == 0) { r = (float)mant * 5.960464477539063e-8f; return sign ? -r : r; }
    uint32_t f;
    if (exp == 0x1F) f = (sign << 31) | 0x7F800000 | (mant << 13);
    else f = (sign << 31) | ((exp + 112) << 23) | (mant << 13);
    memcpy(&r, &f, 4); return r;
}

// ---- ggml block layouts (QK_K=256) ----
typedef struct { uint16_t d, dmin; uint8_t scales[12]; uint8_t qs[128]; } bq4_K;   // 144B
typedef struct { uint8_t ql[128]; uint8_t qh[64]; int8_t scales[16]; uint16_t d; } bq6_K; // 210B

static inline void get_scale_min_k4(int j, const uint8_t * q, uint8_t * d, uint8_t * m) {
    if (j < 4) { *d = q[j] & 63; *m = q[j + 4] & 63; }
    else { *d = (q[j+4] & 0xF) | ((q[j-4] >> 6) << 4); *m = (q[j+4] >> 4) | ((q[j] >> 6) << 4); }
}

static void deq_q4_K(const bq4_K * x, float * y, int64_t k) {
    int64_t nb = k / 256;
    for (int64_t i = 0; i < nb; i++) {
        const uint8_t * q = x[i].qs;
        float d = half_to_float(x[i].d), mn = half_to_float(x[i].dmin);
        int is = 0; uint8_t sc, m;
        for (int j = 0; j < 256; j += 64) {
            get_scale_min_k4(is+0, x[i].scales, &sc, &m);
            float d1 = d*sc, m1 = mn*m;
            get_scale_min_k4(is+1, x[i].scales, &sc, &m);
            float d2 = d*sc, m2 = mn*m;
            for (int l = 0; l < 32; ++l) *y++ = d1*(q[l] & 0xF) - m1;
            for (int l = 0; l < 32; ++l) *y++ = d2*(q[l] >> 4) - m2;
            q += 32; is += 2;
        }
    }
}

static void deq_q6_K(const bq6_K * x, float * y, int64_t k) {
    int64_t nb = k / 256;
    for (int64_t i = 0; i < nb; i++) {
        float d = half_to_float(x[i].d);
        const uint8_t * ql = x[i].ql; const uint8_t * qh = x[i].qh;
        const int8_t * sc = x[i].scales;
        for (int n = 0; n < 256; n += 128) {
            for (int l = 0; l < 32; ++l) {
                int is = l/16;
                int8_t q1 = (int8_t)((ql[l+ 0] & 0xF) | (((qh[l] >> 0) & 3) << 4)) - 32;
                int8_t q2 = (int8_t)((ql[l+32] & 0xF) | (((qh[l] >> 2) & 3) << 4)) - 32;
                int8_t q3 = (int8_t)((ql[l+ 0] >> 4) | (((qh[l] >> 4) & 3) << 4)) - 32;
                int8_t q4 = (int8_t)((ql[l+32] >> 4) | (((qh[l] >> 6) & 3) << 4)) - 32;
                y[l+ 0] = d*sc[is+0]*q1; y[l+32] = d*sc[is+2]*q2;
                y[l+64] = d*sc[is+4]*q3; y[l+96] = d*sc[is+6]*q4;
            }
            y += 128; ql += 64; qh += 32; sc += 8;
        }
    }
}

static int find_by_name(GgufReader *R, const char *name) {
    for (uint32_t i = 0; i < R->n_tensors; i++)
        if (strcmp(R->names[i], name) == 0) return (int)i;
    return -1;
}
static int layer_of(const char *name) {
    if (strncmp(name, "blk.", 4) != 0) return -1;
    return atoi(name + 4);
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s <a.gguf> <b.gguf>\n", argv[0]); return 1; }
    GgufReader A, B;
    if (gguf_open(argv[1], &A) || gguf_open(argv[2], &B)) { fprintf(stderr, "open fail\n"); return 1; }

    // per-layer accumulators: sumAbs, sumSq, dot, normA, normB, elems
    double LA[128] = {0}, LS[128] = {0}, LD[128] = {0}, LNA[128] = {0}, LNB[128] = {0};
    uint64_t LE[128] = {0}; uint32_t LC[128] = {0};
    double GA=0, GS=0, GD=0, GNA=0, GNB=0; uint64_t GE=0; uint32_t GC=0;
    int nq4=0, nq6=0, nskip=0;

    for (uint32_t i = 0; i < A.n_tensors; i++) {
        int j = find_by_name(&B, A.names[i]);
        if (j < 0 || A.sizes[i] != B.sizes[j] || A.dtypes[i] != B.dtypes[j]) continue;
        uint32_t dt = A.dtypes[i], tsz = 0, blk = 256;
        if (dt == 12) { tsz = 144; nq4++; }
        else if (dt == 14) { tsz = 210; nq6++; }
        else { nskip++; continue; }
        uint64_t nblocks = A.sizes[i] / tsz;
        uint64_t ne = nblocks * blk;
        float *fa = malloc(ne*4), *fb = malloc(ne*4);
        if (!fa || !fb) { fprintf(stderr, "oom\n"); return 1; }
        const uint8_t *pa = A.base + A.data_offset + A.offsets[i];
        const uint8_t *pb = B.base + B.data_offset + B.offsets[j];
        if (dt == 12) { deq_q4_K((bq4_K*)pa, fa, ne); deq_q4_K((bq4_K*)pb, fb, ne); }
        else { deq_q6_K((bq6_K*)pa, fa, ne); deq_q6_K((bq6_K*)pb, fb, ne); }
        double sa=0, ss=0, dot=0, na=0, nb2=0;
        for (uint64_t k = 0; k < ne; k++) {
            double d = (double)fa[k] - (double)fb[k];
            sa += fabs(d); ss += d*d; dot += (double)fa[k]*(double)fb[k];
            na += (double)fa[k]*fa[k]; nb2 += (double)fb[k]*fb[k];
        }
        free(fa); free(fb);
        int L = layer_of(A.names[i]);
        if (L >= 0 && L < 128) { LA[L]+=sa; LS[L]+=ss; LD[L]+=dot; LNA[L]+=na; LNB[L]+=nb2; LE[L]+=ne; LC[L]++; }
        else { GA+=sa; GS+=ss; GD+=dot; GNA+=na; GNB+=nb2; GE+=ne; GC++; }
    }
    printf("compared Q4_K=%d Q6_K=%d skipped(dtype)=%d\n", nq4, nq6, nskip);
    printf("--- per-layer float delta ---\n");
    for (int L = 0; L < 128; L++) {
        if (!LC[L]) continue;
        double meanAbs = LA[L]/LE[L], rms = sqrt(LS[L]/LE[L]);
        double cos = (LNA[L] > 0 && LNB[L] > 0) ? LD[L]/sqrt(LNA[L]*LNB[L]) : 0;
        printf("blk.%2d  n=%2u  elems=%9llu  meanAbs=%.6f  rmsD=%.6f  cos=%.6f\n",
            L, LC[L], (unsigned long long)LE[L], meanAbs, rms, cos);
    }
    if (GC) {
        double meanAbs = GA/GE, rms = sqrt(GS/GE);
        double cos = (GNA > 0 && GNB > 0) ? GD/sqrt(GNA*GNB) : 0;
        printf("global  n=%2u  elems=%9llu  meanAbs=%.6f  rmsD=%.6f  cos=%.6f\n",
            GC, (unsigned long long)GE, meanAbs, rms, cos);
    }
    gguf_close(&A); gguf_close(&B);
    return 0;
}
