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

## Text -> store glue (sv_text.h, sv_text_test.cu/.bat) — 2026-12-02
- sv_embed.c is built as sv_embed.dll (C ABI, MinGW); sv_text.h binds it with LoadLibrary from the nvcc/MSVC side, so no llama headers/import libs on the CUDA side. Only a normalised float[768] (3 KB) crosses APIs. Embedding = Vulkan (GPU0 in the test), store = CUDA (GPU1).
- E2E (6 docs, 5 text queries, EN+TH): all 5 top-1 hits as expected, exact-doc query ranks 1st with score 1.00002 (fp16 store rounding, not a bug). See sv_text_test_result.txt. Sanity-sized only: retrieval quality is NOT evaluated.
- Latency (second run): embed 16-33 ms per short query, topk 0.1-0.5 ms at n=6 (not representative of a 1.4M scan). First run after a rebuild was much slower (init 6.5 s vs 2.4 s; first queries 2.4-4.9 s) — hypothesis: cold driver shader cache / file cache, not verified. A tiny 'warm up' input in init does not by itself cover that.
- Pitfall: the DLL search order puts the exe directory first. I:\DWGLS-native-fs\build already holds a different llama.dll/ggml*.dll (CPU/RPC); an exe in build\ loaded those and ran on CPU. The test therefore builds into experiments/.../out/ (git-ignored).
- Toolchain here: CUDA 12.6 (-arch=sm_61), so Pascal is supported; the 'CUDA 13 drops Pascal' caveat does not apply to this install.

## Live run + top-k scaling (2026-12-06)

**Live e2e** (`out\sv_text_test.exe 1`, GPU1 store + Vulkan embed GPU0):
```
embed init (load+warm): 10012 ms
store n=6
  q "vector search on GPU"     -> top1=1 (0.6074)   32.9 ms
  q "ต้มยำกุ้ง"                -> top1=2 (0.6356)   19.0 ms
  q "crash recovery log"       -> top1=3 (0.5965)   17.2 ms
  q "ราคาทอง"                  -> top1=4 (0.5031)   12.3 ms
  q "P2P between graphics cards" -> top1=5 (0.5718) 51.5 ms
  exact-doc query: key=2 score=1.00002
RESULT: all pass
```
GPU1 used **3553 MiB** while running (sa_init with vram_bytes=0 -> free VRAM - 256 MB), back to 393 MiB after. embed 12–51 ms/query, topk 0.2–0.3 ms at n=6.

**Top-k vs N** (`sv_topk_scale.cu`, `build_scale.bat`; fills N synthetic unit vectors straight into VRAM via `sv_fill_synth`, no log/embed, times `sv_topk` median of 11):
```
dev=1 slots=3101 slot_sz=1048576 vpc=682 cap=2114882 vbytes=1536   (cap ~= 3.1 GB / 1536 B)
        N   fill_ms   topk_ms(median)   hits
      1000      10.0          0.095       3
     10000       0.8          0.236       3
    100000       8.0          1.623       3
    250000      19.8          3.924       3
    500000      39.6          7.720       3
   1000000      72.6         15.303       3
   1500000      97.8         22.883       3
   2000000     131.2         30.458       3
   3000000   (skip: > cap)
```
- **Linear in N**: ~15 µs / 1K vectors (~15 ns/vector); 1.4M ≈ 21 ms, 2M = 30.5 ms. Query stays on card (only q 3 KB in, K out) — x1 link is not the bottleneck, the scan is.
- **Capacity ≈ 2.11 M** 768-dim fp16 vectors on the 4 GB spare card (capped by `slot_sz` 1 MB x `n_slots` 3101). 1.4M target fits; a full 2 GB / 1.4M store is feasible.
- Read: usable for the intended "resident, low query rate" workload; not a high-QPS ANN replacement (this is brute force, no index).
- Next lever if faster: shrink `vbytes` (fp8/int8) or add a coarse index — both change recall; measure first.
- Build pitfall: `echo ... -> file` in a .bat is a redirect (it overwrote the exe with 12 bytes). Use `echo ... file`.
