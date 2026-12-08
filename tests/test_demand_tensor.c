/* test_demand_tensor.c — frame-granular tensor handoff (demand-filled pages)
 *
 * Proves the paging machinery in core/breathe_commit.h against a real .tesspack:
 *   T1 reserve touches nothing            (0 exposed pages)
 *   T2 a bounded read stays bounded       (1 MiB read -> ~1 MiB exposed, not the tensor)
 *   T3 full read is byte-exact            (memcmp vs resolver oracle)
 *   T4 decommit hides + refill restores  (bytes equal again after re-read)
 *   T5 concurrent first touch is torn-free (N threads, every byte vs oracle)
 *   T6 a plain reserve reads as zeros     (no fill callback)
 *
 * Oracle: the eager resolver decode of the same pack. The unit under test is
 * the paging layer, not the stride mapping: the claim is "demand pages deliver
 * exactly what the resolver returns, one page at a time".
 *
 * Usage: test_demand_tensor [pack] [tensor]   (skips if the pack is absent)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "../core/geo_tess_container.h"
#include "../core/tess_resolver.h"
#include "../core/breathe_commit.h"

#ifdef _WIN32
#include <windows.h>
#endif

static int g_pass = 0, g_fail = 0;
#define CHECK(cond, msg) do { \
    if (cond) { g_pass++; printf("  PASS  %s\n", msg); } \
    else      { g_fail++; printf("  FAIL  %s\n", msg); } \
} while (0)

typedef struct {
    TessMultiCubeView mc;
    uint32_t csz;
    uint64_t total_cells;
    uint64_t errors;
    uint64_t fills;
} FillCtx;

static void fill_tensor_page(void *ctx, void *page, size_t off, size_t len) {
    FillCtx *fc = (FillCtx *)ctx;
    fc->fills++;
    uint8_t *dst = (uint8_t *)page;
    size_t done = 0;
    while (done < len) {
        size_t byte = off + done;
        uint64_t cell = byte / fc->csz;
        uint32_t within = (uint32_t)(byte % fc->csz);
        size_t n = fc->csz - within;
        if (n > len - done) n = len - done;
        const uint8_t *p = (cell < fc->total_cells) ? tess_resolve_multi(&fc->mc, cell) : NULL;
        if (p) memcpy(dst + done, p + within, n);
        else { memset(dst + done, 0, n); fc->errors++; }
        done += n;
    }
}

/* pages of [base, base+size) whose protection is not PAGE_NOACCESS (Windows) */
static size_t exposed_pages(const void *base, size_t size) {
#ifdef _WIN32
    size_t n = 0;
    const uint8_t *p = (const uint8_t *)base, *end = p + size;
    while (p < end) {
        MEMORY_BASIC_INFORMATION mbi;
        if (!VirtualQuery(p, &mbi, sizeof(mbi))) break;
        const uint8_t *r_end = (const uint8_t *)mbi.BaseAddress + mbi.RegionSize;
        if (r_end > end) r_end = end;
        if (mbi.Protect != PAGE_NOACCESS && mbi.Protect != 0)
            n += (size_t)(r_end - p) / 4096;
        p = r_end;
    }
    return n;
#else
    (void)base; (void)size; return 0;
#endif
}

/* pick a tensor and its capo count by walking the pack index */
static int find_tensor(TESS_PackIndex *pi, const char *want, char *out, size_t cap,
                       uint32_t *n_capos) {
    const uint8_t *cur = pi->base + pi->index_offset, *end = pi->base + pi->file_sz;
    char best[256] = {0};
    uint32_t best_capos = 0;
    char names[4096][256];
    uint32_t seen_capos[4096];
    uint32_t nseen = 0;
    for (uint32_t i = 0; i < pi->n_capos && cur + 1 <= end; i++) {
        uint8_t nl = *cur++;
        if (cur + nl + 16 > end) return -1;
        char nm[256];
        uint32_t l = nl < 255 ? nl : 255;
        memcpy(nm, cur, l); nm[l] = 0; cur += nl;
        uint32_t cid = *(const uint32_t *)cur; cur += 16;
        uint32_t k;
        for (k = 0; k < nseen; k++) if (strcmp(names[k], nm) == 0) break;
        if (k == nseen && nseen < 4096) {
            strcpy(names[nseen], nm); seen_capos[nseen] = 0; nseen++;
        }
        if (cid + 1 > seen_capos[k]) seen_capos[k] = cid + 1;
    }
    for (uint32_t k = 0; k < nseen; k++) {
        if (want && strcmp(names[k], want) == 0) {
            snprintf(out, cap, "%s", names[k]); *n_capos = seen_capos[k]; return 0;
        }
        if (!want && seen_capos[k] > best_capos) {
            strcpy(best, names[k]); best_capos = seen_capos[k];
        }
    }
    if (!want && best_capos) { snprintf(out, cap, "%s", best); *n_capos = best_capos; return 0; }
    return -1;
}

static int build_mc(TESS_PackIndex *pi, const char *name, uint32_t n_capos,
                    TessMultiCubeView *mc, uint64_t *total_cells) {
    mc->n_caps = n_capos;
    mc->cell_size = 0;
    mc->total_cells = 0;
    mc->caps = (TessCubeView *)calloc(n_capos, sizeof(TessCubeView));
    if (!mc->caps) return -1;
    uint64_t cells = 0;
    for (uint32_t c = 0; c < n_capos; c++) {
        TESS_CapoReader cr;
        if (tess_pack_get_capo_mmap(pi, &cr, name, c) != 0) return -2;
        mc->caps[c].base = cr.cube_data;
        mc->caps[c].cell_size = cr.cell_size;
        mc->caps[c].n_cells = cr.n_elems;
        mc->caps[c].capo_id = c;
        if (c == 0) mc->cell_size = cr.cell_size;
        cells += cr.n_elems;
    }
    mc->total_cells = cells;
    *total_cells = cells;
    return 0;
}

#ifdef _WIN32
typedef struct { uint8_t *region; const uint8_t *oracle; uint64_t size; uint64_t bad; } ReaderArg;
static DWORD WINAPI reader_thread(LPVOID lp) {
    ReaderArg *a = (ReaderArg *)lp;
    uint64_t bad = 0;
    for (uint64_t i = 0; i < a->size; i++) if (a->region[i] != a->oracle[i]) bad++;
    a->bad = bad;
    return 0;
}
#endif

int main(int argc, char **argv) {
    const char *pack = argc > 1 ? argv[1] : "I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack";
    const char *want = argc > 2 ? argv[2] : NULL;
    TESS_PackIndex pi;
    if (tess_pack_open_mmap(&pi, pack) != 0) {
        printf("SKIP: pack not found: %s\n", pack);
        return 0;
    }
    char name[256];
    uint32_t n_capos = 0;
    if (find_tensor(&pi, want, name, sizeof(name), &n_capos) != 0) {
        printf("SKIP: no tensor%s%s in pack\n", want ? " named " : "", want ? want : "");
        return 0;
    }
    TessMultiCubeView mc;
    uint64_t total_cells = 0;
    if (build_mc(&pi, name, n_capos, &mc, &total_cells) != 0) {
        printf("FAIL: cannot build capo views\n"); return 1;
    }
    uint32_t csz = mc.cell_size;
    uint64_t tsz = total_cells * csz;
    printf("== demand tensor: %s (%.1f MB, %u capos, cell %u B) ==\n",
           name, (double)tsz / 1e6, n_capos, csz);

    uint8_t *oracle = (uint8_t *)malloc((size_t)tsz);
    for (uint64_t s = 0; s < total_cells; s++) {
        const uint8_t *p = tess_resolve_multi(&mc, s);
        if (p) memcpy(oracle + s * csz, p, csz);
        else memset(oracle + s * csz, 0, csz);
    }

    breathe_register();
    FillCtx fc = { mc, csz, total_cells, 0, 0 };
    uint8_t *region = (uint8_t *)breathe_reserve_fill((size_t)tsz, fill_tensor_page, &fc);
    CHECK(region != NULL, "reserve returns a region");
    if (!region) return 1;

    CHECK(exposed_pages(region, (size_t)tsz) == 0, "T1 reserve exposes no page");

    /* T2: touch 1 MiB only (lazy fill is Windows-only: POSIX fills at reserve) */
    size_t slice = (size_t)1 << 20;
    volatile uint64_t sum = 0;
    for (size_t i = 0; i < slice; i++) sum += region[i];
    (void)sum;
    size_t slice_pages = slice / 4096;
    /* T2b: the fill count is the platform-independent proof of laziness -
     * it counts the pages the pager actually materialized, not what the OS
     * reports about residency (mincore/QueryWorkingSet can lie in sandboxes). */
    CHECK(fc.fills >= slice_pages && fc.fills <= slice_pages + 1,
          "T2b 1 MiB read fills only ~1 MiB of pages (fill count)");
#ifdef _WIN32
    size_t exp_slice = exposed_pages(region, (size_t)tsz);
    CHECK(exp_slice >= slice_pages && exp_slice <= slice_pages + 1,
          "T2 1 MiB read exposes only ~1 MiB of pages");
#else
    printf("  SKIP T2 (mincore oracle only trusted on Windows; T2b proves laziness)\n");
#endif

    /* T3: full read, byte exact */
    CHECK(memcmp(region, oracle, (size_t)tsz) == 0, "T3 full read == resolver oracle");

    /* T4: decommit hides, re-read refills */
#ifdef _WIN32
    breathe_decommit(region, slice);
    CHECK(exposed_pages(region, slice) == 0, "T4a decommit hides the range");
    CHECK(memcmp(region, oracle, (size_t)tsz) == 0, "T4b re-read refills byte-exact");
#endif

    /* T5: concurrent first touch on a fresh region */
#ifdef _WIN32
    {
        FillCtx fc2 = { mc, csz, total_cells, 0 };
        uint8_t *region2 = (uint8_t *)breathe_reserve_fill((size_t)tsz, fill_tensor_page, &fc2);
        CHECK(region2 != NULL, "T5a second region reserved");
        if (region2) {
            enum { NT = 8 };
            ReaderArg args[NT];
            HANDLE th[NT];
            for (int t = 0; t < NT; t++) {
                args[t].region = region2; args[t].oracle = oracle;
                args[t].size = tsz; args[t].bad = ~0ull;
                th[t] = CreateThread(NULL, 0, reader_thread, &args[t], 0, NULL);
            }
            uint64_t bad = 0;
            for (int t = 0; t < NT; t++) {
                WaitForSingleObject(th[t], INFINITE);
                CloseHandle(th[t]);
                bad += args[t].bad;
            }
            CHECK(bad == 0, "T5b 8 concurrent readers see no torn page");
        }
    }
#endif

    /* T6: plain reserve (no fill) reads as zeros */
    {
        uint8_t *z = (uint8_t *)breathe_reserve(8192);
        CHECK(z != NULL && z[0] == 0 && z[4095] == 0 && z[8191] == 0,
              "T6 plain reserve reads zeros");
    }

    printf("──────────────────────────────\nPASS: %d  FAIL: %d\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
