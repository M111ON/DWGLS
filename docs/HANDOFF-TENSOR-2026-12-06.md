# HANDOFF — Tensor proof + next plan · 2026-12-06

State entry point for the next session/agent. Main path only (tensor side; ANN/vector out of scope).
Read order: this file (state + next) → `docs/TENSOR-EXPERIMENTS-SUMMARY-2026-12-06.md` (all experiments
together) → `docs/TENSOR-PROOF-2026-12-06.md` (P1–P6 receipts) → `docs/LLAMA-USER-BUFFER-PATCH.md` (DLL rule).
`docs/HANDOFF-CURRENT.md` is intentionally NOT touched here (it carries another workstream's Saturn rewrite).

## State in one line
Tensor-side proof suite P1–P6 is **done, verified and committed** (`01b1f79`); the field is proven
lossless / read-only / pass-through / Haunt / reshape on a real `.tesspack`. Next real job is
wiring those proven mechanisms into the **serve path** (they are not there yet).

## Done — committed `01b1f79` ("test(tensor): tensor-side proof suite …")
5 files, 705 insertions:
- `tools/tensor_multireader_bench.c` — N readers disjoint vs `--shared`: scaling is **cache-gated**
  (>cache flat ~13–14 GB/s any T; ≤cache 30–55 GB/s). "N×" is false; lock-free correctness is true.
- `tests/test_haunt_swap.c` — Haunt: 1 active + N dormant shadows; target cold before swap, hot after,
  view read == fread oracle, peak ws ≈ one window for K=8, swap O(1). **81/81**.
- `tests/test_reshape_pack.c` — 5 views bijective, read==direct (no repack), matched sequential view
  **1.6–2.0×** faster than strided. **11/11**. (`--break` detected.)
- `Makefile` — targets `tensor-multireader`, `haunt-swap`, `reshape-pack` (need a host with `make`; not verified here).
- `docs/TENSOR-PROOF-2026-12-06.md` — full receipts + reproduce commands + bias notes.

Verified earlier in the same workstream (in the doc): P2 window view 0.8 MB vs whole-file mmap 256.3 MB
(eviction real); P3 token_embd.weight 4,254,208 blocks byte-identical vs GGUF + pack sha256 unchanged;
P4 pass-through (34 B raw Q8_0 block, pack/source 1.13×). Mutation check done (core +1 shift → red, reverted).

## Not committed
- `docs/HANDOFF-CURRENT.md` — a "Tensor proof (2026-12-06)" section was added there but the file also
  carries **another workstream's uncommitted Saturn rewrite**. Do NOT `git add` the whole file (#7287);
  let the Saturn owner commit it, or stage only that hunk.

## Next action (in order)
- **W1** — Confirm whether `tools/tesspack_server.c` serve is **zero-copy** or de-scatter→flat.
  It calls `tess_resolve_multi` (~line 621) but `memcpy`s each cell into a flat `buf`. If flat,
  wire the pointer handoff like `moe_expert_graft` (#7002: set `t->data`, never memcpy).
- **W2** — Bounded working set into serve: window views (`core/geo_tess_window.h`, P2 = 0.8 MB) +
  Haunt (P5) as the eviction unit; measure RSS under load.
- **W3** — Reshape router into serve: map consumer access pattern → view (`core/multi_view_container.h`;
  P6 payoff, no repack).
- **W4** — Measure to product gates (#6149): RSS / tok·s⁻¹ / p99 + 1–4 hr soak on the real `.tesspack`.

## Taskboard (cross-session)
- **PARKED** `task-t0c5c40d1` — clock / climate / delta-sediment (naming + design; separate for now)
- **NEXT** `task-t98ab08f5` — tensor serve wiring (W1–W4 above)
- Board: http://127.0.0.1:8390/task/ui  (this agent registered as `opencode-tensor`)

## Parked topic (do not lose)
The "clock" idea: an outside convo's **climate change = a delta refinement layer** collides with the
repo's **climate = window slide** (`core/clim_record.h:3-5`, RELABEL, payload never moves). Gear ratio
already exists (`core/scale_bridge.h`: 1 tooth = 1 semitone = ×2^(1/12), 144-tooth ring) but is **not**
proven == RoPE. Sediment primitives partly exist (totem, `geo_ghost_lift`, `geo_id_feedback.drift_count`).
Open decision: keep climate = slide, name the other "sediment/delta layer"; build output-changing delta only if wanted.

## Blockers / deferred
- many-core scaling — box is 2 cores / L3 3 MB; many-core numbers still open.
- MoE resident-set unenforceable on stock llama (#6353).
- tesspack zero-fill for f32 tensor >500 MiB (#6229).
- ANN-side (light index + regrow watcher) — out of scope.

## Build / run (this box: gcc 8.1.0, NO `make` on PATH)
```
gcc -O2 -Wall -I. -Icore -no-pie -o build/tensor_multireader_bench tools/tensor_multireader_bench.c -lm
gcc -O2 -Wall -I. -Icore -no-pie -o build/test_haunt_swap          tests/test_haunt_swap.c          -lpsapi -lm
gcc -O2 -Wall -I. -Icore -no-pie -o build/test_reshape_pack        tests/test_reshape_pack.c        -lm

build/tensor_multireader_bench I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack --mb 256 --reps 4 --disjoint
build/test_haunt_swap          I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack 8
build/test_reshape_pack        I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack 200
```
Model inputs: `I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack` (728.1 MiB) + `I:/model/Qwen2.5-0.5B-Instruct-Q8_0.gguf` (644.4 MiB).

## Audit 2026-12-06 (post-W1): the W-list is mostly already solved
Checked docs + code before building (W1 taught: the solution is often already in-tree).
- **W1 CLOSED — already solved.** Zero-copy low-RSS serve = `tools/field_resolve.c` (reads body_off+fpos from the field's own KV → pointer) + `tools/gguf_lazy_serve.c:1086` (`t->data = field + body_off + fpos[i]`) + `docs/LLAMA-USER-BUFFER-PATCH.md` (patched llama, residency 5.7 MB after load, evict, 12/12 bitwise). `tesspack_server` is a SEPARATE flat path over raw `.tesspack` (not the product zero-copy path).
- **W2 CLOSED — already wired.** Bounded working set lives in `gguf_lazy_serve.c` (`core/win_cache.h`: `wc_touch`, `wc_enforce_cap`) + `dual_lazy_serve.c`; `breathing_fs.h` + `bfs_quadtree.h` selfcheck already included there.
- **W3 EXISTS.** Reshape/view serve exists as `tools/geos_mv_serve.c` (bake real GGUF → GeosMV, serve tensor pulls); `core/multi_view_container.h` remains a POC, proven lossless in P6.
- **P1 N/A now.** `tools/tess_gguf_pack.c` bake is a SINGLE hop (stride-37 or shell). `chain_compile` collapses a CHAIN of hops → nothing to collapse until bake gains multi-hop chains.
- **W4 BLOCKED by RAM.** Product-gate measurement (RSS / tok·s⁻¹ / p99) needs a llama run; free RAM was 0.34 GB at audit time (box 7.9 GB, chrome+opencode ~3 GB). Not runnable without freeing memory.

Conclusion: **nothing left to BUILD in the tensor serve path**; the only open item is the W4 measurement, which is environment-gated (RAM). Do not re-implement zero-copy or bounded-WS — they exist.

## W4 receipt 2026-12-06 (after reboot; patched-llama zero-copy smoke)

Env: patched `build_zc2` DLLs, `Qwen2.5-0.5B-Instruct-Q8_0.gguf`, gcc 8.1; free RAM 1.5–2.1 GB.
Control tool: `tools/plain_user_mmap.c` (user-mmap via `llama_model_init_from_user`), rebuilt into a
dir holding only the `build_zc2` DLLs (exe-dir wins; note `build/*.dll` are STOCK — verified by MD5).

| backend dir | line | tok/s |
|---|---|---|
| **CPU-only** (llama/ggml/ggml-base/ggml-cpu-x64/sse42, NO vulkan) | `model=ok mode=mmap tensors=291 served=291 synthetic=0` · first_decode_rc=0 | **8.70** |
| with ggml-vulkan present | `served=1` (Vulkan_Host buft takes tensors, bypasses the user-callback) | 39.13 |

- **Patched `build_zc2` works on this box**: all **291/291** tensors served through the user callback, decode
  rc=0, 16 tokens generated. Zero-copy of our memory is real.
- **Zero-copy requires the CPU-only backend.** Enabling Vulkan offload takes the tensors onto `Vulkan_Host`
  (served drops to 1/291 → no zero-copy) but is ~4.5× faster (39 vs 8.7 tok/s). That is the trade-off to decide.
- Caveat: this is the plain-GGUF **control**, not the field/`win_cache` lazy path. Field residency / evict
  numbers still need a `gguf_lazy_serve` run (needs a baked field + more RAM/time).

### Bigger model — Qwen3-4B-Q4_K_M (2.4 GB), same control
```
model=ok mode=mmap tensors=398 served=399 synthetic=0 · first_decode_rc=0 · 0.59 tok/s (2 cores, CPU)
peak working set 2385 MB (~model size)
```
- Higher-spec model runs through the SAME zero-copy callback: **398/398 served from mmap**, rc=0.
- **RSS ≈ model size** here because dense CPU compute touches every weight page; the low-RSS win needs
  MoE sparsity / a bounded window (the `win_cache` path), not dense compute.
- 0.59 tok/s is the 2-core CPU-only cost; Vulkan offload is faster but drops zero-copy (see the table above).
- LFM2.5-8B-A1B was skipped: needs model-specific config (context/template) and docs say keep it last
  (`docs/FPGA-NN-RESEARCH-2026-11-26.md:190`).

Staging-script fix landed with this receipt: the CPU subset path could be created as a stray FILE named
`cpu` (Copy-Item into a not-yet-a-dir target) → `Start-Process` then failed; now the dir is forced first
and each DLL is copied to an explicit filename.

### MoE model — huihui-moe-1b Q4_K_M (684 MB), same control
```
model=ok mode=mmap tensors=338 served=339 synthetic=0 · first_decode_rc=0 · 2.10 tok/s · peak WS 753 MB
```
- Zero-copy works (338/338) but **RSS ≈ model size → no sparsity win**, consistent with #6354 (this model is
  3 experts, topK ≥ 3 = vacuous) and #6353 (stock fused MoE kernels read unfired slices).

### Bounded working set — `gguf_lazy_serve` (field + win_cache), huihui, `DWGLS_WIN_CACHE=1000 DWGLS_EVICT=1`
**FINAL: 14/14 PASS**
```
[res] before evict   166743 / 175057 pages ( 651.3 MB of 683.8 MB)
[res] after evict         0 / 175057 pages (   0.0 MB of 683.8 MB)   ← body fully released
      re-load: 16585 faults, 0.89 s;  re-generate 16 tok: bitwise identical (eviction transparent)
[wc]  cap=1000 → evicted 1000 cold windows
[lazy] peak WS 1611.3 MB / private 669.2 MB  ·  reference WS 1637.6 MB  (S1: serve writes 0 B)
[unread] 15 tensors partially read (~28 MB never faulted)
```
- The **low-RSS mechanism is real**: field residency evicts to **0** on demand and re-faults cleanly
  (unmap+remap — the only sub-range evict Windows allows for mapped files).
- **Honest limit:** peak WS *during* a dense generation ≈ the reference (llama holds weights in its own
  compute buffer on the user path). Bounded RAM applies *between* requests, not inside one dense pass.
  True low RSS *during* compute needs a sparse MoE read on a kernel that only touches fired experts (#6353).
- All path self-checks green (w-dim / triality / lblock / voronoi / fractal / hyper_jump / bfs_quadtree … 338/338).