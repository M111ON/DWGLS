#include <stdio.h>
#include <windows.h>
int main() {
    /* create file */
    HANDLE h = CreateFileA("Z:\\mmtest.bin", GENERIC_READ|GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) { printf("create fail %lu\n", GetLastError()); return 1; }
    /* set size */
    LARGE_INTEGER sz; sz.QuadPart = 65536;
    SetFilePointerEx(h, sz, NULL, FILE_BEGIN);
    SetEndOfFile(h);
    /* mmap */
    HANDLE m = CreateFileMappingA(h, NULL, PAGE_READWRITE, 0, 65536, NULL);
    printf("CreateFileMapping: %p err=%lu\n", m, GetLastError());
    if (m) {
        void *v = MapViewOfFile(m, FILE_MAP_ALL_ACCESS, 0, 0, 65536);
        printf("MapViewOfFile: %p err=%lu\n", v, GetLastError());
        if (v) { strcpy((char*)v, "hello mmap"); UnmapViewOfFile(v); }
        CloseHandle(m);
    }
    CloseHandle(h);
    DeleteFileA("Z:\\mmtest.bin");
    return 0;
}