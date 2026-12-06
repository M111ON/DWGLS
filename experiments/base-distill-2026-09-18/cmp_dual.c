// cmp_dual.c — merged RDH detector + YN ranker over name-matched GGUF pairs.
// One shared pair-walk harness; engines copied VERBATIM (oracle rule):
//   RDH engine <- build/cmp_rdh.c (rdh_capture.h + rdh_addr.h oracle)
//   YN engine  <- build/cmp_yN.c (ctd_octa.h oracle + ggml-quants dequant oracle)
// Usage: cmp_dual <a.gguf> <b.gguf> [m] [--no-rdh]
//   m = YN units 1..8 (default 3 = Y9); m=0 skips YN.
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>
#include <math.h>
#include "gguf_reader.h"

// ================= RDH engine (verbatim cmp_rdh.c) =================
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

// ================= YN engine (verbatim cmp_yN.c) =================
static inline float _v3_norm(float v[3]) { return sqrtf(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]); }
static inline void _m33_invert(float inv[3][3], float m[3][3]) {
    float d = m[0][0]*(m[1][1]*m[2][2]-m[1][2]*m[2][1])
            - m[0][1]*(m[1][0]*m[2][2]-m[1][2]*m[2][0])
            + m[0][2]*(m[1][0]*m[2][1]-m[1][1]*m[2][0]);
    float id = 1.0f / (d + 1e-10f);
    inv[0][0]=(m[1][1]*m[2][2]-m[1][2]*m[2][1])*id; inv[0][1]=(m[0][2]*m[2][1]-m[0][1]*m[2][2])*id;
    inv[0][2]=(m[0][1]*m[1][2]-m[0][2]*m[1][1])*id; inv[1][0]=(m[1][2]*m[2][0]-m[1][0]*m[2][2])*id;
    inv[1][1]=(m[0][0]*m[2][2]-m[0][2]*m[2][0])*id; inv[1][2]=(m[1][0]*m[0][2]-m[0][0]*m[1][2])*id;
    inv[2][0]=(m[1][0]*m[2][1]-m[1][1]*m[2][0])*id; inv[2][1]=(m[0][1]*m[2][0]-m[0][0]*m[2][1])*id;
    inv[2][2]=(m[0][0]*m[1][1]-m[0][1]*m[1][0])*id;
}
static inline uint8_t _vec_to_face(float v[3]) {
    uint8_t f=0; if(v[0]>=0)f|=1; if(v[1]>=0)f|=2; if(v[2]>=0)f|=4; return f;
}
static inline uint8_t _shift_to_compound(float s) {
    if(s<0.5f)return 0; if(s<2.0f)return 1; return 2;
}
static inline uint32_t _name_hash(const char *name) {
    uint32_t h=2166136261u;
    for(const char *p=name;*p;p++){ h^=(uint8_t)*p; h*=16777619u; }
    return h;
}
typedef struct {
    float dirs[3][3], dirs_inv[3][3], origin[3], centroid[3], shift;
    uint8_t face, phase, compound, pad;
} Y3State;
static inline void y3_init(Y3State *s, const char *name) {
    uint32_t h=_name_hash(name); float seed[3];
    for(int i=0;i<3;i++){ h^=0x9e3779b9+(i<<6)+(i>>2); h=h*16777619u^(h>>16); seed[i]=(float)(h&0xffff)/32768.0f-1.0f; }
    for(int i=0;i<3;i++){
        for(int j=0;j<i;j++){ float dot=0; for(int k=0;k<3;k++)dot+=seed[k]*s->dirs[j][k]; for(int k=0;k<3;k++)seed[k]-=dot*s->dirs[j][k]; }
        float n=sqrtf(seed[0]*seed[0]+seed[1]*seed[1]+seed[2]*seed[2]);
        if(n<1e-10f){seed[0]=1;seed[1]=0;seed[2]=0;n=1;}
        for(int k=0;k<3;k++)s->dirs[i][k]=seed[k]/n;
    }
    _m33_invert(s->dirs_inv,s->dirs);
    s->origin[0]=s->origin[1]=s->origin[2]=0; s->centroid[0]=s->centroid[1]=s->centroid[2]=0;
    s->shift=0; s->face=0; s->phase=0; s->compound=0;
}
static inline void y3_snapshot(Y3State *s){
    s->origin[0]=s->centroid[0]; s->origin[1]=s->centroid[1]; s->origin[2]=s->centroid[2];
    s->centroid[0]=s->centroid[1]=s->centroid[2]=0; s->shift=0; s->face=0; s->compound=0;
}
static inline void y3_encode(Y3State *s,float f0,float f1,float f2){
    float v[3]={f0,f1,f2},c[3]={0,0,0};
    for(int i=0;i<3;i++)for(int j=0;j<3;j++)c[i]+=s->dirs[j][i]*v[j];
    s->centroid[0]=c[0];s->centroid[1]=c[1];s->centroid[2]=c[2];
    float rel[3]={c[0]-s->origin[0],c[1]-s->origin[1],c[2]-s->origin[2]};
    s->shift=_v3_norm(rel); s->face=_vec_to_face(rel); s->compound=_shift_to_compound(s->shift);
}
typedef struct {
    Y3State a,b; float hex_center[3], hex_shift; uint8_t face, compound, pad[2];
} Y6State;
static inline void y6_init(Y6State *s,const char *name){
    char buf[128]; int nl=(int)strlen(name); if(nl>120)nl=120;
    memcpy(buf,name,nl); memcpy(buf+nl,"_Y6A",5); y3_init(&s->a,buf); s->a.phase=0;
    memcpy(buf,name,nl); memcpy(buf+nl,"_Y6B",5); y3_init(&s->b,buf); s->b.phase=1;
    float c=0.5f,si=0.8660254f;
    for(int i=0;i<3;i++){ float x=s->b.dirs[i][0],y=s->b.dirs[i][1]; s->b.dirs[i][0]=x*c-y*si; s->b.dirs[i][1]=x*si+y*c; }
    _m33_invert(s->b.dirs_inv,s->b.dirs);
    s->hex_center[0]=s->hex_center[1]=s->hex_center[2]=0; s->hex_shift=0; s->face=0; s->compound=0;
}
static inline void y6_snapshot(Y6State *s){
    y3_snapshot(&s->a); y3_snapshot(&s->b);
    s->hex_center[0]=s->hex_center[1]=s->hex_center[2]=0; s->hex_shift=0; s->face=0; s->compound=0;
}
static inline void y6_encode(Y6State *s,float f0,float f1,float f2,float f3,float f4,float f5){
    y3_encode(&s->a,f0,f1,f2); y3_encode(&s->b,f3,f4,f5);
    s->hex_center[0]=(s->a.centroid[0]+s->b.centroid[0])*0.5f;
    s->hex_center[1]=(s->a.centroid[1]+s->b.centroid[1])*0.5f;
    s->hex_center[2]=(s->a.centroid[2]+s->b.centroid[2])*0.5f;
    float rel[3]={ s->hex_center[0]-(s->a.origin[0]+s->b.origin[0])*0.5f,
                   s->hex_center[1]-(s->a.origin[1]+s->b.origin[1])*0.5f,
                   s->hex_center[2]-(s->a.origin[2]+s->b.origin[2])*0.5f };
    s->hex_shift=_v3_norm(rel); s->face=_vec_to_face(rel); s->compound=_shift_to_compound(s->hex_shift);
}
static float half_to_float(uint16_t h){
    uint32_t sign=(h>>15)&1,exp=(h>>10)&0x1F,mant=h&0x3FF; uint32_t f;
    if(exp==0){float r=(float)mant*5.960464477539063e-8f;return sign?-r:r;} else if(exp==0x1F)f=(sign<<31)|0x7F800000|(mant<<13);
    else f=(sign<<31)|((exp+112)<<23)|(mant<<13);
    float r; memcpy(&r,&f,4); return r;
}
typedef struct{uint16_t d,dmin;uint8_t scales[12];uint8_t qs[128];}bq4_K;
typedef struct{uint8_t ql[128];uint8_t qh[64];int8_t scales[16];uint16_t d;}bq6_K;
static inline void get_scale_min_k4(int j,const uint8_t*q,uint8_t*d,uint8_t*m){
    if(j<4){*d=q[j]&63;*m=q[j+4]&63;}
    else{*d=(q[j+4]&0xF)|((q[j-4]>>6)<<4);*m=(q[j+4]>>4)|((q[j]>>6)<<4);}
}
static void deq_q4_K(const bq4_K*x,float*y,int64_t k){
    for(int64_t i=0;i<k/256;i++){
        const uint8_t*q=x[i].qs; float d=half_to_float(x[i].d),mn=half_to_float(x[i].dmin);
        int is=0;uint8_t sc,m;
        for(int j=0;j<256;j+=64){
            get_scale_min_k4(is+0,x[i].scales,&sc,&m); float d1=d*sc,m1=mn*m;
            get_scale_min_k4(is+1,x[i].scales,&sc,&m); float d2=d*sc,m2=mn*m;
            for(int l=0;l<32;++l)*y++=d1*(q[l]&0xF)-m1;
            for(int l=0;l<32;++l)*y++=d2*(q[l]>>4)-m2;
            q+=32;is+=2;
        }
    }
}
static void deq_q6_K(const bq6_K*x,float*y,int64_t k){
    for(int64_t i=0;i<k/256;i++){
        float d=half_to_float(x[i].d);
        const uint8_t*ql=x[i].ql,*qh=x[i].qh; const int8_t*sc=x[i].scales;
        for(int n=0;n<256;n+=128){
            for(int l=0;l<32;++l){
                int is=l/16;
                int8_t q1=(int8_t)((ql[l+0]&0xF)|(((qh[l]>>0)&3)<<4))-32;
                int8_t q2=(int8_t)((ql[l+32]&0xF)|(((qh[l]>>2)&3)<<4))-32;
                int8_t q3=(int8_t)((ql[l+0]>>4)|(((qh[l]>>4)&3)<<4))-32;
                int8_t q4=(int8_t)((ql[l+32]>>4)|(((qh[l]>>6)&3)<<4))-32;
                y[l+0]=d*sc[is+0]*q1; y[l+32]=d*sc[is+2]*q2; y[l+64]=d*sc[is+4]*q3; y[l+96]=d*sc[is+6]*q4;
            }
            y+=128;ql+=64;qh+=32;sc+=8;
        }
    }
}
static float yn_shift(const char *name, int m, float F[9]) {
    Y3State u[8];
    float fixed[5] = {0.0f, 60.0f, 0.0f, 120.0f, 240.0f};
    for (int i = 0; i < m; i++) {
        char buf[160]; int nl = (int)strlen(name); if (nl > 140) nl = 140;
        memcpy(buf, name, nl); buf[nl] = '\0';
        char suf[16]; snprintf(suf, 15, "_YN%d", i); strcat(buf, suf);
        y3_init(&u[i], buf);
        float deg = (m == 5) ? fixed[i] : (120.0f / (float)m) * i;
        float ang = deg * 0.0174532925f, c = cosf(ang), si = sinf(ang);
        for (int r = 0; r < 3; r++) {
            float x = u[i].dirs[r][0], y = u[i].dirs[r][1];
            u[i].dirs[r][0] = x*c - y*si; u[i].dirs[r][1] = x*si + y*c;
        }
        _m33_invert(u[i].dirs_inv, u[i].dirs);
        y3_snapshot(&u[i]);
        int b = (3*i) % 9;
        y3_encode(&u[i], F[b], F[b+1], F[b+2]);
    }
    float cx = 0, cy = 0, cz = 0;
    for (int i = 0; i < m; i++) { cx += u[i].centroid[0]; cy += u[i].centroid[1]; cz += u[i].centroid[2]; }
    cx /= m; cy /= m; cz /= m;
    float v[3] = {cx, cy, cz};
    return _v3_norm(v);
}
// ================= end YN =================

// ================= shared harness =================
static int find_by_name(GgufReader*R,const char*n){
    for(uint32_t i=0;i<R->n_tensors;i++)if(!strcmp(R->names[i],n))return(int)i;
    return -1;
}
static int layer_of(const char*n){ return strncmp(n,"blk.",4)?-1:atoi(n+4); }

typedef struct{char name[128];float shift;} YRow;
static int cmp_yrow(const void*p,const void*q){
    float a=((YRow*)p)->shift,b=((YRow*)q)->shift;
    return a>b?-1:(a<b?1:0);
}

int main(int argc,char**argv){
    int m = 3, do_rdh = 1;
    const char *fa_path = NULL, *fb_path = NULL;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--no-rdh")) do_rdh = 0;
        else if (!fa_path) fa_path = argv[i];
        else if (!fb_path) fb_path = argv[i];
        else m = atoi(argv[i]);
    }
    if (!fa_path || !fb_path) { fprintf(stderr,"usage: %s <a.gguf> <b.gguf> [m] [--no-rdh]\n",argv[0]); return 1; }
    if (m < 0 || m > 8) m = 3;
    GgufReader A,B;
    if (gguf_open(fa_path,&A)||gguf_open(fb_path,&B)){fprintf(stderr,"open fail\n");return 1;}
    RDHConfig cfg = { 144, 144, 1, 1, 1 };
    clock_t t0 = clock();

    // RDH accumulators (same layout as cmp_rdh)
    uint32_t LC[128]={0}, LT[128]={0}, GC=0, GT=0, match=0;
    uint32_t SS=0, MX=0, DD=0;
    uint64_t bytes=0;
    // YN rows
    YRow *yrows = m ? malloc(sizeof(YRow)*A.n_tensors) : NULL;
    int nr = 0;

    if (do_rdh) printf("--- MIXED (one plane same, other diff) ---\n");
    for (uint32_t i=0;i<A.n_tensors;i++){
        int j=find_by_name(&B,A.names[i]);
        if(j<0||A.sizes[i]!=B.sizes[j])continue;
        const uint8_t*pa=A.base+A.data_offset+A.offsets[i];
        const uint8_t*pb=B.base+B.data_offset+B.offsets[j];

        // ---- RDH on raw bytes (all dtypes) ----
        if (do_rdh) {
            match++; bytes += A.sizes[i];
            int64_t ka0=rdh_capture(pa,A.sizes[i],&cfg,0), kb0=rdh_capture(pb,B.sizes[j],&cfg,0);
            int64_t ka1=rdh_capture(pa,A.sizes[i],&cfg,1), kb1=rdh_capture(pb,B.sizes[j],&cfg,1);
            int s0=(ka0==kb0), s1=(ka1==kb1);
            if(s0&&s1)SS++; else if(!s0&&!s1)DD++; else {MX++; printf("MIXED %s lo=%s hi=%s\n",A.names[i],s0?"same":"diff",s1?"same":"diff");}
            int chg=!(s0&&s1), L=layer_of(A.names[i]);
            if(L>=0&&L<128){LT[L]++;LC[L]+=chg;} else {GT++;GC+=chg;}
        }

        // ---- YN on dequanted floats (Q4_K/Q6_K only) ----
        if (m && A.dtypes[i]==B.dtypes[j] && (A.dtypes[i]==12||A.dtypes[i]==14)) {
            uint32_t dt=A.dtypes[i],tsz=(dt==12)?144:210;
            uint64_t ne=(A.sizes[i]/tsz)*256;
            if (ne==0) continue;
            float*fa=malloc(ne*4),*fb=malloc(ne*4);
            if(!fa||!fb){fprintf(stderr,"oom\n");return 1;}
            if(dt==12){deq_q4_K((bq4_K*)pa,fa,ne);deq_q4_K((bq4_K*)pb,fb,ne);}
            else{deq_q6_K((bq6_K*)pa,fa,ne);deq_q6_K((bq6_K*)pb,fb,ne);}
            double sA=0,sA2=0,mxA=0,mnA=1e30,sB=0,sB2=0,sD=0,sD2=0,dot=0,na=0,nb=0;
            for(uint64_t k=0;k<ne;k++){
                double a=fa[k],b=fb[k],d=a-b,ad=fabs(d);
                sA+=a;sA2+=a*a;if(fabs(a)>mxA)mxA=fabs(a);if(a<mnA)mnA=a;
                sB+=b;sB2+=b*b;sD+=ad;sD2+=d*d;dot+=a*b;na+=a*a;nb+=b*b;
            }
            free(fa);free(fb);
            float F[9];
            F[0]=(float)(sA/ne); F[1]=(float)sqrt(sA2/ne-(sA/ne)*(sA/ne)); F[2]=(float)mxA;
            F[3]=(float)(sB/ne); F[4]=(float)sqrt(sB2/ne-(sB/ne)*(sB/ne)); F[5]=(float)(sD/ne);
            F[6]=(float)mnA; F[7]=(float)sqrt(sD2/ne);
            F[8]=(float)((na>0&&nb>0)?dot/sqrt(na*nb):1.0);
            float sh = yn_shift(A.names[i], m, F);
            strncpy(yrows[nr].name,A.names[i],127); yrows[nr].name[127]=0;
            yrows[nr].shift=sh; nr++;
        }
    }
    double secs=(double)(clock()-t0)/CLOCKS_PER_SEC;

    // ---- RDH report (same format as cmp_rdh) ----
    if (do_rdh) {
        printf("match=%d twin: same/same=%u mixed=%u diff/diff=%u bytes=%lluMB secs=%.1f\n",match,SS,MX,DD,
            (unsigned long long)bytes/1048576,secs);
        printf("--- per-layer CHANGED/total ---\n");
        for(int L=0;L<128;L++)if(LT[L])printf("blk.%2d changed %2u/%2u\n",L,LC[L],LT[L]);
        if(GT)printf("global changed %u/%u\n",GC,GT);
    }
    // ---- YN report (same one-liner as cmp_yN) ----
    if (m && nr) {
        qsort(yrows,nr,sizeof(YRow),cmp_yrow);
        double top4=0; for(int i=0;i<4&&i<nr;i++)top4+=yrows[i].shift; top4/=4;
        double embSh=0; int embRank=0, up27rank=0;
        for(int i=0;i<nr;i++){
            if(!strcmp(yrows[i].name,"token_embd.weight")){embSh=yrows[i].shift;embRank=i+1;}
            if(!strcmp(yrows[i].name,"blk.27.ffn_up.weight"))up27rank=i+1;
        }
        printf("Y%-3d n=%d top1=%s(%.4f) top4mean=%.4f embed rank=%d shift=%.4f margin=%.4f up27rank=%d\n",
            3*m, nr, yrows[0].name, yrows[0].shift, top4, embRank, embSh, top4-embSh, up27rank);
    }
    free(yrows); gguf_close(&A); gguf_close(&B);
    return 0;
}
