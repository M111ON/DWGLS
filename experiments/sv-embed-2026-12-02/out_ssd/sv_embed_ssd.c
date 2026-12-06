// sv_embed.c — nomic-embed-text-v2-moe in-process (llama.cpp b12032, Vulkan dll)
// build: see build.bat ; self-test: sv_embed.exe "text" [out.txt]
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "llama.h"
#include "ggml-backend.h"

#ifdef _WIN32
#define SV_EMB_API __declspec(dllexport)   // สำหรับ build เป็น sv_embed.dll (C ABI ล้วน, nvcc/MSVC โหลดผ่าน LoadLibrary)
#else
#define SV_EMB_API
#endif

// ---- config -----------------------------------------------------------------
#define SV_EMB_MODEL_PATH   "I:/models/nomic-embed-text-v2-moe.f16.gguf"
#define SV_EMB_DIM          768          // เทียบกับ llama_model_n_embd ตอน init
#define SV_EMB_N_CTX        2048         // = -c ของ sidecar
#define SV_EMB_N_GPU_LAYERS 99           // = -ngl 99
#define SV_EMB_DEV          0            // index ของ Vulkan device
#define SV_EMB_BACKEND_DIR  "I:/llama/llama-b12032-win-vulkan-x64"
#define SV_EMB_WARM_ITERS   2
#define SV_EMB_PREFIX_Q     ""           // sidecar ไม่ใส่ prefix เอง; ตรงกับ log เดิมหรือไม่ ต้องเช็ก
#define SV_EMB_PREFIX_DOC   ""
#define SV_EMB_TXT_MAX      8192
// -----------------------------------------------------------------------------

static struct llama_model*       g_m;
static struct llama_context*     g_c;
static const struct llama_vocab* g_v;

static int embed_raw(const char* prefix, const char* text, float* out) {
    char buf[SV_EMB_TXT_MAX];
    int  n = snprintf(buf, sizeof buf, "%s%s", prefix, text);
    if (n <= 0 || n >= (int)sizeof buf) return -1;
    static llama_token tok[SV_EMB_N_CTX];
    int nt = llama_tokenize(g_v, buf, n, tok, SV_EMB_N_CTX, true, true);
    if (nt <= 0) return -2;                       // ยาวเกิน ctx → ปฏิเสธ ไม่ตัดเงียบ
    llama_memory_clear(llama_get_memory(g_c), true);
    if (llama_encode(g_c, llama_batch_get_one(tok, nt)) != 0) return -3;   // encoder-only model: encode ไม่ใช่ decode
    const float* e = llama_get_embeddings_seq(g_c, 0);
    if (!e) return -4;
    double s = 0;
    for (int i = 0; i < SV_EMB_DIM; i++) s += (double)e[i] * e[i];
    float inv = s > 0 ? (float)(1.0 / sqrt(s)) : 0.f;
    for (int i = 0; i < SV_EMB_DIM; i++) out[i] = e[i] * inv;
    return 0;
}

SV_EMB_API int sv_embed_dim(void) { return SV_EMB_DIM; }
SV_EMB_API int sv_embed_init(void) {
    ggml_backend_load_all_from_path(SV_EMB_BACKEND_DIR);  // dynamic backend: ชี้ไปโฟลเดอร์ที่มี ggml-vulkan.dll
    llama_backend_init();
    struct llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = SV_EMB_N_GPU_LAYERS;
    mp.main_gpu     = SV_EMB_DEV;
    mp.split_mode   = LLAMA_SPLIT_MODE_NONE;
    g_m = llama_model_load_from_file(SV_EMB_MODEL_PATH, mp);
    if (!g_m) return -1;
    if (llama_model_n_embd(g_m) != SV_EMB_DIM) {
        fprintf(stderr, "sv_embed: n_embd=%d != SV_EMB_DIM=%d\n", llama_model_n_embd(g_m), SV_EMB_DIM);
        return -2;
    }
    struct llama_context_params cp = llama_context_default_params();
    cp.n_ctx = cp.n_batch = cp.n_ubatch = SV_EMB_N_CTX;
    cp.embeddings = true;                          // pooling: ปล่อยค่า default = ตามโมเดล (เหมือน sidecar)
    g_c = llama_init_from_model(g_m, cp);
    if (!g_c) return -3;
    g_v = llama_model_get_vocab(g_m);
    float tmp[SV_EMB_DIM];
    for (int i = 0; i < SV_EMB_WARM_ITERS; i++) embed_raw(SV_EMB_PREFIX_Q, "warm up", tmp);
    return 0;
}

SV_EMB_API int sv_embed_query(const char* t, float out[SV_EMB_DIM]) { return embed_raw(SV_EMB_PREFIX_Q,   t, out); }
SV_EMB_API int sv_embed_doc  (const char* t, float out[SV_EMB_DIM]) { return embed_raw(SV_EMB_PREFIX_DOC, t, out); }

SV_EMB_API void sv_embed_free(void) {
    if (g_c) llama_free(g_c);
    if (g_m) llama_model_free(g_m);
    llama_backend_free();
    g_c = NULL; g_m = NULL;
}

#ifdef SV_EMBED_MAIN
#include <windows.h>
int main(int argc, char** argv) {
    LARGE_INTEGER f, a, b; QueryPerformanceFrequency(&f);
    if (sv_embed_init()) { fprintf(stderr, "init failed\n"); return 1; }
    const char* txt = argc > 1 ? argv[1] : "hello";
    float q[SV_EMB_DIM];
    int r = 0; double ms[20];
    for (int k = 0; k < 20; k++) {                 // วัด latency 20 รอบหลัง warm
        QueryPerformanceCounter(&a); r = sv_embed_query(txt, q); QueryPerformanceCounter(&b);
        ms[k] = (b.QuadPart - a.QuadPart) * 1000.0 / f.QuadPart;
    }
    for (int i = 0; i < 20; i++) for (int j = i + 1; j < 20; j++) if (ms[j] < ms[i]) { double t = ms[i]; ms[i] = ms[j]; ms[j] = t; }
    printf("rc=%d median_ms=%.2f min_ms=%.2f max_ms=%.2f\n", r, ms[10], ms[0], ms[19]);
    if (argc > 2) { FILE* o = fopen(argv[2], "w"); for (int i = 0; i < SV_EMB_DIM; i++) fprintf(o, "%.9g\n", q[i]); fclose(o); }
    sv_embed_free();
    return 0;
}
#endif

