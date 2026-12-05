/* test_frame_seek_dual_source.c
 * Proof: two data sources can switch back and forth on the same deterministic
 * frame-seek timeline without cross-contamination.
 * - each source has its own store + passive log (isolated state)
 * - timeline tick is shared sequence (no fibo), source is a separate selector
 * - interleaved A,B,A,B,... and random-ish switching both stay lossless
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include "geo_frame_seek.h"

#define CUBES 8u
#define LOCAL 144u
#define TOTAL (CUBES*LOCAL)
#define INDEX_CUBE 0u
#define DATA_SLOTS ((CUBES-1u)*LOCAL)
#define BLOCK 18u
#define WALK  144u

static uint8_t A_COEFF[144], B_COEFF[144], INV[144];
static int coeff_init(void){
    uint8_t cop[48]; uint32_t n=0;
    for(uint32_t k=1;k<144 && n<48;k+=2){ if(k%3==0) continue; cop[n++]=(uint8_t)k; }
    if(n!=48) return -1;
    for(uint32_t w=0;w<LOCAL;w++){
        A_COEFF[w]=cop[w%48]; B_COEFF[w]=(uint8_t)((w*13u)%144u);
        uint8_t inv=0; for(uint32_t x=1;x<144 && !inv;x++) if(((uint32_t)A_COEFF[w]*x)%144u==1u) inv=(uint8_t)x;
        if(!inv) return -2; INV[w]=inv;
    }
    return 0;
}
typedef struct { uint8_t from,to; } Ev;
typedef struct { Ev e[256]; uint32_t n; } Log;
static void log_push(Log*l,uint8_t from,uint8_t to){ if(l->n<256){ l->e[l->n].from=from; l->e[l->n].to=to; l->n++; } }
static uint32_t slot(uint32_t c,uint32_t w){ return c*LOCAL+w; }
static uint8_t val(uint32_t source, uint32_t cube, uint32_t local){
    /* different deterministic payload per source */
    return (uint8_t)((cube*37u + local*7u + 11u + source*53u) % 251u);
}
static uint32_t phys(uint32_t l,uint32_t w){ return ((uint32_t)A_COEFF[w]*l + B_COEFF[w])%LOCAL; }
static void encode(uint8_t*store,uint32_t w0,uint32_t source){
    memset(store,0,TOTAL);
    uint8_t*frame=store+INDEX_CUBE*LOCAL;
    for(uint32_t c=1;c<CUBES;c++){
        uint32_t sum=0;
        for(uint32_t l=0;l<LOCAL;l++){ uint8_t v=val(source,c,l); store[slot(c,phys(l,w0))]=v; sum+=v; }
        uint8_t*b=frame+c*BLOCK; uint32_t base=slot(c,0);
        b[0]=(uint8_t)(base&0xFFu); b[1]=(uint8_t)((base>>8)&0xFFu);
        b[2]=(uint8_t)(LOCAL&0xFFu); b[3]=(uint8_t)((LOCAL>>8)&0xFFu);
        b[4]=(uint8_t)(sum%251u); memset(b+5,0,BLOCK-5u);
    }
}
static uint32_t replay(uint32_t l,const Log*log){
    uint32_t le=l%LOCAL;
    for(uint32_t i=0;i<log->n;i++){
        uint32_t f=log->e[i].from,t=log->e[i].to;
        int64_t num=(int64_t)A_COEFF[f]*(int64_t)le + (int64_t)B_COEFF[f] - (int64_t)B_COEFF[t];
        num %= (int64_t)LOCAL; if(num<0) num+=LOCAL;
        le=(uint32_t)((num*INV[t])%LOCAL);
    }
    return le;
}
static uint8_t readv(const uint8_t*store,uint32_t cube,uint32_t l,const Log*log,uint32_t cur_w){
    uint32_t le=(log->n==0)?l:replay(l,log);
    return store[slot(cube,phys(le,cur_w))];
}
static int verify(const uint8_t*store,const Log*log,uint32_t cur_w,uint32_t source){
    const uint8_t*frame=store+INDEX_CUBE*LOCAL;
    for(uint32_t c=1;c<CUBES;c++){
        const uint8_t*b=frame+c*BLOCK; uint32_t sum=0;
        for(uint32_t l=0;l<LOCAL;l++){ if(readv(store,c,l,log,cur_w)!=val(source,c,l)) return 0; sum+=val(source,c,l); }
        if((sum%251u)!=b[4]) return 0;
    }
    return 1;
}

typedef struct {
    uint8_t store[TOTAL];
    Log log;
    uint32_t w0;
    uint32_t cur_w;
    uint32_t source;
    uint64_t digest;
} Src;

static uint64_t digest_state(const uint8_t*store,const Log*log,uint32_t cur_w,uint32_t source){
    /* simple FNV over visible reconstructed data */
    uint64_t h=1469598103934665603ULL;
    for(uint32_t c=1;c<CUBES;c++) for(uint32_t l=0;l<LOCAL;l++){
        uint8_t v=readv(store,c,l,log,cur_w); (void)source; h ^= v; h *= 1099511628211ULL;
    }
    h ^= (uint64_t)cur_w; h *= 1099511628211ULL;
    h ^= (uint64_t)log->n; h *= 1099511628211ULL;
    return h;
}

static void src_init(Src*s,uint32_t source,uint32_t t0){
    memset(s,0,sizeof(*s)); s->source=source;
    s->w0 = frame_enc(t0) % LOCAL;
    s->cur_w = s->w0;
    encode(s->store,s->w0,source);
    s->digest = digest_state(s->store,&s->log,s->cur_w,s->source);
}

static int src_step(Src*s,uint32_t t){
    uint32_t w = frame_enc(t) % LOCAL;
    if(w != s->cur_w){ log_push(&s->log,(uint8_t)s->cur_w,(uint8_t)w); s->cur_w=w; }
    return verify(s->store,&s->log,s->cur_w,s->source);
}

int main(void){
    uint32_t pass=0, fail=0;
#define CHECK(d,c) do{ if(c){pass++; printf("  T: PASS - %s\n",d);} else {fail++; printf("  T: FAIL - %s\n",d);} }while(0)

    if(coeff_init()!=0){ printf("coeff init fail\n"); return 1; }
    CHECK("T0 frame_seek verify", geo_frame_seek_verify()==0);

    /* T1: alternate A,B,A,B every tick from different start ticks */
    {
        Src A,B; src_init(&A,0,0); src_init(&B,1,1);
        int ok=1;
        for(uint32_t t=0;t<WALK && ok;t++){
            if(!src_step(&A,t)) ok=0;
            if(!src_step(&B,t+720)) ok=0; /* different phase */
        }
        CHECK("T1 interleave A,B each tick (different phase) -> both lossless 144/144", ok);
        printf("     A log=%u events, B log=%u events\n", A.log.n, B.log.n);
    }

    /* T2: random-ish switch pattern, both must stay lossless */
    {
        Src A,B; src_init(&A,0,5); src_init(&B,1,77);
        int okA=1, okB=1;
        uint32_t ta=0, tb=0;
        /* deterministic switch pattern: A,A,B,A,B,B,A,... */
        uint32_t pat = 0xB6D59A3Cu; /* fixed bit pattern */
        for(uint32_t i=0;i<288;i++){
            int pickA = (int)((pat >> (i%32)) & 1u);
            if(i%32==31) pat = pat*1664525u + 1013904223u; /* deterministic LCG step */
            if(pickA){ if(!src_step(&A,ta++)) okA=0; }
            else     { if(!src_step(&B,tb++)) okB=0; }
        }
        CHECK("T2 deterministic switch pattern (288 steps) -> A lossless", okA);
        CHECK("T2 deterministic switch pattern (288 steps) -> B lossless", okB);
        CHECK("T2 both advanced", ta>0 && tb>0 && ta+tb==288);
        printf("     A steps=%u log=%u, B steps=%u log=%u\n", ta,A.log.n, tb,B.log.n);
    }

    /* T3: no cross-contamination - A's digest unchanged by B activity */
    {
        Src A,B; src_init(&A,0,10); src_init(&B,1,20);
        for(uint32_t t=0;t<30;t++) src_step(&A,t);
        uint64_t da = digest_state(A.store,&A.log,A.cur_w,A.source);
        for(uint32_t t=0;t<200;t++) src_step(&B,t); /* hammer B */
        uint64_t da2 = digest_state(A.store,&A.log,A.cur_w,A.source);
        CHECK("T3 A digest unchanged after B runs 200 steps", da==da2);
        CHECK("T3 A still lossless after B activity", verify(A.store,&A.log,A.cur_w,A.source));
        CHECK("T3 B lossless after 200 steps", verify(B.store,&B.log,B.cur_w,B.source));
    }

    /* T4: same timeline tick value used by both sources (different stores) */
    {
        Src A,B; src_init(&A,0,0); src_init(&B,1,0); /* same t0 */
        int ok=1;
        for(uint32_t t=0;t<100;t++){
            if(!src_step(&A,t)) ok=0;
            if(!src_step(&B,t)) ok=0; /* same tick */
        }
        /* digests must differ because payload differs by source */
        uint64_t da = digest_state(A.store,&A.log,A.cur_w,A.source);
        uint64_t db = digest_state(B.store,&B.log,B.cur_w,B.source);
        CHECK("T4 same tick, two sources both lossless", ok);
        CHECK("T4 same tick but different source payload -> different digest", da!=db);
    }

    printf("\nRESULTS: %u/%u PASS\n", pass, pass+fail);
    return fail?1:0;
}
