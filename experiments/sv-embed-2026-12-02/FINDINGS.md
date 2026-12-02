# sv-embed-2026-12-02 — nomic v2-moe in-process (llama.cpp b12032 Vulkan dll)

Goal: drop HTTP :18095 + warmup from the query path. Single runs on this box; headers are NOT committed.

## Result
- In-process vector == sidecar vector: cosine 1.0000000 on 'short' (5 tok), 'thai' (12 tok), 'mid' (296 tok). See compare_result.txt.
- Same llama.dll + same F16 gguf + default pooling (model metadata) as the sidecar. No prefix on either side.
- Sidecar rejects ~700-token input (HTTP 400, body empty; /props shows n_ctx=512 with total_slots=4, i.e. -c 2048 likely split per slot). In-process (n_ctx 2048) accepts it. So texts >512 tok cannot exist in the old log via the sidecar; in-process is a superset, not a different vector for existing data. Cause of the 400 not confirmed.
- long1500 case untested (cmd command line too long for sv_embed.exe argv).

## Latency (GTX 1050 Ti, Vulkan, median of 20 after warm)
5 tok 14.5 ms · 12 tok 32.8 ms · 296 tok 249 ms · ~700 tok 763 ms. First timed run per new length can be 1.2-3 s (hypothesis: shape-dependent Vulkan setup; not verified).

## Build (MinGW, link directly to the sidecar's dlls)
Headers: llama.h ggml*.h gguf.h from tag b12032 (ggml-org/llama.cpp: include/ and ggml/include/).
gcc -O2 -DSV_EMBED_MAIN -I. sv_embed.c I:\llama\llama-b12032-win-vulkan-x64\llama.dll I:\llama\llama-b12032-win-vulkan-x64\ggml.dll -o sv_embed.exe
Run with that dir on PATH. Config constants at top of sv_embed.c (backend dir, device, ctx, prefixes).

## Open
- Prefix: confirm the old log was built with no prefix; else set SV_EMB_PREFIX_Q/DOC.
- Wire into sv_ (embed -> q -> kernel1) and decide to retire the sidecar; GPU0 holds ~1.1 GB (likely the sidecar) — VRAM budget not re-measured after retiring it.
- CUDA-backend build NOT tried (would need its own cosine check vs the log).
