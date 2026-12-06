# Tensor experiments — consolidated summary · 2026-12-06

**Scope:** the DWGLS **tensor field only** (field bytes, pointer/reader, capo/tesseract,
KIS slot, resolution, residency/RSS, pass-through, the serve path). **No ANN / vector search.**
Trace target: the "Field ที่มีชีวิต" summary doc (Ch.4–Ch.16 tensor claims).

**Read order for the next session:** `docs/HANDOFF-TENSOR-2026-12-06.md` (state + next plan) →
this file (all experiments together) → `docs/TENSOR-PROOF-2026-12-06.md` (P1–P6 receipts) and
`docs/LLAMA-USER-BUFFER-PATCH.md` (DLL rule).

Inputs (real): `I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack` (728 MiB), `I:/model/Qwen2.5-0.5B-Instruct-Q8_0.gguf`
(644 MiB), `F:/model/Qwen3-4B-Q4_K_M.gguf` (2.4 GB), `F:/model/huihui-moe-1b-q4_k_m.gguf` (684 MB).
Box: Intel G4400 2 cores / L3 3 MB, 7.9 GB RAM, gcc 8.1, no `make` on PATH.

---

## A. Proof suite P1–P6 — receipts in `docs/TENSOR-PROOF-2026-12-06.md`

| # | claim under test | verdict | evidence |
|---|---|---|---|
| P1 | "N pointers = N× throughput, lock-free" | correctness **TRUE**, "N×" **FALSE** | disjoint-slice sum == serialized oracle at T=1/2/4/8; throughput flat when set > cache |
| P1b | 1 core vs many cores / shared cache | **cache-gated** | set > cache: flat ~13–14 GB/s any T; set ≤ cache: 30–55 GB/s |
| P2 | "distance is policy, no cache, no eviction" | **FALSIFIED** | window views 0.8 MB vs whole-file mmap 256.3 MB; after unmap next window 0/173 pages |
| P3 | focus read 1:1 lossless; read moves no bytes | **TRUE** | token_embd.weight 4,254,208 Q8_0 blocks byte-identical vs GGUF; pack sha256 unchanged |
| P4 | "cmp ratio = category error" | **FALSE (payload)** | cell 34 B = raw Q8_0 block; pack/source 1.13× → pass-through |
| P5 | Haunt (1 active + N dormant shadows) | **TRUE** | test_haunt_swap 81/81; target cold→hot, view==fread oracle, peak ws 0.93 MB for K=8, swap O(1) |
| P6 | reshape = view switch, no repack ("FPGA" = adaptive container, not silicon) | **TRUE** | test_reshape_pack 11/11; 5 views bijective, read==direct, matched seq view 1.6–2.0× faster |

Mutation check (rules.md): self-poison detected; core `+1` shift in `geo_tess_window.h` → red, reverted.
Tools: `tools/tensor_multireader_bench.c`, `tests/test_haunt_swap.c`, `tests/test_reshape_pack.c`
(`make tensor-multireader / haunt-swap / reshape-pack`).

Doc fixes implied: Ch.6 → "O(1) switch + bounded working set"; Ch.7/16 → "address space does not move;
physical layer faults+evicts at the view boundary"; Ch.8 → split address-ratio vs payload-ratio;
Ch.15 → "fixed topology + reshape/view", not silicon.

---

## B. Serve-path investigation (W1–W4)

### W1 — is `tesspack_server` zero-copy? **No, it is flat.**
- `provide_tess_tensor` sets `t->data = h->bufs[i]` (`tools/tesspack_server.c:85`); the build loop
  (`:527-557`, `:602-626`) de-scatters every cell into a per-tensor `aligned_alloc` buffer.
- In-place zero-copy is **impossible** for SCATTER: llama needs linear bytes; the pack is stride-37.
- ONION (raw contiguous) is negligible: probe `build/onion_probe` → qwen2.5 **ONION 0 / 763 MB**;
  qwen3 ONION 113 entries = 262 KB (0.04%).
- The zero-copy low-RSS path lives elsewhere: `tools/field_resolve.c` (reads body_off+fpos from the field's
  own KV) + `tools/gguf_lazy_serve.c:1086` (`t->data = field + body_off + fpos[i]`) + the patched llama.

### W2 / W3 — already in-tree
- Bounded WS: `core/win_cache.h` (`wc_touch` / `wc_enforce_cap`) inside `gguf_lazy_serve.c` + `dual_lazy_serve.c`;
  `breathing_fs.h` + `bfs_quadtree.h` self-checks already included.
- Reshape/view serve: `tools/geos_mv_serve.c` (bake real GGUF → GeosMV, serve tensor pulls).
- `chain_compile → bake` (overview P1): **N/A** — `tess_gguf_pack` bake is a single hop (stride-37 / shell).

### W4 — measured (this session)

**Zero-copy control** — `tools/plain_user_mmap.c` (`llama_model_init_from_user`), CPU-only patched runtime:

| model | served | tok/s | peak WS |
|---|---|---|---|
| Qwen2.5-0.5B Q8 | 291/291 · rc=0 | 8.70 | — |
| Qwen3-4B Q4_K_M | 398/399 · rc=0 | 0.59 | 2385 MB (≈ model) |
| huihui-moe-1b Q4_K_M | 339/339 · rc=0 | 2.10 | 753 MB (≈ model) |

With `ggml-vulkan.dll` present the callback is bypassed (`Vulkan_Host` buft): served drops to 1/291 —
**zero-copy ⟂ Vulkan offload** (39 tok/s vs 8.7: faster but not zero-copy).

**Bounded working set** — `gguf_lazy_serve`, huihui, `DWGLS_WIN_CACHE=1000 DWGLS_EVICT=1` → **FINAL 14/14 PASS**:
```
field residency before evict : 651.3 MB (166743/175057 pages)
field residency after  evict :   0.0 MB (     0/175057 pages)   ← body fully released
re-load                      : 16585 faults, 0.89 s
re-generate 16 tok           : bitwise identical (eviction transparent)
cap=1000                     : evicted 1000 cold windows
lazy peak WS 1611.3 MB  vs  reference 1637.6 MB   ·  serve writes 0 B
15 tensors partially read (~28 MB never faulted)   ·  self-checks 338/338
```

**Honest limits (do not overclaim):**
- Field residency evicts to 0 → the bounded-RAM *mechanism* works (unmap+remap; the only sub-range evict
  Windows allows for mapped files).
- But peak WS **during a dense generation** ≈ reference (1.6 GB): on the user path llama holds the weights
  in its own compute buffer. Bounded RAM is *between* requests, not *inside* one dense pass.
- MoE does not lower RSS *during compute* on stock kernels (#6353: kernels read unfired slices; huihui is
  3 experts, topK≥3 = no sparsity, #6354). True low RSS during compute needs a sparse MoE read on a kernel
  that touches only fired experts.
- LFM2.5-8B-A1B was skipped: needs model-specific config (context/template) and docs say keep LFM last
  (`docs/FPGA-NN-RESEARCH-2026-11-26.md:190`).

---

## C. DLL staging fix — settle the stock-shadow (commits `a2ea245`, `0788c20`)

Root cause (recurring outages): Windows loads a DLL by NAME from the **exe's own directory first**, and this
box carries several `llama.dll` (stock v040 / b10830 / b12032, `I:/FGLS_new/runner`, `build/` root). Run from
the wrong dir → the user-buffer patch is silently gone (**served 1/291**, no error).

Fix:
- `scripts/stage-zc2-dlls.ps1` — stage `build_zc2` → `build/llama_zc2`, **FAIL if staged hash ≠ source**,
  write a stamp, stage a CPU-only backend subset at `build/llama_zc2/cpu`; `-Audit` lists every `llama.dll`
  on the box tagged PATCHED/stock. `.cmd` delegates to it. `make stage-zc2` wraps it.
- Also fixed a stager bug: the CPU-subset path could be created as a stray **file** named `cpu`
  (Copy-Item into a not-yet-a-dir target) → `Start-Process` failed; now the dir is forced first and each DLL
  is copied to an explicit filename.
- Rule documented in `docs/LLAMA-USER-BUFFER-PATCH.md` + `.agents/opencode.md`. Audit baseline (SHA256):
  patched = `630736A3…`.

---

## D. Commits (branch `feat/geo-native-fs`)

| commit | what |
|---|---|
| `01b1f79` | tensor proof suite (P1–P6): tools + tests + Makefile targets + TENSOR-PROOF doc |
| `68ddb75` | handoff + next plan |
| `55aa371` | tensor-path audit (W1/W2 already solved, W3 exists, P1 N/A) |
| `a17a041` | W4 0.5B receipt (zero-copy 291/291; Vulkan bypass) |
| `a2ea245` | DLL canonical staging (stage-zc2 + hash guard + audit) |
| `0788c20` | stager stray-file fix + 4B zero-copy receipt |
| `e51b46b` | bounded-WS receipt (lazy-serve 14/14, residency → 0) |

`docs/HANDOFF-CURRENT.md` was **NOT committed**: it carries another workstream's uncommitted Saturn rewrite
(`docs/SATURN-ASSIST.md` line of work). The tensor handoff is `docs/HANDOFF-TENSOR-2026-12-06.md`.

---

## E. Open / next

1. **Soak + p99** (product gate #6149): 1–4 hr run; RSS under sustained load; p99 latency — not yet measured.
2. **Many-core scaling**: box is 2 cores; the multi-reader curve beyond 2 cores is open.
3. **True low-RSS during compute**: needs a MoE kernel that reads only fired experts (#6353) — large.
4. **LFM2.5 run**: only after the owner supplies the model-specific config (ctx/template).
5. **`tesspack_server` linear layout** (optional): re-bake packs linear-contiguous per tensor (#7073) so the
   raw-pack server can hand mmap pointers — otherwise it stays the flat path.

## F. Reproduce (this box)

```
# stage the patched runtime (once)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/stage-zc2-dlls.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/stage-zc2-dlls.ps1 -Audit

# proof suite
gcc -O2 -Wall -I. -Icore -no-pie -o build/tensor_multireader_bench tools/tensor_multireader_bench.c -lm
gcc -O2 -Wall -I. -Icore -no-pie -o build/test_haunt_swap          tests/test_haunt_swap.c          -lpsapi -lm
gcc -O2 -Wall -I. -Icore -no-pie -o build/test_reshape_pack        tests/test_reshape_pack.c        -lm
build/tensor_multireader_bench I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack --mb 256 --reps 4 --disjoint
build/test_haunt_swap          I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack 8
build/test_reshape_pack        I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack 200

# zero-copy control (build from tools/plain_user_mmap.c into build/llama_zc2/cpu, run from there)
# bounded WS
DWGLS_WIN_CACHE=1000 DWGLS_EVICT=1 build/llama_zc2/cpu/gguf_lazy_serve.exe F:/model/huihui-moe-1b-q4_k_m.gguf "The capital of France is" 16 build/llama_zc2/cpu
```