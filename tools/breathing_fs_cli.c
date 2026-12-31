/* breathing_fs_cli.c — Breathing FS CLI Tool
 * Phase 1: versioned image + mmap + RDH verify + MVCC
 * Commands: create/write/get/list/info/scale/home/chk/demo/mmap/verify/write-map
 *   (rename: read->get, vc->chk — avoid Windows/bash builtin conflicts) */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include "bfs_persist.h"
#include "../core/bfs_wangate.h" /* tantrix gate: seal after write, gated read */

static BWTape bwt_tape; /* sidecar chain for this process (sealed on write) */

/* gated read when this process sealed the file; plain read when the tape
 * never saw it in this process (tape is per-process until persisted) */
/* tape lives beside the image: "<img>.tape" (292B), saved on seal, loaded
 * before gated reads so verification survives process restarts */
static int cli_copy_file(const char *src, const char *dst) {
    FILE *in = fopen(src, "rb"); if (!in) return -1;
    FILE *out = fopen(dst, "wb"); if (!out) { fclose(in); return -1; }
    uint8_t buf[8192]; size_t n;
    int ok = 1;
    while ((n = fread(buf, 1, sizeof(buf), in)) > 0)
        if (fwrite(buf, 1, n, out) != n) { ok = 0; break; }
    fclose(in); fclose(out);
    return ok ? 0 : -1;
}

static void cli_tape_save_for(const char *img) {
    char p[1024]; snprintf(p, sizeof(p), "%s.tape", img);
    bwt_tape_save(&bwt_tape, p);
}
static void cli_tape_load_for(const char *img) {
    char p[1024]; snprintf(p, sizeof(p), "%s.tape", img);
    bwt_tape_load(&bwt_tape, p); /* missing tape: stays empty, plain fallback */
}

static int cli_gated_read(BreathingFS *fs, const char *name, int8_t *out,
                          uint32_t out_size, uint32_t *actual) {
    const BFSFileEntry *e = bwt_find(fs, name);
    if (e && e->n_blocks > 0 && bwt_tape.has[e->home_block])
        return bwt_read(fs, &bwt_tape, name, out, out_size, actual);
    return bfs_read(fs, name, out, out_size, actual);
}

int main(int argc, char **argv) {
    if (argc < 2) {
        printf("Breathing FS — create/write/get/list/info/scale/home/chk/demo/mmap/verify/write-map\n");
        printf("  Phase 1 storage: versioned image + mmap + RDH bijection + MVCC\n");
        return 1;
    }
    const char *cmd = argv[1];

    if (strcmp(cmd, "create") == 0) {
        const char *p = argc > 2 ? argv[2] : "bfs.img";
        BreathingFS *fs = (BreathingFS *)calloc(1, sizeof(BreathingFS));
        bfs_init(fs);
        int r = bfs_save_img(p, fs); free(fs);
        if (r == 0) printf("Created: %s (v%u, %u B, %u slots, %u blocks)\n",
                                   p, BFS_IMG_VERSION, BFS_IMG_MIN_SIZE, BFS_TOTAL_SLOTS, BFS_BLOCKS);
        else printf("Create error: %d\n", r);
        return r;
    }

    if (strcmp(cmd, "write") == 0 && argc >= 4) {
        BreathingFS *fs = (BreathingFS *)calloc(1, sizeof(BreathingFS));
        if (bfs_load_img(argv[2], fs) != 0) { free(fs); return -1; }
        FILE *f = fopen(argv[3], "rb");
        if (!f) { perror(argv[3]); free(fs); return -1; }
        fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
        int8_t *data = (int8_t *)malloc(sz); fread(data, 1, sz, f); fclose(f);
        const char *nm = strrchr(argv[3], '/');
        if (!nm) nm = strrchr(argv[3], '\\');
        if (nm) nm++; else nm = argv[3];
        int rc = bfs_write(fs, nm, data, (uint32_t)sz); free(data);
        if (rc == 0) { bwt_seal(fs, &bwt_tape, nm); cli_tape_save_for(argv[2]); bfs_save_img(argv[2], fs); printf("Wrote: %s (%ld bytes)\n", nm, sz); }
        else printf("Write error: %d\n", rc);
        free(fs); return rc;
    }

    if (strcmp(cmd, "write-map") == 0 && argc >= 4) {
        /* write-through via mmap — in-place, no re-serialize */
        BFSMmapFS mfs;
        if (bfs_mmap_open(argv[2], &mfs) != 0) { printf("open error\n"); return -1; }
        FILE *f = fopen(argv[3], "rb");
        if (!f) { perror(argv[3]); bfs_mmap_close(&mfs); return -1; }
        fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
        int8_t *data = (int8_t *)malloc(sz); fread(data, 1, sz, f); fclose(f);
        const char *nm = strrchr(argv[3], '/');
        if (!nm) nm = strrchr(argv[3], '\\');
        if (nm) nm++; else nm = argv[3];
        int rc = bfs_write(&mfs.fs, nm, data, (uint32_t)sz); free(data);
        if (rc == 0) {
            bwt_seal(&mfs.fs, &bwt_tape, nm); cli_tape_save_for(argv[2]);
            bfs_mmap_sync(&mfs);
            printf("Wrote (mmap): %s (%ld bytes)\n", nm, sz);
        } else printf("Write error: %d\n", rc);
        bfs_mmap_close(&mfs);
        return rc;
    }

    if (strcmp(cmd, "get") == 0 && argc >= 5) {
        BreathingFS *fs = (BreathingFS *)calloc(1, sizeof(BreathingFS));
        if (bfs_load_img(argv[2], fs) != 0) { free(fs); return -1; }
        /* size the buffer from the entry: one image holds a 20736B field,
         * a fixed 20736 cap silently truncated anything larger */
        const BFSFileEntry *fe = bwt_find(fs, argv[3]);
        uint32_t cap = fe ? fe->total_bytes : 20736u;
        int8_t *data = (int8_t *)calloc(1, cap ? cap : 1);
        uint32_t actual = 0;
        cli_tape_load_for(argv[2]);
        int rc = cli_gated_read(fs, argv[3], data, cap, &actual);
        if (rc == 0) {
            FILE *out = fopen(argv[4], "wb");
            if (!out || fwrite(data, 1, actual, out) != actual) { printf("Get error: -20 (write)\n"); rc = -20; }
            else printf("Got: %s -> %s (%u bytes)\n", argv[3], argv[4], actual);
            if (out) fclose(out);
        } else printf("Get error: %d\n", rc);
        free(data); free(fs); return rc;
    }

    if (strcmp(cmd, "list") == 0) {
        const char *p = argc > 2 ? argv[2] : "bfs.img";
        BreathingFS *fs = (BreathingFS *)calloc(1, sizeof(BreathingFS));
        if (bfs_load_img(p, fs) != 0) { free(fs); return -1; }
        bfs_print_dir(fs); free(fs); return 0;
    }

    if (strcmp(cmd, "info") == 0) {
        const char *p = argc > 2 ? argv[2] : "bfs.img";
        BreathingFS *fs = (BreathingFS *)calloc(1, sizeof(BreathingFS));
        if (bfs_load_img(p, fs) != 0) { free(fs); return -1; }
        seeker_print(&fs->seeker);
        bfs_delta_stats(fs);
        printf("Files: %u | Blocks: %u/%u | Image: %u B (v%u, packed)\n",
                       fs->n_files, fs->n_blocks_used, BFS_BLOCKS,
                       bfs_img_size_of(fs), BFS_IMG_VERSION);
        free(fs); return 0;
    }

    if (strcmp(cmd, "scale") == 0 && argc >= 4) {
        BreathingFS *fs = (BreathingFS *)calloc(1, sizeof(BreathingFS));
        if (bfs_load_img(argv[2], fs) != 0) { free(fs); return -1; }
        printf("Before: "); seeker_print(&fs->seeker);
        bfs_move_seeker(fs, atof(argv[3]));
        printf("After:  "); seeker_print(&fs->seeker);
        bfs_delta_stats(fs);
        bfs_save_img(argv[2], fs); free(fs); return 0;
    }

    if (strcmp(cmd, "home") == 0) {
        const char *p = argc > 2 ? argv[2] : "bfs.img";
        BreathingFS *fs = (BreathingFS *)calloc(1, sizeof(BreathingFS));
        if (bfs_load_img(p, fs) != 0) { free(fs); return -1; }
        printf("Before: "); seeker_print(&fs->seeker);
        bfs_go_home(fs);
        printf("After:  "); seeker_print(&fs->seeker);
        bfs_save_img(p, fs); free(fs); return 0;
    }

    if (strcmp(cmd, "chk") == 0 && argc >= 5) {
        BreathingFS *fs = (BreathingFS *)calloc(1, sizeof(BreathingFS));
        if (bfs_load_img(argv[2], fs) != 0) { free(fs); return -1; }
        FILE *f = fopen(argv[4], "rb");
        if (!f) { perror(argv[4]); free(fs); return -1; }
        fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
        int8_t *data = (int8_t *)malloc(sz); fread(data, 1, sz, f); fclose(f);
        uint32_t nbl = (uint32_t)((sz + BFS_SLOTS_BLOCK - 1) / BFS_SLOTS_BLOCK);
        int8_t *recon = (int8_t *)calloc(1, (size_t)nbl * BFS_SLOTS_BLOCK);
        uint32_t actual = 0;
        cli_tape_load_for(argv[2]);
        int rc = cli_gated_read(fs, argv[3], recon, (uint32_t)sz, &actual);
        int match = 0;
        if (rc == 0 && actual == (uint32_t)sz)
            match = (memcmp(data, recon, (size_t)sz) == 0);
        free(recon); free(data); free(fs);
        printf("%s: %s\n", argv[3], match ? "LOSSLESS" : "FAIL");
        return match ? 0 : 1;
    }

    /* snap/roll (2026-12-31): rollback needs a persistent copy OUTSIDE the
     * working image. snap = copy img+tape to .snap siblings; roll = copy
     * back, then verify every sealed file through the tantrix gate. */
    if (strcmp(cmd, "snap") == 0 && argc >= 3) {
        char dst[1024];
        snprintf(dst, sizeof(dst), "%s.snap", argv[2]);
        if (cli_copy_file(argv[2], dst) != 0) { printf("snap copy failed\n"); return -1; }
        char tp[1024], td[1024];
        snprintf(tp, sizeof(tp), "%s.tape", argv[2]);
        snprintf(td, sizeof(td), "%s.tape.snap", argv[2]);
        cli_copy_file(tp, td); /* tape may not exist yet: snapshot of image only */
        printf("SNAP: %s -> %s\n", argv[2], dst);
        return 0;
    }
    if (strcmp(cmd, "roll") == 0 && argc >= 3) {
        char src[1024];
        snprintf(src, sizeof(src), "%s.snap", argv[2]);
        if (cli_copy_file(src, argv[2]) != 0) { printf("roll: no snapshot %s\n", src); return -1; }
        char tp[1024], ts[1024];
        snprintf(tp, sizeof(tp), "%s.tape", argv[2]);
        snprintf(ts, sizeof(ts), "%s.tape.snap", argv[2]);
        cli_copy_file(ts, tp);
        BreathingFS *fs = (BreathingFS *)calloc(1, sizeof(BreathingFS));
        if (bfs_load_img(argv[2], fs) != 0) { free(fs); printf("roll load failed\n"); return -1; }
        cli_tape_load_for(argv[2]);
        int checked = 0, bad = 0;
        for (uint32_t i = 0; i < fs->n_files; i++) {
            if (!fs->files[i].valid || fs->files[i].n_blocks == 0) continue;
            if (!bwt_tape.has[fs->files[i].home_block]) continue;
            checked++;
            if (bwt_verify(fs, &bwt_tape, fs->files[i].name) != 0) bad++;
        }
        printf("ROLL: %s restored, sealed files checked=%d bad=%d\n", argv[2], checked, bad);
        free(fs);
        return bad ? 1 : 0;
    }

    if (strcmp(cmd, "mmap") == 0) {
        const char *p = argc > 2 ? argv[2] : "bfs.img";
        BFSMmapFS mfs;
        int rc = bfs_mmap_open(p, &mfs);
        if (rc != 0) { printf("mmap open error: %d\n", rc); return rc; }
        printf("Mapped: %s (%u B) — zero-copy ready\n", p, (unsigned)mfs.map_size);
        printf("  files=%u blocks=%u scale=%.4f pos=%u home=%u\n",
               mfs.fs.n_files, mfs.fs.n_blocks_used,
               mfs.fs.seeker.scale, mfs.fs.seeker.current_pos, mfs.fs.seeker.home_pos);
        int v = bfs_rdh_verify_all(&mfs);
        printf("  RDH verify: %d blocks bijection-verified\n", v);
        bfs_mmap_close(&mfs);
        return v < 0 ? 1 : 0;
    }

    if (strcmp(cmd, "verify") == 0) {
        const char *p = argc > 2 ? argv[2] : "bfs.img";
        BFSMmapFS mfs;
        int rc = bfs_mmap_open(p, &mfs);
        if (rc != 0) { printf("verify error: %d (CRC/magic check failed)\n", rc); return rc; }
        int v = bfs_rdh_verify_all(&mfs);
        printf("%s: %s (%d blocks)\n", p, v >= 0 ? "INTEGRITY-OK" : "CORRUPT", v);
        bfs_mmap_close(&mfs);
        return v < 0 ? 1 : 0;
    }

    if (strcmp(cmd, "demo") == 0) {
        printf("=== Breathing FS Demo ===\n\n");
        BreathingFS *fs = (BreathingFS *)calloc(1, sizeof(BreathingFS));
        bfs_init(fs);
        int8_t d1[144], d2[288], d3[144];
        memset(d1, 0, sizeof(d1)); d1[50] = 42;
        for (int i = 0; i < 288; i++) d2[i] = (int8_t)(i % 7);
        srand(42);
        for (int i = 0; i < 144; i++) d3[i] = (int8_t)(rand() % 256 - 128);
        bfs_write(fs, "sparse.bin", d1, 144);
        fs->seeker.current_pos = 500; fs->seeker.home_pos = 500;
        bfs_write(fs, "repeated.bin", d2, 288);
        fs->seeker.current_pos = 1200; fs->seeker.home_pos = 1200;
        bfs_write(fs, "random.bin", d3, 144);
        bfs_print_dir(fs);
        printf("\nBreathing cycle:\n");
        double sc[] = {0.5, 0.25, 0.1, 0.5, 1.0};
        for (int i = 0; i < 5; i++) {
            bfs_move_seeker(fs, sc[i]);
            printf("  scale=%.2f delta=[%d,%d,%d] %s\n", fs->seeker.scale,
                   fs->block_meta[0].delta, fs->block_meta[1].delta, fs->block_meta[3].delta,
                   fs->seeker.is_hyperbolic ? "HYPERBOLIC" : "");
        }
        bfs_go_home(fs);
        printf("\nVerify:\n");
        printf("  sparse:   %s\n", bfs_verify_file(fs, "sparse.bin", d1, 144) == 0 ? "LOSSLESS" : "FAIL");
        printf("  repeated: %s\n", bfs_verify_file(fs, "repeated.bin", d2, 288) == 0 ? "LOSSLESS" : "FAIL");
        printf("  random:   %s\n", bfs_verify_file(fs, "random.bin", d3, 144) == 0 ? "LOSSLESS" : "FAIL");
        uint32_t enc = 0;
        for (uint32_t b = 0; b < BFS_BLOCKS; b++)
            if (fs->block_owner[b] != 0xFFFFFFFF) enc += fs->block_encoded_size[b];
        printf("\nRatio: %u/%u = %.4f\n", enc, fs->total_bytes, (float)enc / (float)fs->total_bytes);
        free(fs); return 0;
    }

    printf("Unknown: %s\n", cmd);
    return 1;
}