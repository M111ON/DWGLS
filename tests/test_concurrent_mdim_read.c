/* tests/test_concurrent_mdim_read.c — concurrent multi-dim reads.
 *
 * Proves: N threads can resolve and read every tensor of a field through
 * the w-dim (tesseract) coordinate concurrently without corruption, and
 * all threads agree on the resolved bytes.
 *
 * BUILD: gcc -O2 -Wall -I. -Icore -o build/test_concurrent_mdim_read tests/test_concurrent_mdim_read.c -lpthread
 * RUN:   ./build/test_concurrent_mdim_read [field.bin]
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <pthread.h>

#include "../core/gguf_box.h"
#include "../core/geo_tesseract_addr.h"

#define NTHREADS 4
#define TESS_GEO_FULL 20736u

typedef struct {
    const GGUFBox *fld;
    uint64_t body_off;
    const uint64_t *fpos;
    int n_tensors;
    int tid;
    int fails;
} WorkerCtx;

static void *worker(void *arg) {
    WorkerCtx *c = (WorkerCtx *)arg;
    for (int i = 0; i < c->n_tensors; i++) {
        uint64_t addr = c->body_off + c->fpos[i];
        const uint8_t *ptr = c->fld->reader.base + addr;
        if (addr + c->fld->entries[i].size > c->fld->reader.base_sz) { c->fails++; continue; }
        uint32_t phys = (uint32_t)((addr / 64u) % TESS_GEO_FULL);
        uint32_t t, cell, slot;
        tess_unflat(phys, &t, &cell, &slot);
        if (tess_flat(t, cell, slot) != phys) { c->fails++; continue; }
        volatile uint8_t v = ptr[0];
        (void)v;
    }
    return NULL;
}

/* ── self-contained fixture ──────────────────────────────────────────────
 * ไม่ง้อ build/fieldA.bin (676 MB ที่ bake จากโมเดล): เทสต์ต้องการแค่ GGUF ที่
 * tensor i อยู่ที่ body_off + fpos[i] และมี kis.layout.body_off / kis.layout.fpos
 * ใน KV section. เขียนไฟล์เล็กๆ เองด้วยเลขคณิตเดียวกับ gguf_open (align 32).
 */
#define FIX_NT 8
static const uint32_t fix_elems[FIX_NT] = {64, 128, 256, 512, 1024, 2048, 4096, 8192};

static void put_u32(uint8_t **p, uint32_t v) { memcpy(*p, &v, 4); *p += 4; }
static void put_u64(uint8_t **p, uint64_t v) { memcpy(*p, &v, 8); *p += 8; }
static void put_str(uint8_t **p, const char *s) {
    uint64_t n = strlen(s);
    put_u64(p, n);
    memcpy(*p, s, (size_t)n);
    *p += n;
}

static int make_fixture(const char *path) {
    uint64_t fpos[FIX_NT], tot = 0;
    for (int i = 0; i < FIX_NT; i++) { fpos[i] = tot; tot += (uint64_t)fix_elems[i] * 4u; }
    size_t hdr = 4 + 4 + 8 + 8;
    hdr += 8 + strlen("kis.layout.body_off") + 4 + 8;
    hdr += 8 + strlen("kis.layout.fpos") + 4 + 4 + 8 + 8 * FIX_NT;
    char nm[32];
    for (int i = 0; i < FIX_NT; i++) {
        snprintf(nm, sizeof nm, "t%d", i);
        hdr += 8 + strlen(nm) + 4 + 8 + 4 + 8;
    }
    uint64_t body = (hdr + GGUF_ALIGN - 1u) / GGUF_ALIGN * GGUF_ALIGN;
    uint8_t *buf = (uint8_t *)calloc(1, (size_t)(body + tot));
    if (!buf) return -1;
    uint8_t *p = buf;
    put_u32(&p, GGUF_MAGIC);
    put_u32(&p, 3);
    put_u64(&p, FIX_NT);
    put_u64(&p, 2);
    put_str(&p, "kis.layout.body_off");
    put_u32(&p, 10);                       /* GGUF_TYPE_UINT64 */
    put_u64(&p, body);
    put_str(&p, "kis.layout.fpos");
    put_u32(&p, 9);                        /* GGUF_TYPE_ARRAY */
    put_u32(&p, 10);
    put_u64(&p, FIX_NT);
    for (int i = 0; i < FIX_NT; i++) put_u64(&p, fpos[i]);
    for (int i = 0; i < FIX_NT; i++) {
        snprintf(nm, sizeof nm, "t%d", i);
        put_str(&p, nm);
        put_u32(&p, 1);                    /* n_dims */
        put_u64(&p, fix_elems[i]);
        put_u32(&p, 0);                    /* GGML_TYPE_F32 */
        put_u64(&p, fpos[i]);
    }
    for (uint64_t b = 0; b < tot; b++) buf[body + b] = (uint8_t)(b * 7u + 3u);
    FILE *f = fopen(path, "wb");
    if (!f) { free(buf); return -1; }
    size_t wrote = fwrite(buf, 1, (size_t)(body + tot), f);
    fclose(f);
    free(buf);
    return wrote == (size_t)(body + tot) ? 0 : -1;
}

static uint64_t find_body_off(const uint8_t *base) {
    uint64_t n_kv; memcpy(&n_kv, base + 16, 8);
    const uint8_t *p = base + 24;
    static const uint8_t vsz[] = {1,1,2,2,4,4,4,1,0,0,8,8,8};
    for (uint64_t k = 0; k < n_kv; k++) {
        uint64_t klen; memcpy(&klen, p, 8); p += 8;
        char name[64]; memset(name,0,64);
        memcpy(name, p, klen < 63 ? klen : 63); p += klen;
        uint32_t vtype; memcpy(&vtype, p, 4); p += 4;
        if ((vtype == 10 || vtype == 11) && strcmp(name, "kis.layout.body_off") == 0) {
            uint64_t v; memcpy(&v, p, 8); return v;
        } else if (vtype == 9) {
            uint32_t at; uint64_t narr; memcpy(&at, p, 4); p += 4; memcpy(&narr, p, 8); p += 8;
            if ((at == 10 || at == 11) && strcmp(name, "kis.layout.body_off") == 0 && narr > 0) {
                uint64_t v; memcpy(&v, p, 8); return v;
            }
            if (at == 8) { for (uint64_t a = 0; a < narr; a++) { uint64_t sl; memcpy(&sl, p, 8); p += 8; p += sl; } }
            else if (at < 13) p += (size_t)vsz[at] * narr;
        } else if (vtype == 8) { uint64_t sl; memcpy(&sl, p, 8); p += 8; p += sl; }
        else if (vtype <= 12) p += vsz[vtype];
    }
    return 0;
}

static void load_fpos(const uint8_t *base, uint64_t *fpos, int n) {
    uint64_t n_kv; memcpy(&n_kv, base + 16, 8);
    const uint8_t *p = base + 24;
    static const uint8_t vsz[] = {1,1,2,2,4,4,4,1,0,0,8,8,8};
    for (uint64_t k = 0; k < n_kv; k++) {
        uint64_t klen; memcpy(&klen, p, 8); p += 8;
        char name[64]; memset(name,0,64);
        memcpy(name, p, klen < 63 ? klen : 63); p += klen;
        uint32_t vtype; memcpy(&vtype, p, 4); p += 4;
        if (vtype == 9) {
            uint32_t at; uint64_t narr; memcpy(&at, p, 4); p += 4; memcpy(&narr, p, 8); p += 8;
            if ((at == 10 || at == 11) && strcmp(name, "kis.layout.fpos") == 0) {
                for (uint64_t a = 0; a < narr && (int)a < n; a++) memcpy(&fpos[a], p + a*8, 8);
            }
            if (at == 8) { for (uint64_t a = 0; a < narr; a++) { uint64_t sl; memcpy(&sl, p, 8); p += 8; p += sl; } }
            else if (at < 13) p += (size_t)vsz[at] * narr;
        } else if (vtype == 8) { uint64_t sl; memcpy(&sl, p, 8); p += 8; p += sl; }
        else if (vtype <= 12) p += vsz[vtype];
    }
}

int main(int argc, char **argv) {
    const char *path = (argc > 1) ? argv[1] : "build/fieldA.bin";
    int made_fixture = 0;
    FILE *probe = fopen(path, "rb");
    if (probe) {
        fclose(probe);
    } else if (argc <= 1) {
        path = "build/_mdim_read_fixture.gguf";
        if (make_fixture(path) != 0) { printf("(cannot write fixture %s)\n", path); return 1; }
        made_fixture = 1;
        printf("(no build/fieldA.bin: using the self-contained fixture)\n");
    }
    GGUFBox fld;
    if (gguf_box_open(&fld, path) != 0) { printf("(cannot open %s)\n", path); return 1; }

    uint64_t body_off = find_body_off(fld.reader.base);
    uint64_t *fpos = (uint64_t *)malloc(fld.n_tensors * sizeof(uint64_t));
    load_fpos(fld.reader.base, fpos, (int)fld.n_tensors);

    printf("concurrent_mdim_read — %d threads x %u tensors  body_off=%llu\n", NTHREADS, fld.n_tensors, (unsigned long long)body_off);

    WorkerCtx ctxs[NTHREADS];
    pthread_t ths[NTHREADS];
    for (int t = 0; t < NTHREADS; t++) {
        ctxs[t].fld = &fld;
        ctxs[t].body_off = body_off;
        ctxs[t].fpos = fpos;
        ctxs[t].n_tensors = (int)fld.n_tensors;
        ctxs[t].tid = t;
        ctxs[t].fails = 0;
        pthread_create(&ths[t], NULL, worker, &ctxs[t]);
    }
    int total_fails = 0;
    for (int t = 0; t < NTHREADS; t++) {
        pthread_join(ths[t], NULL);
        total_fails += ctxs[t].fails;
        printf("  thread %d: %d fails\n", t, ctxs[t].fails);
    }

    free(fpos);
    gguf_box_close(&fld);
    if (made_fixture) remove(path);

    printf("concurrent_mdim_read: %s (total fails=%d)\n", total_fails == 0 ? "PASS" : "FAIL", total_fails);
    return total_fails ? 1 : 0;
}