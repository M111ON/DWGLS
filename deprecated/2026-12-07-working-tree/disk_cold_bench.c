/* tools/disk_cold_bench.c — cold disk throughput (no page cache) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>

static double now_s(void) {
    LARGE_INTEGER f, c;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&c);
    return (double)c.QuadPart / (double)f.QuadPart;
}

int main(int argc, char **argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s <file path>\n", argv[0]); return 1; }
    const char *path = argv[1];
    int wt = (argc > 2) ? atoi(argv[2]) : 0;
    const size_t BS = 4 << 20; /* 4 MiB */
    const size_t TOTAL = 256ULL << 20; /* 256 MiB */
    void *buf = _aligned_malloc(BS, 4096);
    memset(buf, 0x5A, BS);

    DWORD wflags = FILE_ATTRIBUTE_NORMAL | FILE_FLAG_NO_BUFFERING;
    if (wt) wflags |= FILE_FLAG_WRITE_THROUGH;

    /* WRITE */
    HANDLE h = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, wflags, NULL);
    if (h == INVALID_HANDLE_VALUE) { fprintf(stderr, "create fail %lu\n", GetLastError()); return 1; }
    double t0 = now_s();
    size_t done = 0;
    while (done < TOTAL) {
        DWORD w;
        if (!WriteFile(h, buf, (DWORD)BS, &w, NULL) || w != BS) { fprintf(stderr, "write fail %lu\n", GetLastError()); break; }
        done += BS;
    }
    FlushFileBuffers(h);
    double tw = now_s() - t0;
    CloseHandle(h);

    /* READ */
    h = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL | FILE_FLAG_NO_BUFFERING, NULL);
    if (h == INVALID_HANDLE_VALUE) { fprintf(stderr, "open fail %lu\n", GetLastError()); return 1; }
    t0 = now_s();
    done = 0;
    while (done < TOTAL) {
        DWORD r;
        if (!ReadFile(h, buf, (DWORD)BS, &r, NULL) || r != BS) { fprintf(stderr, "read fail %lu\n", GetLastError()); break; }
        done += BS;
    }
    double tr = now_s() - t0;
    CloseHandle(h);

    DeleteFileA(path);
    printf("file=%s wt=%d size=%zu MB bs=%zu MB\n", path, wt, TOTAL >> 20, BS >> 20);
    printf("  WRITE: %.2f s  %.1f MB/s\n", tw, (TOTAL/1e6)/tw);
    printf("  READ : %.2f s  %.1f MB/s\n", tr, (TOTAL/1e6)/tr);
    _aligned_free(buf);
    return 0;
}