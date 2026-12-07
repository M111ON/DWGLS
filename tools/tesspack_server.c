/* tools/tesspack_server.c — .tesspack HTTP inference server (OpenAI-compatible)
 * ═══════════════════════════════════════════════════════════════════════════
 * Minimal HTTP server that loads a model from .tesspack via mmap-only mode,
 * serves /v1/chat/completions and /v1/completions using the llama.cpp API.
 *
 * No source GGUF required. The .tesspack must contain an __gguf_header__
 * entry (created by tess_gguf_pack).
 *
 * BUILD: make tess-server
 * RUN:   ./build/tesspack_server <tesspack> [port] [dll_dir]
 *        env TESS_PORT  = port (default 8080)
 *        env TESS_NGPU  = GPU layers (default 0)
 * ═══════════════════════════════════════════════════════════════════════════ */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <ctype.h>
#include <errno.h>
#include <time.h>
#ifdef _WIN32
#include <windows.h>
#include <io.h>
#include <psapi.h>
#pragma comment(lib, "ws2_32.lib")
#pragma comment(lib, "psapi.lib")
typedef SOCKET sock_t;
#define SOCK_INVALID INVALID_SOCKET
#define sock_close(s) closesocket(s)
#else
#include <sys/socket.h>
#include <netinet/in.h>
#include <unistd.h>
#include <sys/mman.h>
#include <fcntl.h>
typedef int sock_t;
#define SOCK_INVALID (-1)
#define sock_close(s) close(s)
#endif
#include "llama.h"
#include "ggml-backend.h"
/* ggml.h's enum-typed ggml_type_size/blck_size win; suppress the header's
 * int-typed forward decls (would conflict). Same pattern as tesspack_llama_view.c. */
#define GGML_TYPE_SIZE_DECL
#include "../core/gguf_reader.h"
#include "../core/geo_tess_container.h"
#include "../core/tess_resolver.h"
#include "../core/breathe_commit.h"
#include "../core/tess_resolver.h"
#ifndef MAX_PATH
#define MAX_PATH 4096
#endif

/* ── per-tensor hook (shared with bridge) ── */
typedef struct {
    TESS_PackIndex *pi;
    uint32_t n_pack, n_zero, errors;
    uint64_t b_pack;
    double   ms_pack;
} TensorHook;

static int parse_layer_name(const char *name) {
    const char *p = strstr(name, "blk.");
    if (!p) return -1;
    return atoi(p + 4);
}
static int is_expert_tensor_name(const char *name) {
    return name && (strstr(name, "_exps.") != NULL || strstr(name, "_exps.weight") != NULL);
}

/* ── tesspack callback hook (per-tensor buffers, no full-body calloc) ── */
static int g_tess_n_gpu = 0;   /* 0 = CPU-only lazy path (VEH), >0 = committed (GPU) */
/* MoE selective scatter: per-layer expert mask cache (computed on first
 * expert tensor of that layer, applied immediately to every expert tensor). */
static uint64_t g_layer_mask[64];
static uint32_t g_layer_E[64];
static int      g_layer_mask_ready[64];
typedef struct { uint8_t **bufs; char **names; uint32_t n; uint32_t matched, missing; } TessHook;
static void provide_tess_tensor(struct ggml_tensor *t, void *ud) {
    TessHook *h = (TessHook *)ud;
    const char *name = ggml_get_name(t);
    size_t nb = ggml_nbytes(t);
    for (uint32_t i = 0; i < h->n; i++) {
        if (strcmp(h->names[i], name) != 0) continue;
        if (h->bufs[i]) { t->data = h->bufs[i]; h->matched++; return; }
    }
    size_t fbsz = nb ? nb : 1;
    uint8_t *fb;
    if (g_tess_n_gpu == 0) {
        fb = (uint8_t *)breathe_reserve(fbsz);   /* lazy commit (VEH) */
    } else {
#ifdef _WIN32
        fb = (uint8_t *)VirtualAlloc(NULL, fbsz, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
#else
        fb = (uint8_t *)calloc(fbsz, 1);
#endif
        if (fb) memset(fb, 0, fbsz);
    }
    if (fb) { t->data = fb; }
    h->missing++;
}

static uint32_t cell_size_of(enum ggml_type type) {
    static const uint32_t C[16] = {
        4, 2, 18, 20, 0, 0, 22, 24, 34, 36, 84, 110, 144, 176, 210, 292,
    };
    int idx = (int)type;
    if (idx < 0 || idx >= 16) return 0;
    return C[idx];
}

/* 32-byte aligned tensor buffer (TENSOR_ALIGNMENT) */
static uint8_t *tensor_alloc(size_t bsz) {
#ifdef _WIN32
    return (uint8_t *)_aligned_malloc(bsz ? bsz : 1, 32);
#else
    return (uint8_t *)aligned_alloc(32, bsz ? (bsz + 31) & ~31 : 32);
#endif
}

static double now_ms(void) {
#if defined(_WIN32)
    LARGE_INTEGER f, c;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&c);
    return (double)c.QuadPart * 1000.0 / (double)f.QuadPart;
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1e6;
#endif
}

static double rss_mb(void) {
#if defined(_WIN32)
    PROCESS_MEMORY_COUNTERS pmc;
    if (GetProcessMemoryInfo(GetCurrentProcess(), &pmc, sizeof(pmc)))
        return (double)pmc.WorkingSetSize / (1024.0 * 1024.0);
    return 0.0;
#else
    FILE *f = fopen("/proc/self/statm", "r");
    if (!f) return 0.0;
    long pages = 0;
    if (fscanf(f, "%ld", &pages) != 1) { fclose(f); return 0.0; }
    fclose(f);
    return (double)pages * 4096.0 / (1024.0 * 1024.0);
#endif
}

static unsigned long long file_size_path(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    if (fseek(f, 0, SEEK_END) != 0) { fclose(f); return 0; }
    long n = ftell(f);
    fclose(f);
    return n > 0 ? (unsigned long long)n : 0;
}

/* ── scatter-decode from pack (mmap-only) ── */
static int load_pack_tensor(TensorHook *h, const char *name, uint32_t cell_size,
                            uint64_t total_cells, uint8_t *dst) {
    TESS_PackIndex *pi = h->pi;
    /* ONION path first: F32/F16 raw entries (cid 0xFFFFFFFF, no scatter) */
    {
        const uint8_t *onion = NULL;
        uint32_t onion_sz = 0;
        if (tess_pack_find_onion(pi, name, &onion, &onion_sz) == 0) {
            uint64_t need = total_cells * (uint64_t)cell_size;
            if (onion_sz == need) {
                memcpy(dst, onion, onion_sz);
                h->b_pack += onion_sz;
                return 1;
            }
            return -5;
        }
    }
    uint32_t capo_count = 0;
    {
        const uint8_t *cur = pi->base + pi->index_offset;
        const uint8_t *end = pi->base + pi->file_sz;
        uint32_t nlen = (uint32_t)strlen(name);
        for (uint32_t i = 0; i < pi->n_capos; i++) {
            if (cur + 1 > end) break;
            uint8_t nl = *cur++;
            if (cur + nl + 16 > end) break;
            const uint8_t *np = cur;
            cur += nl;
            uint32_t cid = *(const uint32_t *)cur;
            cur += 16;
            if (nl == (uint8_t)nlen && memcmp(np, name, nlen) == 0) {
                if (cid + 1 > capo_count) capo_count = cid + 1;
            }
        }
    }
    if (capo_count == 0) return -1;
    uint64_t cells_left = total_cells;
    for (uint32_t c = 0; c < capo_count && cells_left > 0; c++) {
        TESS_CapoReader cr;
        if (tess_pack_get_capo_mmap(pi, &cr, name, c) != 0) return -2;
        uint32_t cells = (cells_left >= TESS_TOTAL_SLOTS)
                       ? TESS_TOTAL_SLOTS : (uint32_t)cells_left;
        uint8_t *dst_c = dst + (uint64_t)c * TESS_TOTAL_SLOTS * cell_size;
        uint32_t got = (uint32_t)tess_capo_load_range(&cr, 0, cells, dst_c);
        if (got != cells * cell_size) return -3;
        cells_left -= cells;
    }
    return (cells_left == 0) ? (int)capo_count : -4;
}

/* ── frame-granular handoff: demand-filled tensor pages ──
 * The capo views (pinned index cube) are resolved once per tensor; a page
 * fault de-scatters only the cells that page covers. The pack stays the only
 * owner of bytes; RAM holds a page-granular materialization that can be
 * decommitted (MoE graft) and refilled on the next touch. */
typedef struct {
    TessMultiCubeView mc;      /* pinned capo views (index cube), owned */
    uint32_t csz;              /* bytes per cell */
    uint64_t total_cells;
    const uint8_t *linear;     /* optional linear source (ONION / GGUF) */
    uint64_t linear_len;
    uint64_t errors;           /* unresolved cells -> reported fail-loud */
} FillCtx;

static void fill_tensor_page(void *ctx, void *page, size_t off, size_t len) {
    FillCtx *fc = (FillCtx *)ctx;
    uint8_t *dst = (uint8_t *)page;
    if (fc->linear) {
        size_t n = (off < fc->linear_len) ? len : 0;
        if (off + n > fc->linear_len) n = (size_t)(fc->linear_len - off);
        if (n) memcpy(dst, fc->linear + off, n);
        if (n < len) { memset(dst + n, 0, len - n); fc->errors++; }
        return;
    }
    size_t done = 0;
    while (done < len) {
        size_t byte = off + done;
        uint64_t cell = byte / fc->csz;
        uint32_t within = (uint32_t)(byte % fc->csz);
        size_t n = fc->csz - within;
        if (n > len - done) n = len - done;
        const uint8_t *p = (cell < fc->total_cells) ? tess_resolve_multi(&fc->mc, cell) : NULL;
        if (p) memcpy(dst + done, p + within, n);
        else { memset(dst + done, 0, n); fc->errors++; }
        done += n;
    }
}

/* ── demand regions, for idle-residency policy ──
 * Decommit between requests returns RSS to the pack-only floor; the next
 * request refills on demand (the refill cost is the price, measure it). */
typedef struct { uint8_t *base; size_t size; } DemandRegion;
static DemandRegion g_demand_regions[4096];
static int g_demand_n = 0;

/* ── llama CPU backend loader ── */
static void register_cpu_backend(const char *dir, int n_gpu) {
    char dll_path[1024];
    fprintf(stderr, "Loading backends from: %s\n", dir);

    /* Try loading CPU backends explicitly */
    const char *cpu_names[] = {"ggml-cpu.dll", "ggml-cpu-x64.dll", NULL};
    for (int i = 0; cpu_names[i]; i++) {
        snprintf(dll_path, sizeof(dll_path), "%s\\%s", dir, cpu_names[i]);
        ggml_backend_reg_t b = ggml_backend_load(dll_path);
        fprintf(stderr, "  load %s: %s\n", cpu_names[i], b ? "OK" : "FAIL");
    }

    /* Try Vulkan only if GPU offload requested (callback path needs host buffers) */
    if (n_gpu > 0) {
        snprintf(dll_path, sizeof(dll_path), "%s\\ggml-vulkan.dll", dir);
        ggml_backend_reg_t b = ggml_backend_load(dll_path);
        fprintf(stderr, "  load ggml-vulkan.dll: %s\n", b ? "OK" : "FAIL");
    } else {
        fprintf(stderr, "  skipping Vulkan (n_gpu=0, callback path)\n");
    }

    int nvulkan = 0, ncpu = 0;
    for (size_t i = 0; i < ggml_backend_reg_count(); i++) {
        const char *name = ggml_backend_reg_name(ggml_backend_reg_get(i));
        fprintf(stderr, "  backend[%zu]: %s\n", i, name);
        if (strstr(name, "vulkan") || strstr(name, "Vulkan")) nvulkan++;
        else ncpu++;
    }
    fprintf(stderr, "Backends: %d CPU, %d Vulkan\n", ncpu, nvulkan);
}

/* ── simple JSON string escaping for HTTP responses ── */
static void json_escape(char *dst, size_t cap, const char *src) {
    size_t di = 0;
    for (size_t i = 0; src[i] && di + 6 < cap; i++) {
        char c = src[i];
        if (c == '"' || c == '\\') { dst[di++] = '\\'; dst[di++] = c; }
        else if (c == '\n') { dst[di++] = '\\'; dst[di++] = 'n'; }
        else if (c == '\r') { dst[di++] = '\\'; dst[di++] = 'r'; }
        else if (c == '\t') { dst[di++] = '\\'; dst[di++] = 't'; }
        else { dst[di++] = c; }
    }
    dst[di] = '\0';
}

/* ── inference ── */
typedef struct {
    char *text;
    int   n_tokens;
    double prompt_ms, gen_ms;
} InferenceResult;

static int run_inference(struct llama_model *model, struct llama_context *ctx,
                         const char *prompt, int n_gen, InferenceResult *res) {
    struct llama_sampler_chain_params sparams = llama_sampler_chain_default_params();
    struct llama_sampler *smpl = llama_sampler_chain_init(sparams);
    llama_sampler_chain_add(smpl, llama_sampler_init_temp(0.7f));
    llama_sampler_chain_add(smpl, llama_sampler_init_dist(42));

    const struct llama_vocab *vocab = llama_model_get_vocab(model);
    size_t token_cap = strlen(prompt) + 256;
    llama_token *tokens = (llama_token *)malloc(token_cap * sizeof(*tokens));
    if (!tokens) return -1;
    int n_tokens = 0;

    n_tokens = llama_tokenize(vocab, prompt, (int32_t)strlen(prompt),
                               tokens, (int32_t)token_cap, true, true);
    if (n_tokens <= 0) { free(tokens); return -1; }
    fprintf(stderr, "TOKENIZE: n_prompt_tokens=%d\n", n_tokens);

    float t0 = (float)now_ms();
    struct llama_batch batch = llama_batch_init(n_tokens, 0, 1);
    for (int i = 0; i < n_tokens; i++) {
        batch.token[batch.n_tokens] = tokens[i];
        batch.pos[batch.n_tokens] = i;
        batch.n_seq_id[batch.n_tokens] = 1;
        batch.seq_id[batch.n_tokens][0] = 0;
        batch.logits[batch.n_tokens] = (i == n_tokens - 1) ? 1 : 0;
        batch.n_tokens++;
    }
    if (llama_decode(ctx, batch) != 0) {
        llama_batch_free(batch); free(tokens); return -2;
    }
    float prompt_end = (float)now_ms();
    res->prompt_ms = prompt_end - t0;

    if (getenv("TESS_LOGIT_HASH")) {
        const float *lg = llama_get_logits(ctx);
        int nv = llama_vocab_n_tokens(vocab);
        uint64_t h = 1469598103934665603ull;
        const uint8_t *pb = (const uint8_t *)lg;
        for (size_t b = 0; lg && b < (size_t)nv * sizeof(float); b++) { h ^= pb[b]; h *= 1099511628211ull; }
        int best = 0;
        for (int i = 1; lg && i < nv; i++) if (lg[i] > lg[best]) best = i;
        fprintf(stderr, "LOGITS prompt hash=%016llx argmax=%d\n", (unsigned long long)h, best);
    }

    size_t buf_cap = 8192;
    char *buf = (char *)malloc(buf_cap);
    size_t buf_len = 0;
    buf[0] = '\0';

    llama_token cur = llama_sampler_sample(smpl, ctx, -1);
    for (int g = 0; g < n_gen; g++) {
        if (cur == llama_vocab_eos(vocab)) break;
        char piece[256];
        int n = llama_token_to_piece(vocab, cur, piece, sizeof(piece) - 1, 0, true);
        if (n > 0) {
            piece[n] = '\0';
            if (buf_len + n + 1 > buf_cap) {
                buf_cap *= 2;
                buf = (char *)realloc(buf, buf_cap);
            }
            memcpy(buf + buf_len, piece, n);
            buf_len += n;
            buf[buf_len] = '\0';
        }
        llama_batch batch2 = llama_batch_init(1, 0, 1);
        batch2.token[0] = cur;
        batch2.pos[0] = n_tokens + g;
        batch2.n_seq_id[0] = 1;
        batch2.seq_id[0][0] = 0;
        batch2.logits[0] = 1;
        batch2.n_tokens = 1;
        llama_decode(ctx, batch2);
        llama_batch_free(batch2);
        cur = llama_sampler_sample(smpl, ctx, -1);
    }
    res->gen_ms = (float)now_ms() - prompt_end;
    res->text = buf;
    res->n_tokens = n_gen;

    llama_sampler_free(smpl);
    llama_batch_free(batch);
    free(tokens);
    return 0;
}

/* ── minimal HTTP server ── */
static int http_recv_full(sock_t fd, char *buf, int cap) {
    int total = 0;
    int want = -1;
    int header_end = -1;
    while (total < cap - 1) {
        int n = recv(fd, buf + total, cap - total - 1, 0);
        if (n <= 0) break;
        total += n;
        buf[total] = '\0';
        if (header_end < 0) {
            char *sep = strstr(buf, "\r\n\r\n");
            if (sep) {
                header_end = (int)(sep - buf) + 4;
                char *cl = strstr(buf, "Content-Length:");
                if (cl) want = atoi(cl + 15);
                if (want < 0) want = 0;
            }
        }
        if (header_end >= 0 && total >= header_end + want) break;
    }
    return total;
}

static void http_send(sock_t fd, const char *status, const char *ctype,
                      const char *body, int blen) {
    char hdr[1024];
    int hlen = snprintf(hdr, sizeof(hdr),
        "HTTP/1.1 %s\r\n"
        "Content-Type: %s\r\n"
        "Content-Length: %d\r\n"
        "Connection: close\r\n"
        "Access-Control-Allow-Origin: *\r\n"
        "\r\n", status, ctype, blen);
    send(fd, hdr, hlen, 0);
    if (blen > 0 && body) send(fd, body, blen, 0);
}

static char *json_get_string(const char *json, const char *key, char *val, int cap) {
    char pattern[128];
    snprintf(pattern, sizeof(pattern), "\"%s\"", key);
    const char *p = strstr(json, pattern);
    if (!p) return NULL;
    p = strchr(p + strlen(pattern), ':');
    if (!p) return NULL;
    p++;
    while (*p == ' ') p++;
    if (*p == '"') {
        p++;
        int i = 0;
        while (*p && *p != '"' && i < cap - 1) { val[i++] = *p++; }
        val[i] = '\0';
    } else {
        int i = 0;
        while (*p && *p != ',' && *p != '}' && i < cap - 1) { val[i++] = *p++; }
        val[i] = '\0';
    }
    return val;
}

static int json_get_int(const char *json, const char *key, int def) {
    char val[32];
    if (!json_get_string(json, key, val, sizeof(val))) return def;
    return atoi(val);
}

static char *extract_messages_content(const char *json, char *buf, int cap) {
    /* Try to find "content" field in the messages array */
    const char *p = strstr(json, "\"content\"");
    if (!p) {
        /* fallback: try "prompt" field */
        p = strstr(json, "\"prompt\"");
        if (!p) return NULL;
        p = strchr(p + 8, ':');
        if (!p) return NULL;
    } else {
        p = strchr(p + 9, ':');
        if (!p) return NULL;
    }
    p++;
    while (*p == ' ') p++;
    if (*p == '"') {
        p++;
        int i = 0;
        while (*p && *p != '"' && i < cap - 1) {
            if (*p == '\\' && p[1]) { p++; }
            buf[i++] = *p++;
        }
        buf[i] = '\0';
        return buf;
    }
    return NULL;
}

int main(int argc, char **argv) {
    const char *pack_path  = (argc > 1) ? argv[1] : NULL;
    int port               = (argc > 2) ? atoi(argv[2]) : 0;
    const char *dll_dir    = (argc > 3) ? argv[3] : "I:\\llama\\llama-v040-bin-win-vulkan-x64";
    const char *src_gguf   = (argc > 4) ? argv[4] : NULL;
    if (!port) { const char *ep = getenv("TESS_PORT"); port = ep ? atoi(ep) : 8080; }
    if (port < 1 || port > 65535) port = 8080;
    int n_gpu = 0;
    { const char *eg = getenv("TESS_NGPU"); if (eg) n_gpu = atoi(eg); }
    g_tess_n_gpu = n_gpu;
    if (!pack_path) { fprintf(stderr, "Usage: tesspack_server <tesspack> [port] [dll_dir] [source_gguf]\n"); return 1; }
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    breathe_register();   /* VEH: commit + fill reserved regions on first touch */

#ifdef _WIN32
    SetDllDirectoryA(dll_dir);
    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
#endif

    llama_backend_init();
    register_cpu_backend(dll_dir, n_gpu);

    /* ── open tesspack ── */
    TESS_PackIndex pi;
    if (tess_pack_open_mmap(&pi, pack_path) != 0) {
        fprintf(stderr, "FAIL: tesspack open %s\n", pack_path); return 1;
    }
    fprintf(stderr, "Pack: %s (%u capos, %.1f MB)\n",
            pack_path, pi.n_capos, (double)pi.file_sz / 1e6);

    /* ── extract embedded GGUF header ── */
    uint64_t hdr_sz = 0;
    const uint8_t *hdr_bytes = tess_pack_get_gguf_header(&pi, &hdr_sz);
    if (!hdr_bytes || hdr_sz == 0) {
        fprintf(stderr, "FAIL: no embedded GGUF header in pack\n");
        tess_pack_close(&pi); return 1;
    }
    fprintf(stderr, "Embedded header: %llu bytes\n", (unsigned long long)hdr_sz);

    /* ── parse header to get tensor metadata ──
     * tmp name carries PID: two server instances must never share one
     * model file (proven collision 2026-09-26: 2nd instance died at create). */
    char tmp_gguf[MAX_PATH];
#ifdef _WIN32
    unsigned long srv_pid = (unsigned long)GetCurrentProcessId();
#else
    unsigned long srv_pid = (unsigned long)getpid();
#endif
    snprintf(tmp_gguf, sizeof(tmp_gguf), "%s\\tesspack_server_%lu.tmp",
             getenv("TEMP") ? getenv("TEMP") : ".", srv_pid);
    FILE *tf = fopen(tmp_gguf, "wb");
    if (!tf) { fprintf(stderr, "FAIL: tmp create\n"); tess_pack_close(&pi); return 1; }
    fwrite(hdr_bytes, 1, (size_t)hdr_sz, tf);
    fclose(tf);

    struct gguf_init_params gip = { /*.no_alloc =*/ true, /*.ctx =*/ NULL };
    struct gguf_context *meta = gguf_init_from_file(tmp_gguf, gip);
    if (!meta) {
        fprintf(stderr, "FAIL: gguf_init_from_file on header\n");
        if (!getenv("TESS_KEEP_TEMP")) remove(tmp_gguf); tess_pack_close(&pi); return 1;
    }
    uint32_t n_tensors = gguf_get_n_tensors(meta);
    fprintf(stderr, "Tensors from header: %u\n", n_tensors);
    gguf_free(meta); meta = NULL;
    /* ── mmap source GGUF for fallback ── */
    struct gguf_context *src_meta = NULL;
    uint8_t *src_base = NULL;
    size_t src_sz = 0;
    if (src_gguf) {
        struct gguf_init_params sgip = { .no_alloc = true, .ctx = NULL };
        src_meta = gguf_init_from_file(src_gguf, sgip);
        if (src_meta) {
            FILE *sf = fopen(src_gguf, "rb");
            if (sf) { fseek(sf, 0, SEEK_END); src_sz = (size_t)ftell(sf); fclose(sf); }
#ifdef _WIN32
            HANDLE hf = CreateFileA(src_gguf, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
            if (hf != INVALID_HANDLE_VALUE) {
                HANDLE hm = CreateFileMapping(hf, NULL, PAGE_READONLY, 0, 0, NULL);
                if (hm) { src_base = (uint8_t *)MapViewOfFile(hm, FILE_MAP_READ, 0, 0, 0); }
            }
#else
            int fd = open(src_gguf, O_RDONLY);
            if (fd >= 0) { src_base = mmap(NULL, src_sz, PROT_READ, MAP_PRIVATE, fd, 0); close(fd); }
#endif
            if (src_base) {
                fprintf(stderr, "Source GGUF: %s (%.1f MB, %u tensors)\n",
                        src_gguf, src_sz / 1e6, gguf_get_n_tensors(src_meta));
            }
        }
    }

    /* ── parse embedded header into gguf_context (with ggml ctx) for callback model ── */
    struct ggml_context *meta_ctx = NULL;
    struct gguf_init_params gip2 = { .no_alloc = true, .ctx = &meta_ctx };
    struct gguf_context *gctx = gguf_init_from_file(tmp_gguf, gip2);
    if (!gctx) {
        fprintf(stderr, "FAIL: gguf_init_from_file on header\n");
        if (!getenv("TESS_KEEP_TEMP")) remove(tmp_gguf); tess_pack_close(&pi); return 1;
    }
    n_tensors = gguf_get_n_tensors(gctx);
    fprintf(stderr, "Tensors from header: %u\n", n_tensors);

    /* ── per-tensor buffers: scatter-decode from pack / src / zero (no full-body calloc) ── */
    double t0 = now_ms();
    uint8_t **tensor_bufs = (uint8_t **)calloc(n_tensors, sizeof(uint8_t *));
    char **tensor_names = (char **)calloc(n_tensors, sizeof(char *));
    if (!tensor_bufs || !tensor_names) {
        fprintf(stderr, "FAIL: OOM tensor arrays\n");
        gguf_free(gctx); if (!getenv("TESS_KEEP_TEMP")) remove(tmp_gguf); tess_pack_close(&pi); return 1;
    }
    uint32_t n_from_pack = 0, n_from_source = 0, n_from_zero = 0;
    for (uint32_t i = 0; i < n_tensors; i++) {
        const char *name = gguf_get_tensor_name(gctx, i);

        uint64_t tsz = gguf_get_tensor_size(gctx, i);
        int ttype = gguf_get_tensor_type(gctx, i);
        uint32_t csz = cell_size_of((enum ggml_type)ttype);
        if (csz == 0) csz = 1;
        uint64_t total_cells = (csz == 0) ? 0 : tsz / csz;

        tensor_names[i] = strdup(name);
        size_t bsz = tsz ? (size_t)tsz : 1;
        uint8_t *buf = NULL;
        int packed = 0;
        if (csz != 0 && total_cells * csz == tsz && total_cells > 0) {
            /* Count capos */
            uint32_t capo_count = 0;
            {
                const uint8_t *cur = pi.base + pi.index_offset;
                const uint8_t *end = pi.base + pi.file_sz;
                uint32_t nlen = (uint32_t)strlen(name);
                for (uint32_t j = 0; j < pi.n_capos; j++) {
                    if (cur + 1 > end) break;
                    uint8_t nl = *cur++;
                    if (cur + nl + 16 > end) break;
                    const uint8_t *np = cur;
                    cur += nl;
                    uint32_t cid = *(const uint32_t *)cur;
                    cur += 16;
                    if (nl == (uint8_t)nlen && memcmp(np, name, nlen) == 0) {
                        if (cid + 1 > capo_count) capo_count = cid + 1;
                    }
                }
            }
            if (capo_count == 0) capo_count = 1;

            /* ONION path first: F32/F16 raw entries (cid 0xFFFFFFFF, no scatter) */
            {
                const uint8_t *onion = NULL;
                uint32_t onion_sz = 0;
                if (tess_pack_find_onion(&pi, name, &onion, &onion_sz) == 0 &&
                    onion_sz == total_cells * (uint64_t)csz) {
                    buf = tensor_alloc(bsz);
                    if (buf) { memcpy(buf, onion, onion_sz); n_from_pack++; packed = 1; }
                }
            }

            /* Scatter path: demand-filled pages, capo views pinned once. */
            if (!packed) {
                TessMultiCubeView mc;
                mc.n_caps = capo_count;
                mc.cell_size = csz;
                mc.total_cells = total_cells;
                mc.caps = (TessCubeView *)calloc(capo_count, sizeof(TessCubeView));
                int ok = (mc.caps != NULL);
                for (uint32_t c = 0; ok && c < capo_count; c++) {
                    TESS_CapoReader cr;
                    if (tess_pack_get_capo_mmap(&pi, &cr, name, c) == 0) {
                        mc.caps[c].base = cr.cube_data;
                        mc.caps[c].cell_size = cr.cell_size;
                        mc.caps[c].n_cells = cr.n_elems;
                        mc.caps[c].capo_id = c;
                    } else ok = 0;
                }
                /* every capo present and the cube set covers the tensor */
                if (ok && (uint64_t)capo_count * TESS_TOTAL_SLOTS >= total_cells) {
                    FillCtx *fc = (FillCtx *)calloc(1, sizeof(FillCtx));
                    if (fc) {
                        fc->mc = mc;   /* pinned index cube, owned by fc */
                        fc->csz = csz;
                        fc->total_cells = total_cells;
                        buf = (uint8_t *)breathe_reserve_fill(bsz, fill_tensor_page, fc);
                        if (buf) {
                            n_from_pack++; packed = 1;
                            if (g_demand_n < 4096) {
                                g_demand_regions[g_demand_n].base = buf;
                                g_demand_regions[g_demand_n].size = bsz;
                                g_demand_n++;
                            }
                        }
                        else { free(fc); free(mc.caps); }
                    } else free(mc.caps);
                } else free(mc.caps);
            }
        }
        if (!packed) {
            buf = tensor_alloc(bsz);
            if (buf && bsz > 0) memset(buf, 0, bsz);
            int found_src = 0;
            if (buf && src_base && src_meta) {
                uint32_t nsrc = gguf_get_n_tensors(src_meta);
                for (uint32_t si = 0; si < nsrc; si++) {
                    if (strcmp(gguf_get_tensor_name(src_meta, si), name) == 0) {
                        uint64_t src_off = gguf_get_data_offset(src_meta) + gguf_get_tensor_offset(src_meta, si);
                        if (src_off + tsz <= src_sz) {
                            memcpy(buf, src_base + src_off, (size_t)tsz);
                            n_from_source++;
                        }
                        found_src = 1;
                        break;
                    }
                }
            }
            if (!found_src) n_from_zero++;
        }
        if (!buf) { fprintf(stderr, "FAIL: OOM tensor %s\n", name);
            gguf_free(gctx); if (!getenv("TESS_KEEP_TEMP")) remove(tmp_gguf); tess_pack_close(&pi); return 1; }
        tensor_bufs[i] = buf;

        /* selective scatter: for MoE expert tensors, decommit unfired slices
         * immediately (peak RSS stays low) using a per-layer mask. */
        if (strstr(name, "exps") != NULL) {
            int L = parse_layer_name(name);
            if (L >= 0 && L < 64) {
                /* compute mask on first expert tensor of this layer */
                if (!g_layer_mask_ready[L]) {
                    uint32_t E = 0;
                    const int64_t *ne = gguf_get_tensor_ne(gctx, i);
                    for (int d = GGML_MAX_DIMS - 1; d >= 0; d--) {
                        if (ne[d] != 1) { E = (uint32_t)ne[d]; break; }
                    }
                    if (E >= 2 && E <= 64 && tsz % E == 0) {
                        g_layer_E[L] = E;
                        /* find bias buffer if already loaded */
                        const uint8_t *bias_buf = NULL;
                        char want_bias[64];
                        snprintf(want_bias, sizeof(want_bias), "blk.%d.exp_probs_b.bias", L);
                        for (uint32_t k = 0; k < n_tensors; k++) {
                            if (tensor_bufs[k] && tensor_names[k] &&
                                strcmp(tensor_names[k], want_bias) == 0) {
                                bias_buf = tensor_bufs[k]; break;
                            }
                        }
                        uint64_t sl = tsz / E;
                        uint64_t mask = 0, used = 0;
                        const char *ek = getenv("TESS_MOE_K");
                        uint32_t K = ek ? (uint32_t)atoi(ek) : 0;
                        if (K == 0) K = (E >= 4) ? 4 : E;
                        if (K > E) K = E;
                        for (uint32_t r = 0; r < K; r++) {
                            int bi = -1; double best = 0; int have = 0;
                            for (uint32_t e = 0; e < E; e++) {
                                if (used & (1ull << e)) continue;
                                double key;
                                if (bias_buf) key = (double)((const float *)bias_buf)[e];
                                else {
                                    const uint8_t *p = buf + e * sl;
                                    uint64_t acc = 0; uint64_t head = sl > 4096 ? 4096 : sl;
                                    for (uint64_t b = 0; b < head; b++) acc += p[b];
                                    key = (double)acc;
                                }
                                if (!have || key > best) { best = key; bi = (int)e; have = 1; }
                            }
                            if (bi < 0) break;
                            used |= 1ull << bi;
                            mask |= 1ull << bi;
                        }
                        if (mask == 0) mask = (E >= 64) ? ~0ull : ((1ull << E) - 1);
                        g_layer_mask[L] = mask;
                        g_layer_mask_ready[L] = 1;
                        fprintf(stderr, "MoE layer %d: E=%u K=%u mask=%08llX (selective scatter)\n",
                                L, E, K, (unsigned long long)mask);
                    }
                }
                /* VEH lazy commit handles selective scatter: unfired slices'
                 * pages are never touched during scatter (memcpy skipped below
                 * is not possible; instead pages commit on first read, zeroed
                 * by the OS). Do NOT decommit — stock MoE kernel reads unfired
                 * slices (masked afterward) and PAGE_NOACCESS would crash. */
            }
        }
    }
    double assemble_ms = now_ms() - t0;
    fprintf(stderr, "Buffers: from_pack=%u from_source=%u from_zero=%u %.0f ms (no full-body calloc)\n",
            n_from_pack, n_from_source, n_from_zero, assemble_ms);

    /* ── MoE expert graft: optional static top-K commit (env TESS_MOE_K) ── */
    {
        const char *ek = getenv("TESS_MOE_K");
        int moe_k = ek ? atoi(ek) : 0;
        if (moe_k > 0) {
            /* find max layer */
            int max_layer = -1;
            for (uint32_t i = 0; i < n_tensors; i++) {
                if (!is_expert_tensor_name(tensor_names[i])) continue;
                int L = parse_layer_name(tensor_names[i]);
                if (L > max_layer) max_layer = L;
            }
            uint64_t total_saved = 0;
            for (int L = 0; L <= max_layer; L++) {
                /* find reference expert tensor (prefer gate) for this layer */
                int ref_idx = -1;
                for (uint32_t i = 0; i < n_tensors; i++) {
                    if (parse_layer_name(tensor_names[i]) != L) continue;
                    if (!is_expert_tensor_name(tensor_names[i])) continue;
                    if (strstr(tensor_names[i], "gate")) { ref_idx = (int)i; break; }
                }
                if (ref_idx < 0) {
                    for (uint32_t i = 0; i < n_tensors; i++) {
                        if (parse_layer_name(tensor_names[i]) != L) continue;
                        if (is_expert_tensor_name(tensor_names[i])) { ref_idx = (int)i; break; }
                    }
                }
                if (ref_idx < 0) continue;
                uint64_t tsz = (uint64_t)gguf_get_tensor_size(gctx, (uint32_t)ref_idx);
                /* E from dims */
                const int64_t *ne = gguf_get_tensor_ne(gctx, (uint32_t)ref_idx);
                uint32_t E = 0;
                for (int d = GGML_MAX_DIMS - 1; d >= 0; d--) {
                    if (ne[d] != 1) { E = (uint32_t)ne[d]; break; }
                }
                if (E == 0) continue;
                if (E < 2 || E > 64 || tsz % E != 0) continue;
                uint64_t sl = tsz / E;
                uint32_t K = (uint32_t)moe_k;
                if (K > E) K = E;

                /* find bias buffer for this layer */
                const uint8_t *bias_buf = NULL;
                char want_bias[64];
                snprintf(want_bias, sizeof(want_bias), "blk.%d.exp_probs_b.bias", L);
                for (uint32_t i = 0; i < n_tensors; i++) {
                    if (strcmp(tensor_names[i], want_bias) == 0) { bias_buf = tensor_bufs[i]; break; }
                }

                /* compute mask */
                uint64_t mask = 0;
                uint64_t used = 0;
                for (uint32_t r = 0; r < K; r++) {
                    int bi = -1;
                    double best = 0;
                    int have = 0;
                    for (uint32_t e = 0; e < E; e++) {
                        if (used & (1ull << e)) continue;
                        double key;
                        if (bias_buf) key = (double)((const float *)bias_buf)[e];
                        else {
                            const uint8_t *p = tensor_bufs[ref_idx] + e * sl;
                            uint64_t acc = 0; uint64_t head = sl > 4096 ? 4096 : sl;
                            for (uint64_t b = 0; b < head; b++) acc += p[b];
                            key = (double)acc;
                        }
                        if (!have || key > best) { best = key; bi = (int)e; have = 1; }
                    }
                    if (bi < 0) break;
                    used |= 1ull << bi;
                    mask |= 1ull << bi;
                }
                if (mask == 0) mask = (E >= 64) ? ~0ull : ((1ull << E) - 1);

                fprintf(stderr, "MoE layer %d: E=%u K=%u mask=%08llX\n", L, E, K, (unsigned long long)mask);

                /* apply: guard unfired slices */
                for (uint32_t ti = 0; ti < n_tensors; ti++) {
                    if (parse_layer_name(tensor_names[ti]) != L) continue;
                    if (!is_expert_tensor_name(tensor_names[ti])) continue;
                    uint64_t tsz2 = (uint64_t)gguf_get_tensor_size(gctx, ti);
                    if (tsz2 % E != 0) continue;
                    uint64_t sl2 = tsz2 / E;
                    uint8_t *buf = tensor_bufs[ti];
                    for (uint32_t e = 0; e < E; e++) {
                        if (mask & (1ull << e)) continue;
                        uint8_t *st = buf + e * sl2;
                        uint8_t *en = st + sl2;
                        uintptr_t ps = ((uintptr_t)st + 4095) & ~(uintptr_t)4095;
                        uintptr_t pe = (uintptr_t)en & ~(uintptr_t)4095;
                        if (pe <= ps) continue;
                        breathe_decommit((void *)ps, (size_t)(pe - ps));
                        total_saved += (pe - ps);
                    }
                }
            }
            fprintf(stderr, "MoE graft: decommitted ~%.1f MB of unfired expert slices\n", total_saved / 1e6);
        }
    }

    /* ── callback load (no assembled temp GGUF) ── */
    TessHook thook;
    memset(&thook, 0, sizeof(thook));
    thook.bufs = tensor_bufs;
    thook.names = tensor_names;
    thook.n = n_tensors;

    t0 = now_ms();
    struct llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = n_gpu;
    mp.no_host = true; /* callback pointers are host buffers, not Vulkan_Host staging */
    struct llama_model *model = llama_model_init_from_user(gctx, provide_tess_tensor, &thook, mp);
    double load_ms = now_ms() - t0;
    fprintf(stderr, "Callback model load: matched=%u missing=%u %.0f ms\n",
            thook.matched, thook.missing, load_ms);
    if (!model) {
        fprintf(stderr, "FAIL: llama_model_init_from_user\n");
        if (!getenv("TESS_KEEP_TEMP")) remove(tmp_gguf); tess_pack_close(&pi); return 1;
    }
    fprintf(stderr, "Model loaded in %.0f ms (callback, no full GGUF)\n", load_ms);
    fprintf(stderr, "RSS: %.1f MB\n", rss_mb());

    /* ── create context for inference ── */
    struct llama_context_params cparams = llama_context_default_params();
    cparams.n_batch = 128;
    cparams.n_ctx   = 256;
    {
        const char *ec = getenv("TESS_CTX");
        if (ec && *ec) {
            long v = strtol(ec, NULL, 10);
            if (v >= 256 && v <= 131072) cparams.n_ctx = (uint32_t)v;
        }
        const char *eb = getenv("TESS_BATCH");
        if (eb && *eb) {
            long v = strtol(eb, NULL, 10);
            if (v >= 1 && v <= 131072) cparams.n_batch = (uint32_t)v;
        }
    }
    fprintf(stderr, "Context config: n_ctx=%u n_batch=%u\n",
            cparams.n_ctx, cparams.n_batch);
    struct llama_context *ctx = llama_init_from_model(model, cparams);
    if (!ctx) {
        fprintf(stderr, "FAIL: llama_init_from_model\n");
        llama_model_free(model);
        if (!getenv("TESS_KEEP_TEMP")) remove(tmp_gguf); tess_pack_close(&pi); return 1;
    }

    /* ── optional LoRA sidecar: adapter path in parallel, base weights untouched ── */
    struct llama_adapter_lora *lora = NULL;
    {
        const char *lora_path = getenv("TESS_LORA");
        if (lora_path && *lora_path) {
            lora = llama_adapter_lora_init(model, lora_path);
            if (!lora) {
                fprintf(stderr, "FAIL: llama_adapter_lora_init %s\n", lora_path);
                llama_free(ctx); llama_model_free(model);
                if (!getenv("TESS_KEEP_TEMP")) remove(tmp_gguf); tess_pack_close(&pi); return 1;
            }
            float lora_scale = 1.0f;
            { const char *es = getenv("TESS_LORA_SCALE"); if (es && *es) lora_scale = (float)atof(es); }
            if (llama_set_adapters_lora(ctx, &lora, 1, &lora_scale) != 0) {
                fprintf(stderr, "FAIL: llama_set_adapters_lora\n");
                llama_adapter_lora_free(lora);
                llama_free(ctx); llama_model_free(model);
                if (!getenv("TESS_KEEP_TEMP")) remove(tmp_gguf); tess_pack_close(&pi); return 1;
            }
            fprintf(stderr, "LoRA sidecar: %s (base weights untouched)\n", lora_path);
        }
    }

    /* ── start HTTP server ── */
    sock_t server_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (server_fd == SOCK_INVALID) { fprintf(stderr, "FAIL: socket\n"); return 1; }
    int opt = 1;
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, (const char *)&opt, sizeof(opt));
    struct sockaddr_in addr;
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = INADDR_ANY;
    addr.sin_port = htons((uint16_t)port);
    if (bind(server_fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        fprintf(stderr, "FAIL: bind port %d\n", port); return 1;
    }
    listen(server_fd, 8);
    fprintf(stderr, "tesspack_server listening on http://localhost:%d\n", port);
    fprintf(stderr, "  POST /v1/chat/completions  (OpenAI-compatible)\n");
    fprintf(stderr, "  POST /v1/completions       (text completion)\n");
    fprintf(stderr, "  GET  /health               (health check)\n");

    /* ── serve forever ── */
    while (1) {
        sock_t client = accept(server_fd, NULL, NULL);
        if (client == SOCK_INVALID) continue;

        const int req_cap = 8 * 1024 * 1024;
        char *req_buf = (char *)malloc((size_t)req_cap);
        if (!req_buf) { sock_close(client); continue; }
        int nread = http_recv_full(client, req_buf, req_cap);
        if (nread <= 0) { free(req_buf); sock_close(client); continue; }
        req_buf[nread] = '\0';

        /* parse method + path */
        char method[16] = "", path[256] = "";
        sscanf(req_buf, "%15s %255s", method, path);

        /* health check */
        if (strcmp(method, "GET") == 0 && strcmp(path, "/health") == 0) {
            http_send(client, "200 OK", "application/json",
                      "{\"status\":\"ok\"}", 14);
            free(req_buf); sock_close(client); continue;
        }

        /* CORS preflight */
        if (strcmp(method, "OPTIONS") == 0) {
            http_send(client, "204 No Content",
                      "text/plain", "", 0);
            free(req_buf); sock_close(client); continue;
        }

        /* completion endpoints */
        int is_chat = (strstr(path, "chat/completions") != NULL);
        int is_comp = (strstr(path, "/completions") != NULL && !is_chat);
        if (strcmp(method, "POST") != 0 || (!is_chat && !is_comp)) {
            http_send(client, "404 Not Found", "application/json",
                      "{\"error\":\"not found\"}", 22);
            free(req_buf); sock_close(client); continue;
        }

        /* find body (after \r\n\r\n) */
        char *body = strstr(req_buf, "\r\n\r\n");
        if (!body) { sock_close(client); continue; }
        body += 4;

        /* extract prompt */
        size_t prompt_cap = (size_t)nread + 1;
        char *prompt = (char *)malloc(prompt_cap);
        if (!prompt || !extract_messages_content(body, prompt, (int)prompt_cap)) {
            free(prompt);
            http_send(client, "400 Bad Request", "application/json",
                      "{\"error\":\"no prompt/content\"}", 28);
            sock_close(client); continue;
        }
        int n_gen = json_get_int(body, "max_tokens", 128);
        if (n_gen < 1) n_gen = 1;
        if (n_gen > 2048) n_gen = 2048;

        fprintf(stderr, "REQUEST: prompt=%d chars, max_tokens=%d\n",
                (int)strlen(prompt), n_gen);

        /* run inference (guarded: MoE K-mode may PAGE_NOACCESS unfired experts) */
        llama_memory_clear(llama_get_memory(ctx), false);
        InferenceResult ires;
        memset(&ires, 0, sizeof(ires));
        int rc = run_inference(model, ctx, prompt, n_gen, &ires);
        if (rc != 0) {
            char err[256];
            snprintf(err, sizeof(err), "{\"error\":\"inference failed rc=%d\"}", rc);
            http_send(client, "500 Internal Server Error", "application/json",
                      err, (int)strlen(err));
            free(prompt);
            sock_close(client); continue;
        }
        fprintf(stderr, "  prompt eval %.0f ms | gen %d tok in %.0f ms\n",
                ires.prompt_ms, ires.n_tokens, ires.gen_ms);

        /* build JSON response */
        char escaped[8192];
        json_escape(escaped, sizeof(escaped), ires.text ? ires.text : "");

        char resp[16384];
        int rlen;
        if (is_chat) {
            rlen = snprintf(resp, sizeof(resp),
                "{\"id\":\"tess-%llu\",\"object\":\"chat.completion\","
                "\"created\":%lld,\"model\":\"tesspack\","
                "\"choices\":[{\"index\":0,\"message\":{\"role\":\"assistant\","
                "\"content\":\"%s\"},\"finish_reason\":\"stop\"}],"
                "\"usage\":{\"prompt_tokens\":%d,\"completion_tokens\":%d,"
                "\"total_tokens\":%d}}",
                (unsigned long long)time(NULL),
                (long long)time(NULL), escaped,
                (int)strlen(prompt) / 4, ires.n_tokens,
                (int)strlen(prompt) / 4 + ires.n_tokens);
        } else {
            rlen = snprintf(resp, sizeof(resp),
                "{\"id\":\"tess-%llu\",\"object\":\"text_completion\","
                "\"created\":%lld,\"model\":\"tesspack\","
                "\"choices\":[{\"text\":\"%s\",\"index\":0,"
                "\"finish_reason\":\"stop\"}],"
                "\"usage\":{\"prompt_tokens\":%d,\"completion_tokens\":%d,"
                "\"total_tokens\":%d}}",
                (unsigned long long)time(NULL),
                (long long)time(NULL), escaped,
                (int)strlen(prompt) / 4, ires.n_tokens,
                (int)strlen(prompt) / 4 + ires.n_tokens);
        }
        http_send(client, "200 OK", "application/json", resp, rlen);

        if (getenv("TESS_IDLE_DECOMMIT")) {
            double before = rss_mb();
            for (int d = 0; d < g_demand_n; d++)
                breathe_decommit(g_demand_regions[d].base, g_demand_regions[d].size);
            fprintf(stderr, "Idle decommit: %.1f -> %.1f MB\n", before, rss_mb());
        }
        if (getenv("TESS_PACK_DISCARD")) {
            /* reel: keep the pack mapping pinned (pointers stay valid), drop its
             * clean file-backed pages from the working set; the next read
             * refaults from the OS file cache. */
            double before = rss_mb();
            size_t chunk = (size_t)256 << 20;
            for (uint64_t off = 0; off < pi.file_sz; off += chunk) {
                size_t n = (size_t)(pi.file_sz - off);
                if (n > chunk) n = chunk;
                breathe_discard(pi.base + off, n);
            }
            fprintf(stderr, "Pack discard: %.1f -> %.1f MB\n", before, rss_mb());
        }
        if (getenv("TESS_IDLE_TRIM")) {
            /* trim the whole idle working set (pack cache included); pages are
             * clean and refault on demand, so this trades the next request's
             * first-touch cost for idle RSS. */
            double before = rss_mb();
#ifdef _WIN32
            EmptyWorkingSet(GetCurrentProcess());
#endif
            fprintf(stderr, "Idle trim: %.1f -> %.1f MB\n", before, rss_mb());
        }
        free(ires.text);
        free(prompt);
        free(req_buf);
        sock_close(client);
    }

    llama_free(ctx);
    if (lora) llama_adapter_lora_free(lora);
    llama_model_free(model);
    if (!getenv("TESS_KEEP_TEMP")) remove(tmp_gguf);
    if (src_meta) gguf_free(src_meta);
    if (src_base) {
#ifdef _WIN32
        UnmapViewOfFile(src_base);
#else
        munmap(src_base, src_sz);
#endif
    }
    tess_pack_close(&pi);
    return 0;
}
