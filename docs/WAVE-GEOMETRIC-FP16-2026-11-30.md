# Wave-Geometric FP16 Engine — record (2026-11-30)

**Folder:** `experiments/Wave-Geometric FP16 Engine` · Stack: Python + numpy (PoC, no C)
**Data:** real — ANN index `ann_index_jsonl.f16` (54,373 × 384 FP16, 41,758,464 B vector block),
`gemma_256x512.npy` (256 × 512 → FP16), Qwen3-0.6B weights (X6 only)
**Status:** core proven and parked. No consumer in any serve path. Nothing promoted to `core/`.

Lifts `FINAL_STATUS.md` + `MECHANISM_DOC.md` (both written in the experiment folder) into a dated record.

---

## 0. The main result (owner, 2026-12-07): ping the last array → the whole path

The FP16 codec below is the *secondary* part of this folder. The important result is the **bottom-up
container**: the inner arrays store **nothing**, and touching the last (leaf) array alone yields the
entire path back up.

Evidence in code:

| what | where |
|---|---|
| levels are `L[0..D]`, each `FAN^d` wide; a cell is `0` (absent/internal) or a **one-hot leaf** `1,2,4,8` | `wgfp16_bub3.py:26-38` |
| **internal values are derived, never stored**: `mask = (M[d+1]!=0).reshape(-1,4) @ [1,2,4,8]`; `M[d] = L[d] if leaf else mask` | `wgfp16_bub3.py:40-46` (`derive`) |
| the leaf's **index bits are the path**: `dig = [(i >> 2*(d-1-j)) & 3 for j ...]` | `wgfp16_bub3.py:84-90` (`paths`) |
| `from_paths(paths(L)) == L` exactly, and the path set is **prefix-free** | `wgfp16_bub3.py:92-102`, asserted `:133-134` for p_leaf 0.2/0.5/0.8 × 300 trees |
| a fully materialized stack is verifiable with **no extra flag** (`internal == derived` must hold exactly) | `wgfp16_bub3.py:61-75` (`valid_M`) |
| LIFO-safe `subdivide` / `merge` (leaf ⇄ one child) keep the invariant | `wgfp16_bub3.py:104-111` |
| 144×144 bit-matrix container: 6×6 tiles minus 4 corners = **32 tiles**, `anchor → 1d → (12,4)` index, quadtree → vertical 32-bit, 162 anchors | `experiments/BottomUp_bin_21112026/notebook.py:39,53-74,110` |

Why it matters: this is **computation over storage** in its purest form — the route is not stored, it is
recovered from the coordinate you pinged. Storage = one array per level, and only leaves are nonzero.

Measured on the real bottom-up ANN soak (`soak_bottomup_receipt.json`, N=20,000 × D=384, levels 64/16/4,
120 s): 53,071 queries, **pruned 52,646 / full_fallback 425 (99.2 % resolved at the bottom)**, recall@10
= 1.0, 442 q/s, p50 2.145 ms / p99 3.442 ms. The 425 fallbacks are the only cases the leaf alone did not
close.

**Transferable primitive (this replaces §8.3 below):** *a leaf coordinate carries its own path* — store
the leaves, derive the ancestors. That is the same shape as the field doctrine's "nothing stored that
cannot be rederived" and is the thing worth carrying forward.

---

## 1. What it is

The FP16 code space (16 bit = 65,536 values) is treated as an **address space**, not a thing to compress:
`code (2 B) → address (0..65535) → wave (rendered on demand)`.

Nine modules: bit decoder → nibble splitter → HI/LO relation → "optical lens" → geometry engine →
wave generator → representation → inverse engine → bit validator.

Doctrine match: same rule as the main field — coordinate = address, no hash, no lookup for address
resolution, payload bytes never interpreted (`MECHANISM_DOC.md` §1, §8.9).

## 2. Proven (code-verified)

| Test | Result |
|---|---|
| E1 raw round-trip, all 65,536 codes | PASS 65536/65536 |
| E2 ordered relation (swap HI/LO) | PASS — address changes iff HI≠LO |
| E3 geometry coverage | PASS — 65,536 unique, dense 0..65535, no gap |
| E4 waveform | PASS — inverse 65536/65536, 0 collisions, tamper detected |
| E5 dual A/B (wave vs lookup) | PASS — addresses agree |
| E6 storage | address-only = 2 B/code; waveform = 32 B/code (16× expansion, not storage) |
| Recursive bit-path mold (Morton/Z-order) | bijection + inverse + swap + wave + code round-trip, 65536/65536, 0 collisions, tamper detect, noise 0 |
| Epicycle (harmonic wave) | exact 65536/65536, 0 collisions, deterministic |
| Muscle (2 strings × 4 harmonics, 32-bit) | exact 2000/2000; superposition separable by frequency |
| Encode / decode speed (65,536 codes) | 1.29 ms / 9.02 ms |

The recursive bit-path form (Morton) is the upgrade of the original ring layout
(`ring = 1 + 2(k-1) + (s<0)`, size `256-k`, inverse by `searchsorted`): with 2ⁿ subdivision the inverse
is a bit deinterleave, O(1), no table.

## 3. Compression experiments X0–X7 (real data, honest train/test)

X0 baseline reproduced: gemma plain 13.598 / ctx 13.059 b/val; ANN plain 13.051 / ctx 11.877 b/val.

| id | what was tried | verdict |
|---|---|---|
| X1 | richer HI context (dim index, full prev, two-prev, adj dim, dim+prev) | **none beats baseline by ≥0.02 b** — kept `prev>>2+sign` |
| X2 | context mixing λ=0.5 | ANN 3.867 (gain 0.020), gemma worse — marginal, not robust |
| X3 | low-rank predictor + residual (mean / svd k=8 / k=32) | factor cost dominates — no pass |
| X4 | LO trim, lossy | b=2: cos 1.000000, recall@10 0.9985, 9.964 b · **b=4: cos 0.999994, recall@10 0.9945, 7.964 b** · b=6 drops to 0.9715 |
| X5 | greedy NN row reorder | ANN HI 3.924 → 3.694 (net +0.205 after 0.025 perm cost); PC1 sort worse (−0.084) |
| X6 | rank energy, real Qwen3-0.6B weights | weights are **not** low-rank: rank-8 = 3–17%, rank-32 = 8–27% |
| X7 | A\|S\|C\|B gate | 5.04 b/val occupancy cost vs 3.96 for ctx HI — not needed |

Integrated X5 (`x5_reorder_codec.py`): ANN **11.877 → 11.779 b/val** (+0.098), gemma 13.059 → 13.031,
round-trip EXACT. Full-block ANN encode in v3: 13.084 → 11.957 b/val, 41,758,464 B → 31,205,774 B
(−25.3%), round-trip EXACT.

**Where the win comes from:** HI entropy 5.083 vs LO 7.998 b on the ANN block. The gain is data skew in
the exponent/sign bits, not rearrangement — consistent with the compression-trap rule. LO (mantissa) does
not compress; "LO|HI as context" made gemma worse (table 256×256 overfits 65k samples).

## 4. Framing corrections (owner) — these are the durable part

1. **Wave = rendered, not stored.** Store the address (2 B); draw the wave on demand. Storing 8 samples ×
   2 int16 = 32 B/code was a 16× expansion.
2. **Mold = rendering aid, not storage.** KB of tables written once; not per code. No render → no mold.
3. **Core = bijection address ↔ code.** That is the whole engine.
4. **Recursive 2ⁿ subdivision = the upgrade** (bit-path, O(1) inverse).
5. **Lens = DFT**, not conic sections (ellipse/parabola/hyperbola were a wrong assumption).
6. **Wavelet = the tree itself** (level = scale, position = t₀) — not a transform along the dim axis.
   Confirmed empirically: adjacent-dim corr ≈ −0.058, so a dim-axis wavelet has nothing to exploit.
7. **Hourglass does not reduce node count on the way back** — a lower level has one parent; the only
   legitimate statement is the 3^m vs 4^m slack or a one-sided redundancy envelope.
8. **No "A must be in slot 0"**, no "swap = XOR 3" — AB/BA need no ordering; duplication means sharing.

## 5. Honest limits

- Everything above is **Python PoC**; no C port, no serve integration, no test in `tests/`.
- X4 (LO trim) is **lossy** and was left pending owner approval — never adopted.
- X6 kills the low-rank/predictor route on real weights without QAT.
- The −25% figure is an **embedding/vector** result (ANN index, gemma tensor). It says nothing about
  whitened LLM weight blocks, where the compression trap applies (`FINAL_STATUS.md` X6 is the warning).
- The code is a reference implementation of an address-space idea; the value is the framing + the
  Morton inverse, which is already the same primitive as `core/kis_codec_v6.h`'s slot helix.

## 6. Related receipt in the same folder

`soak_bottomup_receipt.json` — a bottom-up ANN soak (N=20,000 × D=384, levels 64/16/4, 120 s): 53,071
queries, **442 q/s**, p50 2.145 ms / p99 3.442 ms, recall@10 = 1.0, pruned 52,646 / full_fallback 425.
This is the **primary measurement in the folder** (see §0): 99.2 % of queries close at the bottom level
without a full-tree fallback. Not a compression result.

## 7. Files

| file | role |
|---|---|
| `wgfp16 (2).py` (= `wgfp16.py`) | core engine v0.1, modules 01–09, E1–E6 |
| `wgfp16_epicycle.py` | harmonic-wave variant |
| `wgfp16_muscle.py` | multi-string superposition |
| `x_recursive_morton.py`, `x_recursive_morton2.py` | recursive bit-path mold + extended tests |
| `wgfp16_ctxcodec.py` | context codec (encoder/decoder, round-trip exact) |
| `x5_reorder_codec.py` | reorder integration |
| `wgfp16_gate11.py` | A\|S\|C\|B gate (standalone) |
| `results/summary.md` | X0–X6 numbers |
| `FINAL_STATUS.md`, `MECHANISM_DOC.md`, `HANDOFF_wgfp16_bub*.md`, `HANDOFF_wgfp16_ctx_v3.md` | original records |

Rerun: `python "wgfp16 (2).py"` for E1–E6, `python x_recursive_morton2.py` for the Morton suite,
`python wgfp16_ctxcodec.py` for the ANN/gemma encode (needs `ann_index_jsonl.f16` and
`gemma_256x512.npy` in the folder).

## 8. If this is ever picked up again

1. **The bottom-up leaf→path property (§0) is the reason to keep the folder.** It is a storage rule, not a
   codec: leaves carry one-hot, ancestors are derived from the child mask. Any tree in this repo that
   stores internal nodes should be checked against it.
2. Port the Morton inverse + address codec to C only if a consumer exists (none today).
3. Anything lossy (X4 b=4) needs an explicit owner decision and a recall gate per dataset.
4. The FP16 address codec ("address = bit-path, inverse = bit deinterleave") duplicates
   `core/kis_codec_v6.h` (stride-37) and `core/geo_param_grid.h`; do not add a third address scheme
   without a measured reason. The bottom-up rule is the part that is *not* already in `core/`.