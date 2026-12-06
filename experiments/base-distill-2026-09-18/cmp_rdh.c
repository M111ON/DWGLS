// cmp_rdh.c — RDH binary change map over name-matched GGUF tensor pairs.
// rdh_capture + RDHConfig + rdh_key copied VERBATIM from
// I:/FGLS_new/collection/rdh/rdh_capture.h + rdh_addr.h (reference oracle).
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>
#include "gguf_reader.h"

// ================= RDH (verbatim) =================
typedef struct { int64_t n_rings, n_wedges, n_mirror, max_u, n_v; } RDHConfig;
static inline int64_t rdh_key(const RDHConfig *cfg, int64_t ring, int64_t wedge,
                              int64_t mirror, int64_t u, int64_t v) {
    (void)v;
    return ((ring * cfg->n_wedges + wedge) * cfg->n_mirror + mirror) * cfg->max_u + u;
}
static inline int64_t rdh_capture(const uint8_t *data, size_t len, const RDHConfig *cfg, int hi) {
    int32_t field_w = (int32_t)cfg->n_wedges, field_h = (int32_t)cfg->n_rings;
    int64_t acc_x = 0, acc_y = 0;
    size_t steps = (len < 48) ? 48 : len;
    for (size_t i = 0; i < steps; i++) {
        uint32_t b = data[i % len], dir = hi ? ((b >> 4) & 0x0F) : (b & 0x0F);
        switch (dir) {
            case 0:  acc_x++;                  break;
            case 1:  acc_x++; acc_y++;         break;
            case 2:  acc_y++;                  break;
            case 3:  acc_x++; acc_y--;         break;
            case 4:  acc_x--;                  break;
            case 5:  acc_x--; acc_y--;         break;
            case 6:  acc_y--;                  break;
            case 7:  acc_x--; acc_y++;         break;
            case 8:  acc_x += 2;               break;
            case 9:  acc_x++;   acc_y += 2;    break;
            case 10: acc_x--;   acc_y += 2;    break;
            case 11: acc_x -= 2;               break;
            default: break;
        }
        if ((i & 0xFFF) == 0xFFF) { acc_x %= field_w; acc_y %= field_h; }
    }
    int64_t wedge = (acc_x % field_w + field_w) % field_w;
    int64_t ring  = (acc_y % field_h + field_h) % field_h;
    return rdh_key(cfg, ring, wedge, 0, 0, 0);
}
// ================= end RDH =================

static int find_by_name(GgufReader*R,const char*n){
    for(uint32_t i=0;i<R->n_tensors;i++)if(!strcmp(R->names[i],n))return(int)i;
    return -1;
}
static int layer_of(const char*n){ return strncmp(n,"blk.",4)?-1:atoi(n+4); }

int main(int argc,char**argv){
    if(argc<3){fprintf(stderr,"usage: %s <a.gguf> <b.gguf>\n",argv[0]);return 1;}
    GgufReader A,B;
    if(gguf_open(argv[1],&A)||gguf_open(argv[2],&B)){fprintf(stderr,"open fail\n");return 1;}
    RDHConfig cfg = { 144, 144, 1, 1, 1 };
    clock_t t0 = clock();
    uint32_t LC[128]={0}, LT[128]={0}, GC=0, GT=0, match=0;
    uint32_t SS=0, MX=0, DD=0; // same/same, mixed, diff/diff
    uint64_t bytes=0;
    printf("--- MIXED (one plane same, other diff) ---\n");
    for(uint32_t i=0;i<A.n_tensors;i++){
        int j=find_by_name(&B,A.names[i]);
        if(j<0||A.sizes[i]!=B.sizes[j])continue;
        match++;
        const uint8_t*pa=A.base+A.data_offset+A.offsets[i];
        const uint8_t*pb=B.base+B.data_offset+B.offsets[j];
        bytes += A.sizes[i];
        int64_t ka0=rdh_capture(pa,A.sizes[i],&cfg,0), kb0=rdh_capture(pb,B.sizes[j],&cfg,0);
        int64_t ka1=rdh_capture(pa,A.sizes[i],&cfg,1), kb1=rdh_capture(pb,B.sizes[j],&cfg,1);
        int s0=(ka0==kb0), s1=(ka1==kb1);
        if(s0&&s1)SS++; else if(!s0&&!s1)DD++; else {MX++; printf("MIXED %s lo=%s hi=%s\n",A.names[i],s0?"same":"diff",s1?"same":"diff");}
        int chg=!(s0&&s1), L=layer_of(A.names[i]);
        if(L>=0&&L<128){LT[L]++;LC[L]+=chg;} else {GT++;GC+=chg;}
    }
    double secs=(double)(clock()-t0)/CLOCKS_PER_SEC;
    printf("match=%d twin: same/same=%u mixed=%u diff/diff=%u bytes=%lluMB secs=%.1f\n",match,SS,MX,DD,
        (unsigned long long)bytes/1048576,secs);
    printf("--- per-layer CHANGED/total ---\n");
    for(int L=0;L<128;L++)if(LT[L])printf("blk.%2d changed %2u/%2u\n",L,LC[L],LT[L]);
    if(GT)printf("global changed %u/%u\n",GC,GT);
    gguf_close(&A); gguf_close(&B);
    return 0;
}
