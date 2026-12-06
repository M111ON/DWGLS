# molab CUDA box — llama.cpp + DWGLS zero-copy test (2026-12-07)

Sandbox: marimo on molab, `https://sb-98b365086505155e.sb.molab.run/`, notebook `/marimo/notebook.py`.
GPU: **NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887 MiB**, driver 595.71.05, CUDA 13.x toolchain (nvcc 13.4).
Linux x86_64; gcc/git/curl/python3 present, **no cmake/make**. Persistent drive = `/mnt/first` (~7 TB).

## Installed (on `/mnt/first`, backed up)
- llama.cpp prebuilt **CUDA b13032** (`1.1.1-dev`, commit `845648f8a`): `/mnt/first/llama.cpp/llama-b13032/`
  (binaries `llama-cli`, `llama-server`, `llama-bench`; the 219 MB binary tarball alone is not enough)
- cudart 12.8 bundle (567 MB, self-contained): `/mnt/first/llama.cpp/cudart-llama-b13032-bin-ubuntu-cuda-12.8-x64/`
  -> `LD_LIBRARY_PATH` must include this dir.
- headers for the same commit: `/mnt/first/llama.cpp/headers/` (llama.h + ggml/include/*.h from GitHub raw)
- models: `LFM2.5-8B-A1B-Q4_K_M.gguf` (5.15 GB) and `-Q8_0.gguf` (9.01 GB) in `/mnt/first/models/`
- our Linux zero-copy probe: `/mnt/first/llama.cpp/probe.c` (+ built `probe`)
- **backup**: `/mnt/first/backup/llama-b13032-linux-cuda.tar.gz` (787 MB) = build + cudart + probe + headers + logs
- **manifest**: `/mnt/first/llama.cpp/BACKUP-MANIFEST.md` (versions, sha256 of small artifacts, results, reproduce cmds)
- **evidence logs**: `/mnt/first/llama.cpp/logs/01..12_*.log`

## Notable: the zero-copy load is now upstream
`llama_model_init_from_user(struct gguf_context*, llama_model_set_tensor_data_t, void*, struct llama_model_params)`
exists in the release — no custom patch needed. API generation notes (1.1.1-dev):
`gguf_find_tensor(ctx,name)` (2 args); `llama_model_params.load_mode` enum replaces `use_mmap`;
new batch API `llama_batch_ext_init` / `llama_batch_ext_add_token` / `llama_batch_ext_set_pos(batch,idx,&pos)` /
`llama_batch_ext_set_output_logits` / `llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch)`;
old `llama_batch` / `llama_decode` deprecated but still link.

## Results — LFM2.5-8B-A1B (MoE 32 experts, top-4), 32 generated tokens, ctx 4096
| config | tok/s | peak RSS |
|---|---|---|
| baseline GPU `-ngl 99` (Q4_K_M) | **379.7** | 5489 MB |
| baseline CPU `-ngl 0` (Q4_K_M) | 52.7 | 5623 MB |
| **ours** user-buffer CPU `no_host=1` (true zero-copy) | 15.5 | **5015 MB** |
| ours user-buffer CPU `no_host=0` (llama copies) | 17.3 | 9937 MB |
| ours user-buffer GPU (no_host 0/1 × extra_bufts 0/1) | **FAIL** | — |
| baseline GPU `-ngl 99` (Q8_0) | 308.8 | 9167 MB |
| ours user-buffer GPU (Q8_0) | **FAIL** | — |

HTTP serve works: `llama-server -ngl 99` on :8123, `POST /v1/chat/completions` -> 32 tok in 0.14 s (log 10).

## Open failure — GPU user-buffer load
```
CUDA error: an illegal memory access was encountered
  in ggml_cuda_kernel_can_use_pdl  (cudaFuncGetAttributes)
  <- quantize_mmq_few_q8_1_cuda <- ggml_cuda_mul_mat_q_few <- graph compute
```
Reproduces for Q4_K_M and Q8_0, `no_host` 0/1, `use_extra_bufts` 0/1. CPU path is correct and generates.
So the zero-copy **mechanism** is sound (CPU: RSS = model size, no doubling), but the CUDA placement of
user-provided tensors hits a kernel-registration/PDL path that is not ready in this config.

## Second gap — CPU speed
ours CPU zero-copy 15.5 vs baseline CPU 52.7 tok/s (~3.4x). Suspect decode path / context params
(n_ubatch, type_k/v, flash-attn, sampler) rather than the load. Not yet diagnosed.

## Next plan (dramtile / jet_bridge angle)
1. **GPU user-buffer**: isolate the MMQ-PDL path — try disabling flash-attn / forcing `-fa 0`, try a
   non-K-quant (Q4_0/Q5_K), and compare llama-cli's `cparams` to ours; if the PDL probe is the blocker,
   report to upstream (it is a `cudaFuncGetAttributes` on an unregistered kernel handle).
2. **CPU speed**: match llama-cli context params (n_ubatch, type_k/type_v, batch) — the 3.4x is a
   configuration/ path difference, not the zero-copy load.
3. **`core/infra/geo_dram_tile.h`**: stage tensor tiles in DRAM tile slots so GPU upload happens from a
   tile (one memcpy per tile, not per tensor) and the field stays the single owner of bytes — directly
   relevant to making the user-buffer upload path cheap.
4. **`core/infra/jet_select.h`** (`jet_select(WIN,L)`): C1 in-place / C3 spin / B phase-align. Today's
   win is *throughput at small batch* (HTTP), not single-stream tok/s: coalesce concurrent requests across
   rails/streams so small-batch calls merge before compute (freeride rule #6350: discrete leads, merge
   before consume). Test: N parallel HTTP requests, measure aggregate tok/s vs fan-out with/without
   coalescing policy chosen by WIN vs 2L-1.
5. Multi-view / breathing (P6) for RSS between requests; measure idle residency on this box.

Evidence paths above are on the sandbox drive; this doc is the local record.