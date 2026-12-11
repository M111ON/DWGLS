# Checkpoint Ladder “Light-First” Probe (2026-12-11)

## Scope / intent
Measure “light-first” at the ring checkpoint ladder levels defined in `docs/RING-CHECKPOINT-LADDER-2026-12-08.md`:
ladder **10 < 30 < 120 < 360 < 1440** tokens over the 1440-frame ring context (this probe treats the first *n* tokens of a prepared token stream as the checkpoint boundary).

This is a **standalone probe** (not modifying existing codepaths) modeled on `tools/kv_cold_delta.c`:
- same `llama.cpp` init pattern (model load CPU layers via `n_gpu_layers=0` in model params; context with `type_k/type_v = F16`, `flash_attn_type = DISABLED`),
- same chunked decode (`decode_at`, batch of 128),
- same KV cold-base API (`kvcb_hold` / `kvcb_spill` / `kvcb_unspill`) from `core/kv_cold_base.h`.

**Binary truth rule:** rebuild is judged by `memcmp` of the held KV state blob (`llama_state_seq_get_data`) after reconstructing from token log + decode, compared to the originally held base at the same *n*. “Exact” means bit-identical blob bytes.

## Build (exact recipe intent)
Built from repo root `I:\DWGLS-native-fs` with gcc (MinGW), linking like the `kv-cold-delta` recipe in `Makefile`:
- `-I I:/llama/include`, `-I core` (plus project include flags used by the probe build command)
- linked DLLs from `I:/llama/llama-v040-bin-win-vulkan-x64/`: `llama.dll`, `ggml.dll`, `ggml-base.dll`, `ggml-cpu-x64.dll`, `-lm`
- output: `build/cll_probe.exe` (unique)

Run with that directory on `PATH` (done in this run).

Source: `experiments/checkpoint-ladder-light-2026-12-11/cll_probe.c`.

## Run configuration (receipt)
- Model: `I:\model\Qwen2.5-0.5B-Instruct-Q8_0.gguf` (Qwen2.5-0.5B-Instruct, Q8_0 gguf)
- Backend dir passed to probe: `I:\llama\llama-v040-bin-win-vulkan-x64` (probe calls `ggml_backend_load_all_from_path(...)`). Runtime logs show Vulkan/CPU backends were discovered/loaded by the runtime in this environment; however the probe sets **F16 KV** and **flash attention disabled** and loads model with **`n_gpu_layers = 0`** (CPU-oriented model loading). Treat timings as environment-specific (this machine/GPU drivers present) but the **exactness criterion** is the blob memcmp under these settings.
- Context: `n_ctx_target = 2048`, batch 128, `no_perf true`.
- KV: `type_k = F16`, `type_v = F16`, flash attention disabled.
- Token stream: prepared by repeating the chat turns used in `tools/kv_cold_delta.c` (`T_BASE` + `T_S1` + `T_S2`) until total **1520** tokens (buffer cap 8192). This is enough to evaluate all requested checkpoints (max 1440).
- For each `n` in `{10, 30, 120, 360, 1440}`:
  1. Decode first `n` tokens into a fresh context A, `kvcb_hold` → record **base KV blob size** (bytes).
  2. `kvcb_spill` the first `n` token ids to a temp token-log file → record **token-log file size** (bytes). (File format per `core/kv_cold_base.h`: `KVD` header + `n_delta×int32` tokens; for this probe the log stores exactly those `n` token ids.)
  3. Fresh context B, `kvcb_unspill` + `decode_at` from pos0 for `n` tokens + `kvcb_hold` → `memcmp` rebuilt base vs original base → **BIT-EXACT?** Record **rebuild ms** (wall/CPU clock via `clock()` around unspill+decode+hold in the probe).

## Receipt table
| n (tokens) | base (B) | token-log (B) | ratio (base/log) | rebuild ms | exact |
|---:|---:|---:|---:|---:|:---:|
| 10 | 123600 | 56 | 2207.14x | 423 | YES |
| 30 | 369600 | 136 | 2717.65x | 1222 | YES |
| 120 | 1476600 | 496 | 2977.02x | 1712 | YES |
| 360 | 4428600 | 1456 | 3041.62x | 3903 | YES |
| 1440 | 17712600 | 5776 | 3066.59x | 17558 | YES |

Notes from probe run: “F16 KV, flash_attn disabled, CPU-only backend load attempted via backend_dir arg. n_ctx_target=2048. If a level is skipped, reason is in the table.” (No levels skipped in this run.)

## Reading (trade bytes vs prefill/rebuild time per level)
- **Storage trade (light log vs heavy KV base blob):** token logs are tiny compared to the held F16 KV base blobs (e.g. 1440 tokens → ~5.6 KB log vs ~16.9 MB base blob, ~3.07e3× in this measurement). This matches the “store light first, rebuild heavy KV on demand” idea: the log is exact input; rebuilding repeats the prefill/decode work for those tokens.
- **Rebuild cost grows with n (observed):** rebuild time reported by the probe rises from ~0.42 s (n=10) to ~17.56 s (n=1440) on this run. This is the **compute you pay later** to recover the KV state from the token log (plus context/kvcb overhead inside the measured region). It is not a constant-time restore like loading a full KV blob.
- **Per-level intuition (ladder):**
  - Small checkpoints (10/30): extremely small logs but rebuilding still does decode work; useful only if you truly need very frequent anchors and can afford recompute, or as a conceptual rung.
  - Mid (120/360): log remains small (sub-KB to ~1.4 KB) while base blobs are MB-scale; rebuild time is seconds-scale here (run-dependent).
  - Large (1440): log ~5.8 KB vs ~16.9 MB base; rebuild is ~17.6 s in this run (dominant cost is prefill/decode of 1440 tokens).
- **Exactness:** all measured levels rebuilt **BIT-EXACT** (memcmp equal) in this run, consistent with same model + same decode path + F16 KV + flash disabled (deterministic rebuild from identical token inputs).

## Caveats (honest)
- **Not a full “serve” resume proof across arbitrary branching** beyond this reconstruct test: this probe verifies that rebuilding KV by decoding the stored token prefix yields the same held blob as holding after live decode of that prefix, under the stated settings.
- **Timings are machine/environment dependent** (CPU/GPU drivers, backend loading, thermal state). The table gives order-of-magnitude tradeoffs, not a portable benchmark.
- **n_ctx cap:** `n_ctx_target=2048`. All requested checkpoints `{10,30,120,360,1440}` are ≤ 2048 and were measured (token stream had 1520 tokens total, so 1440 was feasible). If a future run uses a smaller context or insufficient tokens, that level must be reported as **SKIP** with reason (this run had none).
- **Token log size is the serialized token-id file** (`KVD`: header + int32 ids). It does not include any additional compression; “ratio” here is `(base KV blob bytes) / (token-log file bytes)`.
- **Ring mapping note:** this probe validates the *cost/exactness shape per token-count level* from the ladder; it does not by itself implement ring addressing/resync logic from `docs/RING-CHECKPOINT-LADDER-2026-12-08.md` (that remains design/implementation work with its own consumer decisions).
