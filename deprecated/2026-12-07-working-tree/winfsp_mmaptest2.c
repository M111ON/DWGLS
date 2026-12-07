#include <stdio.h>
#include <windows.h>
int main() {
    /* create 64MB file */
    HANDLE h = CreateFileA("Z:\\mmtest2.bin", GENERIC_READ|GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) { printf("create fail %lu\n", GetLastError()); return 1; }
    LARGE_INTEGER sz; sz.QuadPart = 64*1024*1024;
    SetFilePointerEx(h, sz, NULL, FILE_BEGIN);
    SetEndOfFile(h);
    /* reopen + mmap */
    CloseHandle(h);
    h = CreateFileA("Z:\\mmtest2.bin", GENERIC_READ|GENERIC_WRITE, FILE_SHARE_READ|FILE_SHARE_WRITE, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    printf("reopen handle: %p err=%lu\n", h, GetLastError());
    HANDLE m = CreateFileMappingA(h, NULL, PAGE_READWRITE, 0, 0, NULL);
    printf("CreateFileMapping: %p err=%lu\n", m, GetLastError());
    if (m) {
        void *v = MapViewOfFile(m, FILE_MAP_ALL_ACCESS, 0, 0, 64*1024*1024);
        printf("MapViewOfFile: %p err=%lu\n", v, GetLastError());
        if (v) { memset(v, 0x5A, 64*1024*1024); UnmapViewOfFile(v); printf("wrote 64MB OK\n"); }
        CloseHandle(m);
    }
    CloseHandle(h);
    DeleteFileA("Z:\\mmtest2.bin");
    return 0;
}