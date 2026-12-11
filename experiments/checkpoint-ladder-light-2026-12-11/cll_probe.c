/*
 * experiments/checkpoint-ladder-light-2026-12-11/cll_probe.c
 * Standalone probe: measure "light-first" at ring checkpoint ladder levels.
 * Modelled on tools/kv_cold_delta.c (same llama init, decode chunking, kvcb hold/spill/unspill).
 *
 * For checkpoints n in {10,30,120,360,1440}:
 *   - decode first n tokens, hold -> base (bytes)
 *   - spill first n token ids -> token-log (bytes)
 *   - fresh ctx, unspill+decode_at(0..n-1), hold -> memcmp vs base: BIT-EXACT?
 *   - record rebuild ms
 *
 * BUILD (from repo root), linking like kv-cold-delta in Makefile:
 *   gcc -O2 -Wall -Wextra -Wno-unused-parameter -Wno-format -I. -Iinclude -Icore -Icore/infra -no-pie \
 *     -I I:/llama/include -I core -o build/cll_probe.exe \
 *     experiments/checkpoint-ladder-light-2026-12-11/cll_probe.c \
 *     I:/llama/llama-v040-bin-win-vulkan-x64/llama.dll \
 *     I:/llama/llama-v040-bin-win-vulkan-x64/ggml.dll \
 *     I:/llama/llama-v040-bin-win-vulkan-x64/ggml-base.dll \
 *     I:/llama/llama-v040-bin-win-vulkan-x64/ggml-cpu-x64.dll -lm
 * RUN (with DLL dir on PATH):
 *   PATH="I:/llama/llama-v040-bin-win-vulkan-x64:$PATH" ./build/cll_probe.exe
 */
#include "llama.h"
#include "ggml-backend.h"
#include "kv_cold_base.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static const char *T_BASE =
    "<|im_start|>user\nWhat is the capital of France? Answer in one sentence.<|im_end|>\n"
    "<|im_start|>assistant\nThe capital of France is Paris.<|im_end|>\n";
static const char *T_S1 =
    "<|im_start|>user\nNow tell me one famous landmark there, one sentence.<|im_end|>\n"
    "<|im_start|>assistant\nThe Eiffel Tower is Paris's most famous landmark.<|im_end|>\n";
static const char *T_S2 =
    "<|im_start|>user\nWhat year was it built? One sentence.<|im_end|>\n"
    "<|im_start|>assistant\nThe Eiffel Tower was completed in 1889.<|im_end|>\n";

static struct llama_context *mk_ctx(struct llama_model *m, int n_ctx) {
    struct llama_context_params cp = llama_context_default_params();
    cp.n_ctx = n_ctx;
    cp.n_batch = 128;
    cp.no_perf = true;
    cp.type_k = GGML_TYPE_F16;
    cp.type_v = GGML_TYPE_F16;
    cp.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_DISABLED;
    return llama_init_from_model(m, cp);
}

static void decode_at(struct llama_context *ctx, const llama_token *toks, int32_t n, int32_t pos0) {
    for (int32_t off = 0; off < n; off += 128) {
        llama_batch b = llama_batch_init(128, 0, 1);
        int32_t k = n - off > 128 ? 128 : n - off;
        for (int32_t i = 0; i < k; i++) {
            b.token[i] = toks[off + i];
            b.pos[i] = pos0 + off + i;
            b.n_seq_id[i] = 1;
            b.seq_id[i][0] = 0;
            b.logits[i] = 1;
        }
        b.n_tokens = k;
        if (llama_decode(ctx, b)) {
            fprintf(stderr, "decode fail at off=%d\n", (int)off);
            llama_batch_free(b);
            exit(1);
        }
        llama_batch_free(b);
    }
}

static int32_t tokenize(const struct llama_vocab *vocab, const char *txt, int add_bos,
                        llama_token *out, int32_t cap) {
    int32_t n = llama_tokenize(vocab, txt, (int32_t)strlen(txt), out, cap, add_bos, true);
    if (n < 0) {
        fprintf(stderr, "tokenize fail\n");
        exit(1);
    }
    return n;
}

static long file_size_bytes(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fclose(f);
    return sz;
}

int main(int argc, char **argv) {
    const char *model_path = (argc > 1) ? argv[1] : "I:\\model\\Qwen2.5-0.5B-Instruct-Q8_0.gguf";
    const char *backend    = (argc > 2) ? argv[2] : "I:\\llama\\llama-v040-bin-win-vulkan-x64";

    /* Load backend (optional but mirrors kv_cold_delta style) */
    ggml_backend_load_all_from_path(backend);

    struct llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    struct llama_model *model = llama_model_load_from_file(model_path, mp);
    if (!model) {
        fprintf(stderr, "FAIL: model load: %s\n", model_path);
        return 1;
    }
    const struct llama_vocab *vocab = llama_model_get_vocab(model);
    int32_t n_vocab = llama_vocab_n_tokens(vocab);
    (void)n_vocab;

    const int n_ctx_target = 2048;
    /* Build a long token stream by repeating the triplet */
    llama_token toks[8192];
    int32_t total = 0;
    /* seed with base+s1+s2 once */
    {
        int32_t a = tokenize(vocab, T_BASE, 1, toks + total, (int32_t)(8192 - total));
        total += a;
        if (total < 8192) {
            int32_t b = tokenize(vocab, T_S1, 0, toks + total, (int32_t)(8192 - total));
            total += b;
        }
        if (total < 8192) {
            int32_t c = tokenize(vocab, T_S2, 0, toks + total, (int32_t)(8192 - total));
            total += c;
        }
    }
    /* repeat until we have >= 1500 or fill buffer */
    while (total < 1500 && total + 256 < 8192) {
        int32_t a = tokenize(vocab, T_BASE, 0, toks + total, (int32_t)(8192 - total));
        total += a;
        if (total >= 8192 || total + 2 >= 8192) break;
        int32_t b = tokenize(vocab, T_S1, 0, toks + total, (int32_t)(8192 - total));
        total += b;
        if (total >= 8192 || total + 2 >= 8192) break;
        int32_t c = tokenize(vocab, T_S2, 0, toks + total, (int32_t)(8192 - total));
        total += c;
    }
    printf("Token stream prepared: total=%d (cap buffer 8192), n_ctx_target=%d\n", total, n_ctx_target);
    printf("Model: %s\n", model_path);
    printf("\n");
    printf("| n (tokens) | base (B) | token-log (B) | ratio (base/log) | rebuild ms | exact |\n");
    printf("|---:|---:|---:|---:|---:|:---:|\n");

    const int checkpoints[] = {10, 30, 120, 360, 1440};
    const int nck = (int)(sizeof(checkpoints) / sizeof(checkpoints[0]));

    for (int ci = 0; ci < nck; ci++) {
        int n = checkpoints[ci];
        if (n <= 0) continue;
        if (n > n_ctx_target) {
            printf("| %d | - | - | - | - | SKIP (n > n_ctx_target=%d) |\n", n, n_ctx_target);
            continue;
        }
        if (n > total) {
            printf("| %d | - | - | - | - | SKIP (only %d tokens available) |\n", n, total);
            continue;
        }

        /* 1) decode n tokens, hold base */
        struct llama_context *ctxA = mk_ctx(model, n_ctx_target);
        if (!ctxA) {
            printf("| %d | - | - | - | - | SKIP (ctxA alloc failed) |\n", n);
            continue;
        }
        decode_at(ctxA, toks, n, 0);
        KVColdBase base;
        kvcb_init(&base);
        if (kvcb_hold(ctxA, 0, &base, n) != 0) {
            printf("| %d | - | - | - | - | FAIL (kvcb_hold) |\n", n);
            llama_free(ctxA);
            continue;
        }
        long base_bytes = (long)base.size;

        /* 2) spill token log (n tokens) to temp file */
        char tmp_base[512];
        char tmp_log[512];
        snprintf(tmp_base, sizeof(tmp_base), "build/cll_tmp_base_%d.kvcb", n);
        snprintf(tmp_log, sizeof(tmp_log), "build/cll_tmp_log_%d.kvd", n);
        if (kvcb_save(&base, tmp_base) != 0) {
            printf("| %d | %ld | - | - | - | FAIL (save tmp base) |\n", n, base_bytes);
            kvcb_clear(&base);
            llama_free(ctxA);
            continue;
        }
        if (kvcb_spill(toks, (uint32_t)n, 0, tmp_log) != 0) {
            printf("| %d | %ld | - | - | - | FAIL (spill log) |\n", n, base_bytes);
            kvcb_clear(&base);
            llama_free(ctxA);
            remove(tmp_base);
            continue;
        }
        long log_bytes = file_size_bytes(tmp_log);
        if (log_bytes < 0) log_bytes = 0;
        double ratio = (log_bytes > 0) ? ((double)base_bytes / (double)log_bytes) : 0.0;

        /* 3) fresh ctx, unspill + decode_at + hold, memcmp */
        struct llama_context *ctxB = mk_ctx(model, n_ctx_target);
        if (!ctxB) {
            printf("| %d | %ld | %ld | %.2fx | - | SKIP (ctxB alloc failed) |\n", n, base_bytes, log_bytes, ratio);
            kvcb_clear(&base);
            llama_free(ctxA);
            remove(tmp_base);
            remove(tmp_log);
            continue;
        }
        clock_t tb = clock();
        int32_t *dtoks = NULL;
        uint32_t nd = 0;
        int32_t sb = -1;
        int ok_unspill = (kvcb_unspill(&dtoks, &nd, &sb, tmp_log) == 0 && sb == 0 && (int)nd == n);
        if (ok_unspill) {
            decode_at(ctxB, dtoks, (int32_t)nd, 0);
        }
        KVColdBase rbase;
        kvcb_init(&rbase);
        int ok_hold = 0;
        if (ok_unspill) {
            ok_hold = (kvcb_hold(ctxB, 0, &rbase, n) == 0);
        }
        clock_t te = clock();
        double rebuild_ms = (double)(te - tb) * 1000.0 / (double)CLOCKS_PER_SEC;

        int exact = 0;
        if (ok_hold && rbase.size == base.size && base.blob && rbase.blob) {
            exact = (memcmp(rbase.blob, base.blob, base.size) == 0) ? 1 : 0;
        } else {
            exact = 0;
        }

        printf("| %d | %ld | %ld | %.2fx | %.0f | %s |\n",
               n, base_bytes, log_bytes, ratio, rebuild_ms,
               exact ? "YES" : "NO");

        free(dtoks);
        kvcb_clear(&rbase);
        kvcb_clear(&base);
        llama_free(ctxB);
        llama_free(ctxA);
        remove(tmp_base);
        remove(tmp_log);
    }

    printf("\nNotes: F16 KV, flash_attn disabled, CPU-only backend load attempted via backend_dir arg. n_ctx_target=%d. If a level is skipped, reason is in the table.\n", n_ctx_target);

    llama_model_free(model);
    return 0;
}
