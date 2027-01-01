/*
 * box_resolver.c — SHORTREF WP3 CPU file-backed resolver (experimental).
 *
 * Reads a registry sidecar + a descriptor + a byte store from disk, resolves
 * every descriptor box through the WP1 contract, then reads ONLY the located
 * byte ranges from the store (seek + read per box; the store is never loaded
 * whole) and verifies each range against the locator content_checksum
 * (CRC-64/ECMA-182, tess params). Encoded boxes (wavelet/timeline) return
 * their raw located bytes; decoding them is Engine work, out of WP3 scope.
 *
 * Usage:
 *   box_resolver <registry.srefreg> <store.bin> <descriptor.srefd> [loops]
 *
 * Output lines (machine-checkable):
 *   BOX <i> id=<box_id> status=<OK|EMPTY|NOT_FOUND|RANGE|CRC_MISMATCH|IO_ERROR|OUT_OF_STORE>
 *   ...
 *   LEDGER descriptor=<B> registry=<B> payload_touched=<B>
 *   TIMING resolve_only_us_per_box=<f> resolve_read_crc_us_per_box=<f> loops=<n>
 * Exit 0 iff no CRC_MISMATCH / IO_ERROR; misses (EMPTY/NOT_FOUND/RANGE) are data.
 */
#define _POSIX_C_SOURCE 200809L /* expose clock_gettime on mingw -std=c11 */
#include "shortref_contract.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static uint8_t *read_whole(const char *path, size_t *len_out) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    if (fseek(f, 0, SEEK_END) != 0) { fclose(f); return NULL; }
    long sz = ftell(f);
    if (sz < 0) { fclose(f); return NULL; }
    if (fseek(f, 0, SEEK_SET) != 0) { fclose(f); return NULL; }
    uint8_t *buf = (uint8_t *)malloc(sz > 0 ? (size_t)sz : 1);
    if (!buf) { fclose(f); return NULL; }
    if (sz > 0 && fread(buf, 1, (size_t)sz, f) != (size_t)sz) {
        free(buf); fclose(f); return NULL;
    }
    fclose(f);
    *len_out = (size_t)sz;
    return buf;
}

static int seek64(FILE *f, uint64_t off) {
#if defined(_WIN32)
    return _fseeki64(f, (int64_t)off, SEEK_SET);
#else
    return fseeko(f, (off_t)off, SEEK_SET);
#endif
}

static struct timespec now_ts(void) {
    struct timespec ts;
#if defined(CLOCK_MONOTONIC)
    clock_gettime(CLOCK_MONOTONIC, &ts);
#else
    timespec_get(&ts, TIME_UTC);
#endif
    return ts;
}

static double us_between(struct timespec a, struct timespec b) {
    return (double)(b.tv_sec - a.tv_sec) * 1e6 +
           (double)(b.tv_nsec - a.tv_nsec) / 1e3;
}

static uint64_t g_sink;

int main(int argc, char **argv) {
    if (argc < 4 || argc > 5) {
        fprintf(stderr, "usage: %s <registry> <store> <descriptor> [loops]\n", argv[0]);
        return 2;
    }
    int loops = argc == 5 ? atoi(argv[4]) : 200;
    if (loops < 1) loops = 1;

    size_t reg_len = 0, desc_len = 0;
    uint8_t *reg_buf = read_whole(argv[1], &reg_len);
    uint8_t *desc_buf = read_whole(argv[3], &desc_len);
    if (!reg_buf || !desc_buf) {
        fprintf(stderr, "error: cannot read registry/descriptor\n");
        free(reg_buf); free(desc_buf);
        return 2;
    }
    sref_reg_view rv;
    int rc = sref_reg_decode(reg_buf, reg_len, &rv);
    if (rc != SREF_OK) {
        fprintf(stderr, "error: registry decode rc=%d\n", rc);
        free(reg_buf); free(desc_buf);
        return 2;
    }
    sref_desc_view dv;
    rc = sref_desc_decode(desc_buf, desc_len, &dv);
    if (rc != SREF_OK) {
        fprintf(stderr, "error: descriptor decode rc=%d\n", rc);
        free(reg_buf); free(desc_buf);
        return 2;
    }

    FILE *store = fopen(argv[2], "rb");
    if (!store) {
        fprintf(stderr, "error: cannot open store\n");
        free(reg_buf); free(desc_buf);
        return 2;
    }
    uint64_t store_size = 0;
    {
#if defined(_WIN32)
        if (_fseeki64(store, 0, SEEK_END) == 0) {
            int64_t sz = _ftelli64(store);
            if (sz > 0) store_size = (uint64_t)sz;
        }
#else
        if (fseeko(store, 0, SEEK_END) == 0) {
            off_t sz = ftello(store);
            if (sz > 0) store_size = (uint64_t)sz;
        }
#endif
    }

    /* resolve-only timing (registry+descriptor already decoded in memory) */
    uint64_t resolve_work = 0;
    struct timespec t0, t1;
    t0 = now_ts();
    for (int it = 0; it < loops * 1000; ++it) {
        for (uint32_t i = 0; i < dv.box_count; ++i) {
            sref_locator x;
            if (sref_resolve_descriptor_box(&dv, &rv, i, &x) == SREF_OK)
                resolve_work += x.byte_offset + x.byte_length;
        }
    }
    t1 = now_ts();
    g_sink = resolve_work;
    double resolve_us = us_between(t0, t1) /
                        ((double)loops * 1000.0 * (double)dv.box_count);

    int hard_fail = 0;
    uint64_t payload_touched = 0;
    uint8_t *read_buf = NULL;
    size_t read_cap = 0;

    struct timespec r0, r1;
    r0 = now_ts();
    for (int it = 0; it < loops; ++it) {
        for (uint32_t i = 0; i < dv.box_count; ++i) {
            sref_locator x;
            int rrc = sref_resolve_descriptor_box(&dv, &rv, i, &x);
            if (it == 0) {
                uint32_t bid = 0;
                sref_desc_box(&dv, i, &bid);
                const char *st = "OK";
                if (rrc == SREF_E_EMPTY) st = "EMPTY";
                else if (rrc == SREF_E_NOT_FOUND) st = "NOT_FOUND";
                else if (rrc == SREF_E_RANGE) st = "RANGE";
                else if (rrc != SREF_OK) st = "RESOLVE_ERROR";
                printf("BOX %u id=%u status=%s", i, bid, st);
                if (rrc == SREF_OK)
                    printf(" offset=%llu length=%llu encoding=%u",
                           (unsigned long long)x.byte_offset,
                           (unsigned long long)x.byte_length, x.encoding);
                printf("\n");
            }
            if (rrc != SREF_OK) continue;
            /* encoded boxes: raw bytes returned, CRC still verified; decode is WP6+ */
            if (x.byte_offset > store_size ||
                x.byte_length > store_size - x.byte_offset) {
                if (it == 0) printf("BOX %u id=%u status=OUT_OF_STORE\n", i, x.box_id);
                hard_fail = 1;
                continue;
            }
            if ((size_t)x.byte_length > read_cap) {
                uint8_t *nb = (uint8_t *)realloc(read_buf, (size_t)x.byte_length);
                if (!nb) { hard_fail = 1; continue; }
                read_buf = nb;
                read_cap = (size_t)x.byte_length;
            }
            if (seek64(store, x.byte_offset) != 0 ||
                fread(read_buf, 1, (size_t)x.byte_length, store) != (size_t)x.byte_length) {
                if (it == 0) printf("BOX %u id=%u status=IO_ERROR\n", i, x.box_id);
                hard_fail = 1;
                continue;
            }
            uint64_t crc = sref_crc64(read_buf, (size_t)x.byte_length);
            if (it == 0) {
                payload_touched += x.byte_length;
                if (crc != x.content_checksum) {
                    printf("BOX %u id=%u status=CRC_MISMATCH\n", i, x.box_id);
                    hard_fail = 1;
                }
            } else if (crc != x.content_checksum) {
                hard_fail = 1;
            }
        }
    }
    r1 = now_ts();
    double readcrc_us = us_between(r0, r1) /
                        ((double)loops * (double)dv.box_count);

    printf("LEDGER descriptor=%zu registry=%zu payload_touched=%llu\n",
           desc_len, reg_len, (unsigned long long)payload_touched);
    printf("TIMING resolve_only_us_per_box=%.3f resolve_read_crc_us_per_box=%.3f loops=%d sink=%llu\n",
           resolve_us, readcrc_us, loops, (unsigned long long)g_sink);

    free(read_buf);
    fclose(store);
    free(reg_buf);
    free(desc_buf);
    return hard_fail ? 1 : 0;
}
