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

## Addendum — bisect: where the 3× actually comes from (2026-12-07)

Same decode loop (`llama_batch_ext` + `llama_process`), three loads, Q4_K_M, 32 tok, CPU-only backend dir:

| load path | CPU t16 | GPU ngl99 | RSS |
|---|---|---|---|
| llama-cli (baseline) | 52.2 | 379.7 | 5.6 GB |
| **our loop + `llama_model_load_from_file`** | **49.4** | **147.5** | — |
| **our loop + `llama_model_init_from_user`** | **17.0** | **CUDA abort** | 4.49 GB |

Conclusion (evidence-backed):
1. **The decode loop is not the problem** — with llama's own load it hits 49.4 CPU (vs 52.2 baseline, within noise).
2. **The 3× slowdown is the user-buffer load**: `init_from_user` hands llama raw pointers, so llama skips the tensor
   repack/extra-buft step its own loader does for Q4_K → the CPU backend runs the slower unpacked matmul path.
   `load_mode` (NONE/AUTO/MMAP/MLOCK) has no effect; `no_host` 0/1 and `use_extra_bufts` 0/1 don't recover it.
3. **GPU user-buffer is broken independently** — `llama_model_load_from_file` on the same GPU works (147.5 t/s),
   so the CUDA abort is specific to user-supplied tensor placement.
4. **On Linux the default loader is already zero-copy** (mmap, RSS≈model), so the custom user-buffer path is a
   net loss for plain GGUF serving: same bytes, 3× slower. It only earns its place when the bytes come from a
   non-GGUF source (a baked field), and then the repack must be provided by the field layout or accepted as cost.
5. Remaining GPU gap (our loop 147.5 vs llama-cli 379.7) is loop/params (FA, n_ubatch, per-token sync), not the load.

Also: a plain CPU run must not load the CUDA backend (`ggml_backend_load_all_from_path` picks up
`libggml-cuda.so` and reserves CUDA compute buffers even at `-ngl 0`); use a CPU-only backend dir
(`/mnt/first/llama.cpp/backend_cpu_only`) to keep the CPU comparison honest.

### Per-stage decomposition of our loop (GPU, file load, 128 tok, perf on)
| stage | ms/token | note |
|---|---|---|
| eval (llama compute) | **1.86** | 539 tok/s — faster than llama-cli's eval |
| `llama_process` call | 0.17 | batch_ext path is cheap |
| logits readback + greedy argmax | **1.83** | 150k-vocab logits copied host-side each token |
| `token_to_piece` | 0.04 | |
| end-to-end | ~3.9 | **325 tok/s** (llama-cli 379, 2.64 ms/tok) |

So after the load is fixed, the loop is within ~1.17x of llama-cli and the residual is the per-token
logit transfer, which llama-cli pays too. Nothing about the loop was ever 3x off.

### The one real "forgot" (this session)
The 3x was entirely `llama_model_init_from_user` skipping llama's Q4_K repack on CPU and breaking CUDA
placement on GPU. Fix for DWGLS: when the bytes are a plain GGUF, use `llama_model_load_from_file` (mmap,
already zero-copy). When the bytes are a field, the field must store llama's repacked tensor layout, or
`init_from_user` will pay the slow path.

### Concurrency fan-out (llama-server `-ngl 99 -np 8`, 32 tok/req)
| N parallel | wall | tokens | aggregate |
|---|---|---|---|
| 1 | 0.14 s | 32 | 225.9 tok/s |
| 2 | 0.12 s | 64 | 551.4 tok/s |
| 4 | 0.18 s | 128 | **711.9 tok/s** |
| 8 | 0.42 s | 256 | 611.5 tok/s |

Throughput peaks at 4 and collapses at 8 — that is exactly the small-batch regime `jet_select` is meant to
coalesce. This is the baseline the coalescing policy must beat.

### Idle residency / load mode (`-ngl 99`, model in VRAM)
| mode | after load | after 4 req | idle 30 s |
|---|---|---|---|
| auto (mmap) | 987 MB | 1042 MB | 1042 MB |
| mlock | 979 MB | 1034 MB | 1034 MB |
| mmap+mlock | 990 MB | 1045 MB | 1045 MB |

Host RSS stays ~1 GB and is flat: with all layers on the GPU the weights live in VRAM, so breathing/mlock on
the host has nothing to win. Breathing only matters for host-resident (CPU) weights.
Note: this build's flag is `-lm/--load-mode {auto,mmap,mlock,mmap+mlock,direct-io}` (not `--mlock`/`--no-mmap`);
`ulimit -l` = 64 KB so mlock cannot pin much anyway.

### Board
Ordered work items live on the taskboard: MOLAB-1..4 (done) and REPO-1..4 (linear-per-tensor pack,
dramtile in de-scatter, jet_select scheduler, multiview/breathing idle-RSS).