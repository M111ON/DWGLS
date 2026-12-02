// sv_text.h — glue: text -> sv_embed.dll (llama.cpp, Vulkan, F16 nomic v2-moe) -> SaVec (CUDA store).
// nvcc/MSVC side. No llama headers: sv_embed.dll is plain C ABI, bound at runtime (LoadLibrary).
// Only a normalised float[dim] (3 KB) crosses between the two GPU APIs.
#pragma once
#include <windows.h>
#include "saturn_topk.cuh"

#define SV_TXT_DLL          L"sv_embed.dll"
#define SV_TXT_BACKEND_DIR  L"I:\\llama\\llama-b12032-win-vulkan-x64"   // llama.dll / ggml-vulkan.dll live here

struct SvText {
    HMODULE h;
    int  (*dim)(void);
    int  (*init)(void);
    int  (*query)(const char *, float *);
    int  (*doc)(const char *, float *);
    void (*fin)(void);
};

static inline void svt_close(SvText *t) {
    if (!t || !t->h) return;
    if (t->fin) t->fin();
    FreeLibrary(t->h);
    memset(t, 0, sizeof *t);
}
// dim must equal the SV_EMB_DIM the dll was built with (checked here, not assumed)
static inline int svt_open(SvText *t, uint32_t dim) {
    if (!t) return SA_ERR_ARG;
    memset(t, 0, sizeof *t);
    SetDllDirectoryW(SV_TXT_BACKEND_DIR);
    t->h = LoadLibraryW(SV_TXT_DLL);
    if (!t->h) return SA_ERR_ARG;
    t->dim   = (int (*)(void))GetProcAddress(t->h, "sv_embed_dim");
    t->init  = (int (*)(void))GetProcAddress(t->h, "sv_embed_init");
    t->query = (int (*)(const char *, float *))GetProcAddress(t->h, "sv_embed_query");
    t->doc   = (int (*)(const char *, float *))GetProcAddress(t->h, "sv_embed_doc");
    t->fin   = (void (*)(void))GetProcAddress(t->h, "sv_embed_free");
    if (!t->dim || !t->init || !t->query || !t->doc || !t->fin || t->dim() != (int)dim) { FreeLibrary(t->h); memset(t, 0, sizeof *t); return SA_ERR_ARG; }
    if (t->init()) { FreeLibrary(t->h); memset(t, 0, sizeof *t); return SA_ERR_ARG; }
    return SA_OK;
}
// embed as document, then log + VRAM (sv_add). Embedding failure writes nothing.
static inline int svt_add(SvText *t, SaVec *v, uint64_t key, const char *text) {
    float e[SV_DIM_MAX];
    if (!t || !t->h || !text || t->doc(text, e)) return SA_ERR_ARG;
    return sv_add(v, key, e);
}
// embed as query, then GPU top-k. Returns hits (<=k) or <0.
static inline int svt_query(SvText *t, SaVec *v, const char *text, uint32_t k, uint64_t *keys, float *scores) {
    float q[SV_DIM_MAX];
    if (!t || !t->h || !text || t->query(text, q)) return SA_ERR_ARG;
    return sv_topk(v, q, k, keys, scores);
}
