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
 * Linux:   userfaultfd(MISSING) when the kernel allows it: the region is
 *          reserved PROT_READ|WRITE but untouched, a handler thread copies
 *          each faulted page in from the fill callback, and MADV_DONTNEED
 *          makes pages missing again (they refill on the next touch).
 *          Without userfaultfd the fill is eager (same bytes, no laziness).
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
#include <stdint.h>
#include <errno.h>
#include <unistd.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>

#define BREATHE_MAX_REGIONS 4096
#define BREATHE_PAGE 4096u

#if defined(__linux__) && defined(SYS_userfaultfd)
#include <linux/userfaultfd.h>
#define BREATHE_HAVE_UFFD 1
#else
#define BREATHE_HAVE_UFFD 0
#endif

typedef struct {
    void  *base;
    size_t size;
    size_t n_pages;
    BreatheFillFn fill;
    void  *fill_ctx;
#if BREATHE_HAVE_UFFD
    int       uffd;          /* -1 = plain reserve / eager fill              */
    pthread_t thread;
    int       thread_started;
    volatile int stop;
#endif
} BreatheRegion;
static BreatheRegion g_breathe_regions[BREATHE_MAX_REGIONS];
static size_t g_breathe_nregions = 0;
static pthread_mutex_t g_breathe_lock = PTHREAD_MUTEX_INITIALIZER;

/* No process-wide hook to install on POSIX (userfaultfd is per region). */
static void breathe_register(void) { }
static void breathe_unregister(void) { }

static BreatheRegion *breathe_find_region(void *addr) {
    BreatheRegion *found = NULL;
    pthread_mutex_lock(&g_breathe_lock);
    for (size_t i = 0; i < g_breathe_nregions; i++) {
        BreatheRegion *r = &g_breathe_regions[i];
        if (r->base && addr >= r->base && (char *)addr < (char *)r->base + r->size) {
            found = r; break;
        }
    }
    pthread_mutex_unlock(&g_breathe_lock);
    return found;
}

#if BREATHE_HAVE_UFFD
/* Handler thread: every missing page fault is filled from the callback and
 * installed with UFFDIO_COPY.  Two threads may fault the same page; the
 * second UFFDIO_COPY fails with EEXIST and the waiter is woken anyway. */
static void *breathe_uffd_loop(void *arg) {
    BreatheRegion *r = (BreatheRegion *)arg;
    struct pollfd pfd;
    pfd.fd = r->uffd; pfd.events = POLLIN; pfd.revents = 0;
    while (!r->stop) {
        if (poll(&pfd, 1, 100) <= 0) continue;
        struct uffd_msg msg;
        ssize_t n = read(r->uffd, &msg, sizeof msg);
        if (n != (ssize_t)sizeof msg) continue;
        if (msg.event != UFFD_EVENT_PAGEFAULT) continue;
        uintptr_t addr = (uintptr_t)msg.arg.pagefault.address & ~(uintptr_t)(BREATHE_PAGE - 1u);
        if ((char *)addr < (char *)r->base || (char *)addr >= (char *)r->base + r->size) continue;
        size_t off = (size_t)((char *)addr - (char *)r->base);
        size_t len = r->size - off;
        if (len > BREATHE_PAGE) len = BREATHE_PAGE;
        uint8_t page[BREATHE_PAGE];
        memset(page, 0, sizeof page);
        if (r->fill) r->fill(r->fill_ctx, page, off, len);
        struct uffdio_copy uc;
        uc.src = (unsigned long)page;
        uc.dst = (unsigned long)addr;
        uc.len = BREATHE_PAGE;
        uc.mode = 0;
        uc.copy = 0;
        (void)ioctl(r->uffd, UFFDIO_COPY, &uc);
    }
    return NULL;
}
#endif

static void breathe_fill_eager(void *p, size_t size, BreatheFillFn fill, void *ctx) {
    for (size_t off = 0; off < size; off += BREATHE_PAGE) {
        size_t len = size - off; if (len > BREATHE_PAGE) len = BREATHE_PAGE;
        fill(ctx, (uint8_t *)p + off, off, len);
    }
}

static void *breathe_reserve_impl(size_t size, BreatheFillFn fill, void *ctx) {
    if (size == 0) size = 1;
    size_t pages = (size + BREATHE_PAGE - 1) / BREATHE_PAGE;
    size_t rsize = pages * BREATHE_PAGE;
    void *p = mmap(NULL, rsize, PROT_READ | PROT_WRITE,
                  MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (p == MAP_FAILED) return NULL;
    if (!fill) return p;
#if BREATHE_HAVE_UFFD
    int uffd = (int)syscall(SYS_userfaultfd, O_CLOEXEC | O_NONBLOCK);
    if (uffd >= 0) {
        struct uffdio_api api;
        memset(&api, 0, sizeof api);
        api.api = UFFD_API;
        if (ioctl(uffd, UFFDIO_API, &api) == 0) {
            struct uffdio_register reg;
            memset(&reg, 0, sizeof reg);
            reg.range.start = (unsigned long)p;
            reg.range.len = rsize;
            reg.mode = UFFDIO_REGISTER_MODE_MISSING;
            if (ioctl(uffd, UFFDIO_REGISTER, &reg) == 0) {
                BreatheRegion *r = NULL;
                pthread_mutex_lock(&g_breathe_lock);
                if (g_breathe_nregions < BREATHE_MAX_REGIONS) {
                    r = &g_breathe_regions[g_breathe_nregions++];
                    memset(r, 0, sizeof *r);
                    r->base = p; r->size = size; r->n_pages = pages;
                    r->fill = fill; r->fill_ctx = ctx;
                    r->uffd = uffd; r->stop = 0;
                }
                pthread_mutex_unlock(&g_breathe_lock);
                if (r && pthread_create(&r->thread, NULL, breathe_uffd_loop, r) == 0) {
                    r->thread_started = 1;
                    return p;                       /* lazy: fill on first touch */
                }
                if (r) r->base = NULL;
            }
        }
        close(uffd);
    }
#endif
    breathe_fill_eager(p, size, fill, ctx);
    return p;
}
static void *breathe_reserve(size_t size) { return breathe_reserve_impl(size, NULL, NULL); }
static void *breathe_reserve_fill(size_t size, BreatheFillFn fill, void *ctx) {
    return breathe_reserve_impl(size, fill, ctx);
}
static void breathe_release(void *base) {
    BreatheRegion *r = breathe_find_region(base);
    if (!r) return;
#if BREATHE_HAVE_UFFD
    if (r->uffd >= 0) {
        r->stop = 1;
        if (r->thread_started) pthread_join(r->thread, NULL);
        struct uffdio_range range;
        range.start = (unsigned long)r->base;
        range.len = r->n_pages * BREATHE_PAGE;
        ioctl(r->uffd, UFFDIO_UNREGISTER, &range);
        close(r->uffd);
        r->uffd = -1;
    }
#endif
    munmap(r->base, r->n_pages * BREATHE_PAGE);
    pthread_mutex_lock(&g_breathe_lock);
    r->base = NULL;
    pthread_mutex_unlock(&g_breathe_lock);
}
/* Drop clean pages of a mapping from the working set; contents refault from
 * the backing file. Used for the pack "reel" (mapping stays, pages roll). */
static void breathe_discard(void *addr, size_t n) { madvise(addr, n, MADV_DONTNEED); }
static void breathe_decommit(void *ptr, size_t size) {
    /* Registered pages become missing again and refill through userfaultfd */
    madvise(ptr, size, MADV_DONTNEED);
}

#endif /* _WIN32 */

#endif /* BREATHE_COMMIT_H */
