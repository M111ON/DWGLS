/* tools/kv_cache_dump.c — Dump real KV cache from model inference.
 *
 * Usage: kv_cache_dump <model.gguf> <prompt> <output.bin> [n_gen]
 *
 * Loads model, runs prompt, dumps KV state to binary file.
 * Output: raw bytes from llama_state_seq_get_data (opaque format).
 *
 * Build: gcc -O2 -Wall -I I:/llama/include -o build/kv_cache_dump tools/kv_cache_dump.c \
 *        I:/llama/llama-v040-bin-win-vulkan-x64/llama.dll \
 *        I:/llama/llama-v040-bin-win-vulkan-x64/ggml.dll \
 *        I:/llama/llama-v040-bin-win-vulkan-x64/ggml-base.dll \
 *        I:/llama/llama-v040-bin-win-vulkan-x64/ggml-cpu-x64.dll -lm -lpsapi
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <windows.h>
#include "llama.h"

int main(int argc, char **argv) {
    if (argc < 4) {
        printf("Usage: %s <model.gguf> <prompt> <output.bin> [n_gen]\n", argv[0]);
        return 1;
    }
    const char *model_path = argv[1];
    const char *prompt = argv[2];
    const char *out_path = argv[3];
    int n_gen = (argc >= 5) ? atoi(argv[4]) : 0;

    llama_backend_init();

    struct llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    struct llama_model *model = llama_model_load_from_file(model_path, mp);
    if (!model) { fprintf(stderr, "FAIL: model load\n"); return 1; }

    struct llama_context_params cp = llama_context_default_params();
    cp.n_ctx = 512;
    cp.n_batch = 128;
    struct llama_context *ctx = llama_init_from_model(model, cp);
    if (!ctx) { fprintf(stderr, "FAIL: ctx init\n"); return 1; }

    /* tokenize */
    const struct llama_vocab *vocab = llama_model_get_vocab(model);
    size_t cap = strlen(prompt) + 256;
    llama_token *tokens = (llama_token*)malloc(cap * sizeof(llama_token));
    int n_tok = llama_tokenize(vocab, prompt, (int32_t)strlen(prompt),
                               tokens, (int32_t)cap, true, true);
    if (n_tok <= 0) { fprintf(stderr, "FAIL: tokenize\n"); return 1; }
    fprintf(stderr, "prompt tokens: %d\n", n_tok);

    /* decode prompt */
    struct llama_batch batch = llama_batch_init(n_tok, 0, 1);
    for (int i = 0; i < n_tok; i++) {
        batch.token[batch.n_tokens] = tokens[i];
        batch.pos[batch.n_tokens] = i;
        batch.n_seq_id[batch.n_tokens] = 1;
        batch.seq_id[batch.n_tokens][0] = 0;
        batch.logits[batch.n_tokens] = (i == n_tok - 1) ? 1 : 0;
        batch.n_tokens++;
    }
    if (llama_decode(ctx, batch) != 0) { fprintf(stderr, "FAIL: decode\n"); return 1; }

    /* generate a few tokens to populate KV cache */
    if (n_gen > 0) {
        struct llama_sampler_chain_params sp = llama_sampler_chain_default_params();
        struct llama_sampler *smpl = llama_sampler_chain_init(sp);
        llama_sampler_chain_add(smpl, llama_sampler_init_temp(0.7f));
        llama_sampler_chain_add(smpl, llama_sampler_init_dist(42));
        llama_token cur = llama_sampler_sample(smpl, ctx, -1);
        for (int g = 0; g < n_gen; g++) {
            if (cur == llama_vocab_eos(vocab)) break;
            struct llama_batch b2 = llama_batch_init(1, 0, 1);
            b2.token[0] = cur; b2.pos[0] = n_tok + g;
            b2.n_seq_id[0] = 1; b2.seq_id[0][0] = 0; b2.logits[0] = 1; b2.n_tokens = 1;
            llama_decode(ctx, b2);
            llama_batch_free(b2);
            cur = llama_sampler_sample(smpl, ctx, -1);
        }
        llama_sampler_free(smpl);
    }

    /* dump KV state */
    size_t sz = llama_state_seq_get_size(ctx, 0);
    fprintf(stderr, "KV state size: %lu bytes (%.1f MB)\n", (unsigned long)sz, sz/1e6);
    void *buf = malloc(sz);
    size_t got = llama_state_seq_get_data(ctx, buf, sz, 0);
    fprintf(stderr, "got %lu bytes\n", (unsigned long)got);

    FILE *out = fopen(out_path, "wb");
    if (!out) { fprintf(stderr, "FAIL: output file\n"); return 1; }
    fwrite(buf, 1, got, out);
    fclose(out);
    fprintf(stderr, "Written to %s\n", out_path);

    llama_batch_free(batch);
    free(tokens); free(buf);
    llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
    return 0;
}