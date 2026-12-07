/*
 * breathe_commit.h — Bottom-up lazy commit for reserved memory
 * ═══════════════════════════════════════════════════════════════════════════
 * Windows: a pagefile-backed section is mapped twice per region:
 *          - main view  : handed to the caller, starts PAGE_NOACCESS
 *          - scratch view: writable, used to fill a page before it is exposed
 *          First touch raises an AV; the VEH fills the page through the
 *          scratch view, then flips the main view's page to PAGE_READWRITE.
 *          Other threads touching the same page spin until the flip, so no
 *          reader can ever observe a half-filled page.
 *          Decommit re-hides a range (NOACCESS + discard).
 * Linux:   mmap anonymous is already demand-paged (commit on first touch,
 *          zero-filled by kernel). No fault hook without userfaultfd, so
 *          breathe_reserve_fill fills eagerly there. Decommit = madvise.
 *
 * Usage:
 *   breathe_register();            // once at process start (no-op on Linux)
 *   void *p = breathe_reserve(sz); // reserve-only, no commit
 *   ... use p; pages commit on first touch ...
 *   void *q = breathe_reserve_fill(sz, fill, ctx); // fill on first touch
 *   breathe_decommit(slice, size);  // release slices (refill on next touch)
 *   breathe_release(p);            // at shutdown (optional)
 *   breathe_unregister();           // at process exit (no-op on Linux)
 */
#ifndef BREATHE_COMMIT_H
#define BREATHE_COMMIT_H

#include <stdlib.h>
#include <string.h>

/* fill(ctx, page, page_off, page_len) writes the whole page. */
typedef void (*BreatheFillFn)(void *ctx, void *page, size_t page_off, size_t page_len);

#ifdef _WIN32
#include <windows.h>

#define BREATHE_MAX_REGIONS 4096
#define BREATHE_PAGE 4096u
typedef struct {
    void  *base;        /* main view (caller pointer), PAGE_NOACCESS until filled */
    void  *scratch;     /* second view of the same section, stays writable      */
    size_t size;        /* user size (not rounded)                              */
    size_t n_pages;
    volatile LONG *state;   /* per page: 0 hidden, 1 filling, 2 exposed          */
    BreatheFillFn fill;
    void  *fill_ctx;
} BreatheRegion;
static BreatheRegion g_breathe_regions[BREATHE_MAX_REGIONS];
static volatile LONG  g_breathe_nregions = 0;
static PVOID          g_breathe_veh = NULL;

static BreatheRegion *breathe_find_region(void *addr) {
    LONG n = g_breathe_nregions;
    for (LONG i = 0; i < n; i++) {
        BreatheRegion *r = &g_breathe_regions[i];
        if (addr >= r->base && (char *)addr < (char *)r->base + r->size) return r;
    }
    return NULL;
}
static LONG WINAPI breathe_veh(EXCEPTION_POINTERS *ep) {
    if (ep->ExceptionRecord->ExceptionCode != EXCEPTION_ACCESS_VIOLATION)
        return EXCEPTION_CONTINUE_SEARCH;
    void *addr = (void *)ep->ExceptionRecord->ExceptionInformation[1];
    BreatheRegion *r = breathe_find_region(addr);
    if (!r) return EXCEPTION_CONTINUE_SEARCH;
    size_t page_idx = ((char *)addr - (char *)r->base) / BREATHE_PAGE;
    if (page_idx >= r->n_pages) return EXCEPTION_CONTINUE_SEARCH;

    LONG st = InterlockedCompareExchange(&r->state[page_idx], 1, 0);
    if (st == 2) return EXCEPTION_CONTINUE_EXECUTION;      /* exposed */
    if (st == 1) {                                        /* another thread fills */
        while (r->state[page_idx] != 2) SwitchToThread();
        return EXCEPTION_CONTINUE_EXECUTION;
    }
    size_t off = page_idx * BREATHE_PAGE;
    size_t len = r->size - off;
    if (len > BREATHE_PAGE) len = BREATHE_PAGE;
    if (r->fill) r->fill(r->fill_ctx, (char *)r->scratch + off, off, len);
    DWORD old;
    VirtualProtect((char *)r->base + off, BREATHE_PAGE, PAGE_READWRITE, &old);
    InterlockedExchange(&r->state[page_idx], 2);
    return EXCEPTION_CONTINUE_EXECUTION;
}
static void breathe_register(void) {
    if (!g_breathe_veh) g_breathe_veh = AddVectoredExceptionHandler(1, breathe_veh);
}
static void breathe_unregister(void) {
    if (g_breathe_veh) { RemoveVectoredExceptionHandler(g_breathe_veh); g_breathe_veh = NULL; }
}
static void *breathe_reserve_impl(size_t size, BreatheFillFn fill, void *ctx) {
    if (size == 0) size = 1;
    size_t pages = (size + BREATHE_PAGE - 1) / BREATHE_PAGE;
    size_t rsize = pages * BREATHE_PAGE;
    HANDLE sec = CreateFileMappingA(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE,
                                    (DWORD)((uint64_t)rsize >> 32),
                                    (DWORD)((uint64_t)rsize & 0xFFFFFFFFu), NULL);
    if (!sec) return NULL;
    void *base = MapViewOfFile(sec, FILE_MAP_READ | FILE_MAP_WRITE, 0, 0, rsize);
    void *scratch = MapViewOfFile(sec, FILE_MAP_READ | FILE_MAP_WRITE, 0, 0, rsize);
    CloseHandle(sec);
    if (!base || !scratch) {
        if (base) UnmapViewOfFile(base);
        if (scratch) UnmapViewOfFile(scratch);
        return NULL;
    }
    DWORD old;
    VirtualProtect(base, rsize, PAGE_NOACCESS, &old);
    LONG idx = InterlockedIncrement(&g_breathe_nregions) - 1;
    if (idx >= BREATHE_MAX_REGIONS) {
        UnmapViewOfFile(base); UnmapViewOfFile(scratch);
        InterlockedDecrement(&g_breathe_nregions);
        return NULL;
    }
    BreatheRegion *r = &g_breathe_regions[idx];
    r->base = base; r->scratch = scratch; r->size = size; r->n_pages = pages;
    r->fill = fill; r->fill_ctx = ctx;
    r->state = (volatile LONG *)calloc(pages, sizeof(LONG));
    if (!r->state) { UnmapViewOfFile(base); UnmapViewOfFile(scratch); r->base = NULL; return NULL; }
    return base;
}
static void *breathe_reserve(size_t size) { return breathe_reserve_impl(size, NULL, NULL); }
static void *breathe_reserve_fill(size_t size, BreatheFillFn fill, void *ctx) {
    return breathe_reserve_impl(size, fill, ctx);
}
static void breathe_release(void *base) {
    BreatheRegion *r = breathe_find_region(base);
    if (!r) return;
    UnmapViewOfFile(r->base); UnmapViewOfFile(r->scratch);
    free((void *)r->state); r->base = NULL; r->scratch = NULL;
}
static void breathe_discard(void *addr, size_t n) {
    /* DiscardVirtualMemory needs _WIN32_WINNT >= 0x0602; resolve by name so this
     * header never fights the tree's pinned target version. */
    typedef BOOL (WINAPI *BreathePfnDiscard)(void *, SIZE_T);
    static BreathePfnDiscard fn = NULL;
    static int looked = 0;
    if (!looked) {
        looked = 1;
        fn = (BreathePfnDiscard)(void *)GetProcAddress(GetModuleHandleA("kernel32.dll"),
                                                      "DiscardVirtualMemory");
    }
    if (fn) fn(addr, n);
}
static void breathe_decommit(void *ptr, size_t size) {
    BreatheRegion *r = breathe_find_region(ptr);
    if (!r || size == 0) return;
    size_t off   = (size_t)((char *)ptr - (char *)r->base);
    size_t first = off / BREATHE_PAGE;
    size_t last  = (off + size + BREATHE_PAGE - 1) / BREATHE_PAGE;
    if (last > r->n_pages) last = r->n_pages;
    if (first >= last) return;
    for (size_t p = first; p < last; p++) r->state[p] = 0;
    /* one call per range, not per page: per-page VirtualProtect flushes the TLB
     * every time and turns a 763 MB decommit into minutes */
    void *page = (char *)r->base + first * BREATHE_PAGE;
    size_t len = (last - first) * BREATHE_PAGE;
    breathe_discard(page, len);                      /* best effort (Win8.1+) */
    DWORD old;
    VirtualProtect(page, len, PAGE_NOACCESS, &old);
}

#else /* !_WIN32 (Linux / POSIX) */
#include <sys/mman.h>
static void breathe_register(void) { }
static void breathe_unregister(void) { }
static void *breathe_reserve(size_t size) {
    if (size == 0) size = 1;
    void *p = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) return NULL;
    return p;
}
/* No fault hook on POSIX without userfaultfd: fill eagerly so callers see the
 * same bytes, just without the lazy commit. */
static void *breathe_reserve_fill(size_t size, BreatheFillFn fill, void *ctx) {
    void *p = breathe_reserve(size);
    if (!p || !fill) return p;
    for (size_t off = 0; off < size; off += 4096) {
        size_t len = size - off; if (len > 4096) len = 4096;
        fill(ctx, (uint8_t *)p + off, off, len);
    }
    return p;
}
static void breathe_release(void *base) { /* caller tracks size; use munmap if needed */ (void)base; }
/* Drop clean pages of a mapping from the working set; contents refault from
 * the backing file. Used for the pack "reel" (mapping stays, pages roll). */
static void breathe_discard(void *addr, size_t n) { madvise(addr, n, MADV_DONTNEED); }
static void breathe_decommit(void *ptr, size_t size) {
    madvise(ptr, size, MADV_DONTNEED);
}

#endif /* _WIN32 */

#endif /* BREATHE_COMMIT_H */
