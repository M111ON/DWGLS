// dwgls_user_mmap_linux.c — zero-copy user-buffer load (llama_model_init_from_user) on Linux.
// Serves tensor data straight from OUR mmap of the GGUF (no llama-side copy of the model),
// then generates with the NEW batch API (llama_batch_ext_* + llama_process).
// usage: probe model.gguf [prompt] [n_gen] [backend_dir] [ngl] [no_host]
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include "llama.h"
#include "ggml/gguf.h"
#include "ggml/ggml.h"

static double now(void){struct timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);return ts.tv_sec+ts.tv_nsec*1e-9;}
static struct gguf_context *G; static const uint8_t *BASE; static uint64_t DATA_OFF; static uint64_t HITS, MISS;

static void set_tensor(struct ggml_tensor *t, void *ud){
    (void)ud;
    const char *name = ggml_get_name(t);
    int64_t i = gguf_find_tensor(G, name);
    if (i < 0) { MISS++; return; }
    t->data = (void*)(BASE + DATA_OFF + gguf_get_tensor_offset(G, i));
    HITS++;
}
static long proc_kb(const char*key){
    FILE*f=fopen("/proc/self/status","r"); char l[256]; long v=0; size_t k=strlen(key);
    while(f&&fgets(l,sizeof l,f)){ if(!strncmp(l,key,k)){ sscanf(l+k,"%ld",&v);} }
    if(f)fclose(f); return v;
}

int main(int argc,char**argv){
    if(argc<2){printf("usage: %s model.gguf [prompt] [n_gen] [backend_dir] [ngl] [no_host]\n",argv[0]);return 2;}
    const char*path=argv[1];
    const char*prompt=argc>2?argv[2]:"The capital of France is";
    int ngen=argc>3?atoi(argv[3]):32;
    const char*backdir=argc>4?argv[4]:"/mnt/first/llama.cpp/llama-b13032";
    int ngl=argc>5?atoi(argv[5]):99;
    int no_host=argc>6?atoi(argv[6]):1;
    int fd=open(path,O_RDONLY); if(fd<0){perror("open");return 1;}
    struct stat st; fstat(fd,&st); size_t sz=st.st_size;
    BASE=mmap(NULL,sz,PROT_READ,MAP_PRIVATE,fd,0); if(BASE==MAP_FAILED){perror("mmap");return 1;}
    llama_backend_init();
    ggml_backend_load_all_from_path(backdir);
    struct gguf_init_params gp; gp.no_alloc=true; gp.ctx=NULL;
    G=gguf_init_from_file(path,gp); if(!G){printf("gguf_init FAILED\n");return 1;}
    DATA_OFF=gguf_get_data_offset(G);
    struct llama_model_params mp=llama_model_default_params();
    mp.n_gpu_layers=ngl; mp.no_host=no_host?true:false; mp.load_mode=LLAMA_LOAD_MODE_NONE;
    const char*lm=getenv("PROBE_LM");
    if(lm){ if(!strcmp(lm,"auto")) mp.load_mode=LLAMA_LOAD_MODE_AUTO; else if(!strcmp(lm,"mmap")) mp.load_mode=LLAMA_LOAD_MODE_MMAP; else if(!strcmp(lm,"mlock")) mp.load_mode=LLAMA_LOAD_MODE_MLOCK; else if(!strcmp(lm,"mmap_mlock")) mp.load_mode=LLAMA_LOAD_MODE_MMAP_MLOCK; }
    if(argc>7) mp.use_extra_bufts=(atoi(argv[7])!=0);
    struct llama_model*model;
    const char*pl=getenv("PROBE_LOAD");
    double t0=now();
    if(pl&&!strcmp(pl,"file")){ mp.load_mode=LLAMA_LOAD_MODE_AUTO; model=llama_model_load_from_file(path,mp); }
    else { model=llama_model_init_from_user(G,set_tensor,NULL,mp); }
    if(!model){printf("init_from_user FAILED\n");return 1;}
    double tload=now()-t0;
    printf("[init] mapped=%llu miss=%llu load=%.2fs ngl=%d no_host=%d\n",(unsigned long long)HITS,(unsigned long long)MISS,tload,ngl,no_host);
    const struct llama_vocab*vocab=llama_model_get_vocab(model);
    struct llama_context_params cp=llama_context_default_params();
    cp.n_ctx=4096; cp.n_batch=512; cp.no_perf=false;
    int nth=argc>8?atoi(argv[8]):0;
    if(nth>0){cp.n_threads=nth; cp.n_threads_batch=nth;}
    { const char*e;
      if((e=getenv("PROBE_FA"))) cp.flash_attn_type = (!strcmp(e,"1")?LLAMA_FLASH_ATTN_TYPE_ENABLED:(!strcmp(e,"0")?LLAMA_FLASH_ATTN_TYPE_DISABLED:LLAMA_FLASH_ATTN_TYPE_AUTO));
      if((e=getenv("PROBE_NB"))) cp.n_batch=(uint32_t)atoi(e);
      if((e=getenv("PROBE_NUB"))) cp.n_ubatch=(uint32_t)atoi(e);
      if((e=getenv("PROBE_NT"))){ cp.n_threads=atoi(e); cp.n_threads_batch=atoi(e); }
      printf("[ctx] fa=%d nb=%u nub=%u thr=%d\n",(int)cp.flash_attn_type,(unsigned)cp.n_batch,(unsigned)cp.n_ubatch,(int)cp.n_threads);
    }
    struct llama_context*ctx=llama_init_from_model(model,cp);
    if(!ctx){printf("llama_init_from_model FAILED\n");return 1;}

    int np=llama_tokenize(vocab,prompt,(int32_t)strlen(prompt),NULL,0,true,false);
    if(np<0) np=-np;
    llama_token*toks=malloc(sizeof(llama_token)*(np>0?np:1));
    np=llama_tokenize(vocab,prompt,(int32_t)strlen(prompt),toks,np,true,false);
    if(np<0){printf("tokenize failed %d\n",np);return 1;}
    struct llama_sampler*smpl=llama_sampler_chain_init(llama_sampler_chain_default_params());
    llama_sampler_chain_add(smpl,llama_sampler_init_greedy());

    struct llama_batch_ext*b=llama_batch_ext_init(ctx);
    if(!b){printf("batch_ext_init FAILED\n");return 1;}
    int last=-1;
    for(int i=0;i<np;i++){
        int idx=llama_batch_ext_add_token(b,0,toks[i]); if(idx<0){printf("add_token fail %d\n",idx);return 1;}
        llama_pos p=i; llama_batch_ext_set_pos(b,idx,&p);
        llama_batch_ext_set_output_logits(b,idx, i==np-1); last=idx;
    }
    double tg=now();
    if(llama_process(ctx,LLAMA_PROCESS_TYPE_DECODE,b)!=0){printf("prompt decode FAILED\n");return 1;}
    int n_out=0; char piece[256]; double tproc=0,tsamp=0,tpiece=0,tprep=0;
    const int nvocab=llama_vocab_n_tokens(vocab);
    const int greedy=(getenv("PROBE_GREEDY")!=NULL);
    for(int g=0;g<ngen;g++){
        double _a=now();
        llama_token tok;
        if(greedy){
            const float*lg=llama_get_logits_ith(ctx,last);
            int bi=0; float bv=lg[0];
            for(int i=1;i<nvocab;i++) if(lg[i]>bv){bv=lg[i];bi=i;}
            tok=(llama_token)bi;
        } else tok=llama_sampler_sample(smpl,ctx,last);
        double _b=now(); tsamp+=_b-_a;
        if(llama_vocab_is_eog(vocab,tok)) break;
        int n=llama_token_to_piece(vocab,tok,piece,sizeof piece,0,false);
        fwrite(piece,1,n,stdout); fflush(stdout);
        double _c=now(); tpiece+=_c-_b;
        llama_batch_ext_clear(b);
        int idx=llama_batch_ext_add_token(b,0,tok); llama_pos p=np+g;
        llama_batch_ext_set_pos(b,idx,&p); llama_batch_ext_set_output_logits(b,idx,true); last=idx;
        double _d=now(); tprep+=_d-_c;
        if(llama_process(ctx,LLAMA_PROCESS_TYPE_DECODE,b)!=0){printf("\ndecode FAILED at %d\n",g);break;}
        tproc+=now()-_d;
        n_out++;
    }
    fprintf(stderr,"[split] greedy=%d sample_ms=%.0f prep_ms=%.0f proc_ms=%.0f piece_ms=%.0f tokens=%d\n",greedy,tsamp*1e3,tprep*1e3,tproc*1e3,tpiece*1e3,n_out);
    double dt=now()-tg;
    printf("\n---\nngl=%d no_host=%d mapped=%llu miss=%llu load_s=%.2f gen_tokens=%d gen_s=%.2f tps=%.1f rss=%ldMB hwm=%ldMB\n",
        ngl,no_host,(unsigned long long)HITS,(unsigned long long)MISS,tload,n_out,dt,n_out/(dt>0?dt:1),
        proc_kb("VmRSS:")/1024, proc_kb("VmHWM:")/1024);
    llama_batch_ext_free(b); llama_sampler_free(smpl);
    llama_perf_context_print(ctx);
    llama_free(ctx); llama_model_free(model); gguf_free(G);
    return 0;
}