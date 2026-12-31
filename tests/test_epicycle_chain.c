/* test_epicycle_chain.c — proof for core/geo_epicycle_chain.h.
 * BUILD: gcc -O2 -Icore -I. tests/test_epicycle_chain.c -o build/test_epicycle_chain -lm
 * Optional arg: path to fingerprints.seed16 (default D:/tools/ann/seed-engine/fingerprints.seed16)
 *
 * T1 nibble rings (4 x 16ph) on all 65536 codes: exact.
 * T2 seed rings (256/4/64) on real seed16 file: exact; peel token ring alone: exact.
 * T3 container leg: waveform stream stride-37 scatter/gather (geo_jump math).
 * T4 noise: nibble rings tolerate +-1024 (6.25% of ring amp) at 100%.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "geo_epicycle_chain.h"

static int g_fail = 0;
static void check(const char *name, int ok, const char *extra)
{
    printf("[%s] %s %s\n", ok ? "PASS" : "FAIL", name, extra ? extra : "");
    if (!ok) g_fail++;
}

int main(int argc, char **argv)
{
    /* T1: all 65536 codes, nibble rings */
    {
        uint32_t N = 65536;
        uint32_t *fields = malloc((size_t)N * 4 * 4);
        int32_t *wave = malloc((size_t)N * EC_L * 2 * 4);
        uint32_t *out = malloc((size_t)N * 4);
        EcRing rings[4] = {{1,16},{2,16},{3,16},{4,16}};
        for (uint32_t c = 0; c < N; c++)
            for (int j = 0; j < 4; j++) fields[c * 4 + j] = (c >> (4 * j)) & 15;
        ec_encode_chain(fields, rings, 4, N, wave);
        uint32_t bad = 0; float mar = 0.5f;
        for (int j = 0; j < 4; j++) {
            float m = 0; ec_decode_ring(wave, rings[j], N, out, &m);
            if (m < mar) mar = m;
            for (uint32_t c = 0; c < N; c++) if (out[c] != fields[c * 4 + j]) bad++;
        }
        char buf[64]; snprintf(buf, sizeof buf, "bad=%u margin=%.3f", bad, mar);
        check("T1 nibble rings 65536 codes", bad == 0, buf);

        /* T4: noise on nibble rings (deterministic LCG noise) */
        uint32_t st = 12345;
        for (size_t i = 0; i < (size_t)N * EC_L * 2; i++) {
            st = st * 1664525u + 1013904223u;
            wave[i] += (int32_t)((st >> 8) % 2049u) - 1024;
        }
        uint32_t badn = 0;
        for (int j = 0; j < 4; j++) {
            ec_decode_ring(wave, rings[j], N, out, NULL);
            for (uint32_t c = 0; c < N; c++) if (out[c] != fields[c * 4 + j]) badn++;
        }
        snprintf(buf, sizeof buf, "bad=%u/262144 fields", badn);
        check("T4 nibble rings noise +-1024", badn == 0, buf);
        free(fields); free(wave); free(out);
    }

    /* T2/T3: real seed16 file */
    {
        const char *path = argc > 1 ? argv[1] : "D:/tools/ann/seed-engine/fingerprints.seed16";
        FILE *f = fopen(path, "rb");
        if (!f) { check("T2 seed16 file open", 0, path); return g_fail ? 1 : 0; }
        fseek(f, 0, SEEK_END); long bytes = ftell(f); fseek(f, 0, SEEK_SET);
        uint32_t N = (uint32_t)(bytes / 2);
        uint16_t *codes = malloc(bytes);
        if (fread(codes, 2, N, f) != N) { fclose(f); check("T2 read", 0, ""); return 1; }
        fclose(f);

        EcRing rings[3] = {{1,256},{2,4},{3,64}};
        uint32_t *fields = malloc((size_t)N * 3 * 4);
        int32_t *wave = malloc((size_t)N * EC_L * 2 * 4);
        uint32_t *out = malloc((size_t)N * 4);
        uint32_t *out2 = malloc((size_t)N * 4);
        for (uint32_t c = 0; c < N; c++) {
            fields[c * 3 + 0] = codes[c] & 255;
            fields[c * 3 + 1] = (codes[c] >> 8) & 3;
            fields[c * 3 + 2] = (codes[c] >> 10) & 63;
        }
        ec_encode_chain(fields, rings, 3, N, wave);
        uint32_t bad = 0; float mar = 0.5f;
        for (int j = 0; j < 3; j++) {
            float m = 0; ec_decode_ring(wave, rings[j], N, out, &m);
            if (m < mar) mar = m;
            for (uint32_t c = 0; c < N; c++) if (out[c] != fields[c * 3 + j]) bad++;
        }
        char buf[80]; snprintf(buf, sizeof buf, "bad=%u margin=%.3f n=%u", bad, mar, N);
        check("T2 seed16 rings on real file", bad == 0, buf);

        /* peel token ring (ring index 2) alone */
        ec_decode_ring(wave, rings[2], N, out, NULL);
        uint32_t badp = 0;
        for (uint32_t c = 0; c < N; c++) if (out[c] != fields[c * 3 + 2]) badp++;
        check("T2 peel token ring alone", badp == 0, "");

        /* T3: container leg — stride-37 scatter/gather of waveform stream */
        {
            size_t total = (size_t)N * EC_L * 2;
            int32_t *stream = wave, *rec = malloc(total * 4), *field = malloc(20736 * 4);
            const uint32_t FIELDN = 20736, STRIDE = 37, INV = 16813;
            for (size_t base = 0; base < total; base += FIELDN) {
                size_t n = total - base < FIELDN ? total - base : FIELDN;
                memset(field, 0, FIELDN * 4);
                for (size_t i = 0; i < n; i++) field[(i * STRIDE) % FIELDN] = stream[base + i];
                for (size_t i = 0; i < n; i++) rec[base + i] = field[(i * STRIDE) % FIELDN];
                if (n == FIELDN) { /* inverse rebuild: cell -> weight idx = cell*16813 */
                    int32_t *rb = malloc(FIELDN * 4);
                    for (uint32_t cell = 0; cell < FIELDN; cell++)
                        rb[(cell * INV) % FIELDN] = field[cell];
                    if (memcmp(rb, stream + base, FIELDN * 4) != 0) badp++;
                    free(rb);
                }
            }
            check("T3 container stride-37 roundtrip", memcmp(rec, stream, total * 4) == 0 && badp == 0, "");
            /* decode from recovered stream */
            uint32_t bad3 = 0;
            for (int j = 0; j < 3; j++) {
                ec_decode_ring(rec, rings[j], N, out2, NULL);
                for (uint32_t c = 0; c < N; c++) if (out2[c] != fields[c * 3 + j]) bad3++;
            }
            check("T3 decode from container stream", bad3 == 0, "");
            free(rec); free(field);
        }
        free(codes); free(fields); free(wave); free(out); free(out2);
    }

    printf("OVERALL: %s (%d failed)\n", g_fail ? "SOME FAIL" : "ALL PASS", g_fail);
    return g_fail ? 1 : 0;
}
