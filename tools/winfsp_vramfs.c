/* winfsp_vramfs.c ? WinFsp drive whose DATA lives in a spare GPU's VRAM.
 * Derived from winfsp_memfs.c (flat namespace, same mount opts), but file
 * bytes are stored in 1 MB chunks via saturn_assist raw-slot API (no eviction:
 * when VRAM is full writes fail with ENOSPC instead of dropping data).
 *
 * Env:  VRAMFS_DEV=<cuda index>   (REQUIRED ? pick the spare card)
 *       VRAMFS_MB=<payload MB>    (optional, 0/unset = free VRAM - 256MB)
 * Run:  winfsp_vramfs.exe Z: -o uid=-1,gid=-1,umask=0
 * Self-test (no mount):  winfsp_vramfs.exe --selftest
 */
#define FUSE_USE_VERSION 26
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include "fuse.h"
#include <windows.h>
#include "../core/saturn_assist.h"

#define MAXFILES 256
#define MAXNAME  256
#define CHUNK    ((size_t)1 << 20)

typedef struct {
    char     name[MAXNAME];
    int      used, isdir;
    size_t   size;
    int32_t *ch;          /* VRAM slot index per chunk */
    size_t   nch, capch;
} VFile;

static VFile    files[MAXFILES];
static SaAssist A;
static uint32_t *freel;
static uint32_t  nfree;
static CRITICAL_SECTION lk;

/* ---------- chunk allocator (free stack over raw slots) ---------- */
static int32_t chunk_alloc(void) {
    if (!nfree) return -1;
    uint32_t i = freel[--nfree];
    if (sa_slot_zero(&A, i, 0, CHUNK) != SA_OK) { freel[nfree++] = i; return -1; }
    return (int32_t)i;
}
static void chunk_free(int32_t i) { freel[nfree++] = (uint32_t)i; }

static int file_grow(VFile *f, size_t want) {          /* ensure nch >= want */
    if (want > f->capch) {
        size_t nc = f->capch ? f->capch * 2 : 16;
        while (nc < want) nc *= 2;
        int32_t *p = realloc(f->ch, nc * sizeof(int32_t));
        if (!p) return -ENOMEM;
        f->ch = p; f->capch = nc;
    }
    while (f->nch < want) {
        int32_t c = chunk_alloc();
        if (c < 0) return -ENOSPC;
        f->ch[f->nch++] = c;
    }
    return 0;
}
static void file_shrink(VFile *f, size_t newsize) {
    size_t keep = (newsize + CHUNK - 1) / CHUNK;
    while (f->nch > keep) chunk_free(f->ch[--f->nch]);
    if (newsize % CHUNK && f->nch)                      /* keep tail-zero invariant */
        sa_slot_zero(&A, (uint32_t)f->ch[f->nch - 1], newsize % CHUNK, CHUNK - newsize % CHUNK);
}
static void file_destroy(VFile *f) {
    while (f->nch) chunk_free(f->ch[--f->nch]);
    free(f->ch);
    memset(f, 0, sizeof *f);
}

static VFile *vf_find(const char *path) {
    if (strcmp(path, "/") == 0) return NULL;
    const char *n = path + 1;
    for (int i = 0; i < MAXFILES; i++)
        if (files[i].used && strcmp(files[i].name, n) == 0) return &files[i];
    return NULL;
}
static VFile *vf_create(const char *name) {
    for (int i = 0; i < MAXFILES; i++)
        if (!files[i].used) {
            memset(&files[i], 0, sizeof files[i]);
            strncpy(files[i].name, name, MAXNAME - 1);
            files[i].used = 1;
            return &files[i];
        }
    return NULL;
}

static int vf_read(VFile *f, char *buf, size_t size, size_t off) {
    if (off >= f->size) return 0;
    if (off + size > f->size) size = f->size - off;
    size_t done = 0;
    while (done < size) {
        size_t o = off + done, ci = o / CHUNK, co = o % CHUNK;
        size_t n = CHUNK - co; if (n > size - done) n = size - done;
        if (ci >= f->nch) return -EIO;
        if (sa_slot_read(&A, (uint32_t)f->ch[ci], co, buf + done, n) != SA_OK) return -EIO;
        done += n;
    }
    return (int)done;
}
static int vf_write(VFile *f, const char *buf, size_t size, size_t off) {
    size_t need = (off + size + CHUNK - 1) / CHUNK;
    file_grow(f, need);                                  /* partial OK: clamp below */
    size_t limit = f->nch * CHUNK;
    if (off >= limit) return size ? -ENOSPC : 0;
    if (off + size > limit) size = limit - off;
    size_t done = 0;
    while (done < size) {
        size_t o = off + done, ci = o / CHUNK, co = o % CHUNK;
        size_t n = CHUNK - co; if (n > size - done) n = size - done;
        if (sa_slot_write(&A, (uint32_t)f->ch[ci], co, buf + done, n) != SA_OK) return done ? (int)done : -EIO;
        done += n;
    }
    if (off + done > f->size) f->size = off + done;
    return (int)done;
}

/* ---------- FUSE ops (all under one lock; GPU path is single-caller) ---------- */
#define LOCK()   EnterCriticalSection(&lk)
#define UNLOCK() LeaveCriticalSection(&lk)

static int op_getattr(const char *path, struct fuse_stat *st) {
    memset(st, 0, sizeof *st);
    if (strcmp(path, "/") == 0) { st->st_mode = S_IFDIR | 0777; st->st_nlink = 2; return 0; }
    LOCK(); VFile *f = vf_find(path);
    if (!f) { UNLOCK(); return -ENOENT; }
    if (f->isdir) { st->st_mode = S_IFDIR | 0777; st->st_nlink = 2; }
    else { st->st_mode = S_IFREG | 0666; st->st_nlink = 1; st->st_size = f->size; }
    UNLOCK(); return 0;
}
static int op_readdir(const char *path, void *buf, fuse_fill_dir_t filler, fuse_off_t off, struct fuse_file_info *fi) {
    (void)path; (void)off; (void)fi;
    filler(buf, ".", NULL, 0); filler(buf, "..", NULL, 0);
    LOCK();
    for (int i = 0; i < MAXFILES; i++) if (files[i].used) filler(buf, files[i].name, NULL, 0);
    UNLOCK(); return 0;
}
static int op_open(const char *path, struct fuse_file_info *fi) {
    LOCK(); VFile *f = vf_find(path);
    if (!f) { UNLOCK(); return -ENOENT; }
    fi->fh = (unsigned long long)(size_t)f;
    UNLOCK(); return 0;
}
static int op_read(const char *path, char *buf, size_t size, fuse_off_t off, struct fuse_file_info *fi) {
    (void)path; VFile *f = (VFile *)(size_t)fi->fh;
    LOCK(); int r = f->used ? vf_read(f, buf, size, (size_t)off) : -EIO; UNLOCK(); return r;
}
static int op_write(const char *path, const char *buf, size_t size, fuse_off_t off, struct fuse_file_info *fi) {
    (void)path; VFile *f = (VFile *)(size_t)fi->fh;
    LOCK(); int r = f->used ? vf_write(f, buf, size, (size_t)off) : -EIO; UNLOCK(); return r;
}
static int op_create(const char *path, fuse_mode_t mode, struct fuse_file_info *fi) {
    (void)mode; LOCK();
    if (vf_find(path)) { UNLOCK(); return -EEXIST; }
    VFile *f = vf_create(path + 1);
    if (!f) { UNLOCK(); return -ENOSPC; }
    fi->fh = (unsigned long long)(size_t)f;
    UNLOCK(); return 0;
}
static int op_unlink(const char *path) {
    LOCK(); VFile *f = vf_find(path);
    if (!f) { UNLOCK(); return -ENOENT; }
    file_destroy(f); UNLOCK(); return 0;
}
static int op_truncate(const char *path, fuse_off_t size) {
    LOCK(); VFile *f = vf_find(path);
    if (!f) { UNLOCK(); return -ENOENT; }
    int r = 0;
    if ((size_t)size > f->size) { r = file_grow(f, ((size_t)size + CHUNK - 1) / CHUNK); if (!r) f->size = (size_t)size; }
    else { file_shrink(f, (size_t)size); f->size = (size_t)size; }
    UNLOCK(); return r;
}
static int op_rename(const char *from, const char *to) {
    LOCK(); VFile *f = vf_find(from);
    if (!f) { UNLOCK(); return -ENOENT; }
    VFile *d = vf_find(to);
    if (d && d != f) file_destroy(d);
    strncpy(f->name, to + 1, MAXNAME - 1);
    UNLOCK(); return 0;
}
static int op_statfs(const char *path, struct fuse_statvfs *s) {
    (void)path; memset(s, 0, sizeof *s);
    LOCK();
    s->f_bsize = s->f_frsize = CHUNK;
    s->f_blocks = A.n_slots; s->f_bfree = s->f_bavail = nfree;
    s->f_namemax = 255;
    UNLOCK(); return 0;
}
static int op_flush(const char *p, struct fuse_file_info *fi) { (void)p; (void)fi; return 0; }
static int op_fsync(const char *p, int d, struct fuse_file_info *fi) { (void)p; (void)d; (void)fi; return 0; }
static int op_mkdir(const char *p, fuse_mode_t m) { (void)p; (void)m; return 0; }   /* flat namespace, as memfs */
static int op_rmdir(const char *p) { (void)p; return 0; }
static int op_chmod(const char *p, fuse_mode_t m) { (void)p; (void)m; return 0; }
static int op_chown(const char *p, fuse_uid_t u, fuse_gid_t g) { (void)p; (void)u; (void)g; return 0; }
static int op_utimens(const char *p, const struct fuse_timespec t[2]) { (void)p; (void)t; return 0; }

static struct fuse_operations ops = {
    .getattr = op_getattr, .readdir = op_readdir, .open = op_open,
    .read = op_read, .write = op_write, .create = op_create,
    .unlink = op_unlink, .truncate = op_truncate, .rename = op_rename,
    .statfs = op_statfs, .flush = op_flush, .fsync = op_fsync,
    .mkdir = op_mkdir, .rmdir = op_rmdir, .chmod = op_chmod,
    .chown = op_chown, .utimens = op_utimens,
};

/* ---------- startup / self-test ---------- */
static int store_init(size_t mb) {
    const char *d = getenv("VRAMFS_DEV");
    if (!d) { fprintf(stderr, "set VRAMFS_DEV=<cuda index of the spare GPU>\n"); return -1; }
    int rc = sa_init(&A, atoi(d), mb << 20, CHUNK, 0);
    if (rc != SA_OK) { fprintf(stderr, "sa_init failed rc=%d\n", rc); return -1; }
    freel = malloc(A.n_slots * sizeof(uint32_t));
    if (!freel) return -1;
    for (uint32_t i = 0; i < A.n_slots; i++) freel[i] = A.n_slots - 1 - i;
    nfree = A.n_slots;
    InitializeCriticalSection(&lk);
    fprintf(stderr, "vramfs: GPU %d, %u x 1MB chunks (%u MB)\n", A.dev, A.n_slots, A.n_slots);
    return 0;
}

#define CK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)
static int selftest(void) {
    size_t N = 3 * CHUNK + CHUNK / 2, i;
    char *w = malloc(N), *r = malloc(N);
    for (i = 0; i < N; i++) w[i] = (char)(i * 31 + 7);
    uint32_t total = nfree;
    VFile *f = vf_create("t");
    CK(f);
    CK(vf_write(f, w, N, 0) == (int)N && f->size == N);
    CK(vf_read(f, r, N, 0) == (int)N && memcmp(w, r, N) == 0);
    CK(vf_write(f, w, 100, CHUNK - 50) == 100);                       /* straddles boundary */
    CK(vf_read(f, r, 100, CHUNK - 50) == 100 && memcmp(w, r, 100) == 0);
    file_shrink(f, CHUNK + CHUNK / 2); f->size = CHUNK + CHUNK / 2;   /* shrink */
    CK(nfree == total - 2);
    CK(file_grow(f, 3) == 0); f->size = 3 * CHUNK;                    /* extend: must read zeros */
    CK(vf_read(f, r, CHUNK, CHUNK + CHUNK / 2) == (int)CHUNK);
    for (i = 0; i < CHUNK; i++) CK(r[i] == 0);
    file_destroy(f);
    CK(nfree == total);
    /* fill to ENOSPC, then confirm nothing leaked */
    f = vf_create("full");
    char one = 1; size_t off = 0; int rc;
    while ((rc = vf_write(f, &one, 1, off)) == 1) off += CHUNK;
    CK(rc == -ENOSPC && nfree == 0);
    file_destroy(f);
    CK(nfree == total);
    free(w); free(r);
    printf("vramfs selftest: all passed (%u chunks)\n", total);
    return 0;
}

int main(int argc, char *argv[]) {
    const char *m = getenv("VRAMFS_MB");
    int st = (argc > 1 && strcmp(argv[1], "--selftest") == 0);
    if (store_init(st ? 64 : (m ? (size_t)atoi(m) : 0)) != 0) return 2;
    int rc = st ? selftest() : fuse_main(argc, argv, &ops, NULL);
    sa_free(&A);
    return rc;
}
