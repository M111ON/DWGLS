/* tools/rag_soa_search.c — RAG search using SoA + Breathing (Geometric Arrow).
 *
 * Demonstrates: coarse search on int_view (8-bit, cache-friendly) +
 *               focus read on dec_view (mmap, on-demand) for retrieval.
 *
 * Usage: rag_soa_search <int_bin> <dec_bin> <query_pattern> [top_k]
 *
 * Build: gcc -O2 -Wall -I core -o build/rag_soa_search tools/rag_soa_search.c -lm -lpsapi
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#include <psapi.h>
#include <stdint.h>
#include "geometric_arrow.h"

static double qpc_now(void) {
    LARGE_INTEGER f, t;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart / (double)f.QuadPart;
}
static double rss_mb(void) {
    PROCESS_MEMORY_COUNTERS pmc;
    if (GetProcessMemoryInfo(GetCurrentProcess(), &pmc, sizeof(pmc)))
        return (double)pmc.WorkingSetSize / (1024.0 * 1024.0);
    return 0.0;
}

int main(int argc, char **argv) {
    if (argc < 4) {
        printf("Usage: %s <int_bin> <dec_bin> <query_pattern> [top_k]\n", argv[0]);
        return 1;
    }
    uint8_t pattern = (uint8_t)atoi(argv[3]);
    int top_k = (argc >= 5) ? atoi(argv[4]) : 10;
    if (top_k < 1) top_k = 1;
    if (top_k > 1000) top_k = 1000;

    printf("=== RAG SoA Search (Geometric Arrow) ===\n");
    printf("  query pattern: %u, top_k: %d\n", pattern, top_k);

    /* Load int_view into RAM (coarse, 8-bit) */
    FILE *fi = fopen(argv[1], "rb");
    if (!fi) { printf("ERROR: cannot open %s\n", argv[1]); return 1; }
    size_t N = 20736;
    uint8_t *int_view = (uint8_t*)malloc(N);
    if (fread(int_view, 1, N, fi) != N) { printf("int read fail\n"); return 1; }
    fclose(fi);

    /* mmap dec_view (cold, on-demand) */
    HANDLE hFile = CreateFileA(argv[2], GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (hFile == INVALID_HANDLE_VALUE) { printf("ERROR: cannot open %s\n", argv[2]); return 1; }
    HANDLE hMap = CreateFileMapping(hFile, NULL, PAGE_READONLY, 0, 0, NULL);
    float *dec_mmap = (float*)MapViewOfFile(hMap, FILE_MAP_READ, 0, 0, 0);
    if (!dec_mmap) { printf("ERROR: mmap failed\n"); return 1; }

    double rss_before = rss_mb();
    printf("  int_view in RAM: %lu bytes (coarse)\n", (unsigned long)N);
    printf("  dec_view mmap: on-demand (cold)\n");
    printf("  RSS before search: %.1f MB\n", rss_before);

    /* Coarse search: scan int_view (RAM, cache-friendly) */
    double t0 = qpc_now();
    /* collect all matching indices */
    uint32_t *matches = (uint32_t*)malloc(N * sizeof(uint32_t));
    uint32_t nmatch = 0;
    for (uint32_t i = 0; i < (uint32_t)N; i++) {
        if (int_view[i] == pattern) {
            matches[nmatch++] = i;
        }
    }
    double t_coarse = qpc_now() - t0;

    /* Focus read: fetch dec_view for top_k matches (on-demand via mmap) */
    t0 = qpc_now();
    /* sort matches by dec value (descending) — simple selection for top_k */
    /* For POC: just read first top_k matches' dec values */
    uint32_t nread = (nmatch < (uint32_t)top_k) ? nmatch : (uint32_t)top_k;
    double *scores = (double*)malloc(nread * sizeof(double));
    for (uint32_t i = 0; i < nread; i++) {
        scores[i] = (double)dec_mmap[matches[i]];
    }
    double t_focus = qpc_now() - t0;

    double rss_after = rss_mb();

    /* Report */
    printf("\n=== RAG Search Results ===\n");
    printf("  coarse matches: %u / %lu (%.2f%%)\n", nmatch, (unsigned long)N, 100.0*nmatch/N);
    printf("  top_k returned: %u\n", nread);
    printf("  coarse search time: %.3f us\n", t_coarse*1e6);
    printf("  focus read time: %.3f us (%.4f us/read)\n",
           t_focus*1e6, nread ? t_focus*1e6/nread : 0);
    printf("  total search time: %.3f us\n", (t_coarse+t_focus)*1e6);
    printf("  RSS: %.1f MB (before) -> %.1f MB (after) = +%.1f MB\n",
           rss_before, rss_after, rss_after - rss_before);
    printf("  dec_view touched: %u blocks (%.2f%% of %.1f MB)\n",
           nread, 100.0*nread/N, (double)N*sizeof(float)/1e6);

    /* Top results */
    printf("\n  Top %u results (index, int_val, dec_val):\n", nread > 5 ? 5 : nread);
    for (uint32_t i = 0; i < (nread > 5 ? 5 : nread); i++) {
        printf("    idx=%u  int=%u  dec=%.6f\n",
               matches[i], int_view[matches[i]], scores[i]);
    }

    printf("\n  Breathing benefit: dec_view touched %.2f%% (not 100%%)\n", 100.0*nread/N);
    printf("  SoA benefit: coarse scan on 8-bit int_view (cache-friendly)\n");

    /* cleanup */
    UnmapViewOfFile(dec_mmap);
    CloseHandle(hMap);
    CloseHandle(hFile);
    free(int_view); free(matches); free(scores);
    return 0;
}