/* buffered write test */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
static double now_s(void){LARGE_INTEGER f,c;QueryPerformanceFrequency(&f);QueryPerformanceCounter(&c);return (double)c.QuadPart/(double)f.QuadPart;}
int main(int argc,char**argv){
    const char*path=argv[1];
    const size_t BS=4<<20, TOTAL=256ULL<<20;
    void*buf=_aligned_malloc(BS,4096); memset(buf,0x5A,BS);
    HANDLE h=CreateFileA(path,GENERIC_WRITE,0,NULL,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    double t0=now_s(); size_t done=0;
    while(done<TOTAL){DWORD w; if(!WriteFile(h,buf,(DWORD)BS,&w,NULL)||w!=BS){fprintf(stderr,"fail %lu\n",GetLastError());break;}done+=BS;}
    FlushFileBuffers(h); double tw=now_s()-t0; CloseHandle(h);
    DeleteFileA(path);
    printf("buffered WRITE: %.2f s  %.1f MB/s\n",tw,(TOTAL/1e6)/tw);
    _aligned_free(buf); return 0;
}