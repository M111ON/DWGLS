# LCC wire probe (2026-12-30)

Question (owner): wire LCC (`core/tess_lettercube.h`) into the DWGLS
weight engine (geo_cube_serve / tess_resolve path) so every weight gets
a queryable address without moving data. Does it affect usage? Can
weights be found by that address?

Build: `gcc -O2 -Wall -Icore -o experiments/lcc-wire-2026-12-30/lcc_probe experiments/lcc-wire-2026-12-30/lcc_probe.c -lm`

## Receipts

- `lc_verify() = 0` (header self-check passes).
- **Current API is NOT a unique per-weight address**: sweeping
  `lc_weight_to_slot` over all 256 int8 weights × layers 0..35 reaches
  only **864 distinct slots** of 20736, up to **12 preimages per slot**.
  Cause in header: pair comes from weight VALUE (`abs(w)%24`), and
  `lc_pair_to_slot` clamps layer to 0..35 (36 slots/pair of 864).
- **Index-based pair decomposition works**: `pair = w/864, inner = w%864`
  covers all 20736 slots with 0 collisions (bijection).
- **No impact on bytes**: XOR over the window in direct order ==
  XOR in pair-major (LCC) order (`c10e5c00` both), spot queries incl.
  window edges resolve to identical bytes.

## Verdict

Wiring LCC as-is gives a value bucket, not a per-weight address.
To make LCC the queryable address layer the header needs completion:
pair from index (not value), inner range 0..863, letters assigned per
slot from cube state. The traversal/XOR oracle from geo_cube_serve
applies unchanged as the regression check. No production file touched.

## Fine-tune touch-map receipt (2026-12-30, real pair)

Pair: Qwen2.5-Coder-0.5B-Instruct Q4_K_M (base) vs its bartowski
abliterated fine-tune Q4_K_M, both downloaded to `models/` (gitignored).
`gguf_diff.py` parses both GGUF tensor tables and byte-diffs per tensor:

- Tensor sets identical: 290 common, 0 only-base, 0 only-ft.
- Total changed: 34,422,918 / 391,859,712 bytes = **8.78%**.
- `other` (embed/output/norms/biases group as parsed): **0 bytes changed**
  of 144,646,656 — embeddings and output head untouched.
- By role: attn 14.10%, ffn 13.90% changed.
- By layer: mid/late layers ~17–18.5% (blk.11 highest 18.52%);
  early tensors (blk.0 attn_q/k/output, norms) at **exactly 0.00%**.
- Most-changed single tensors: `ffn_down.weight` of blk.11/14/8/5/2,
  43–46% of bytes.

So the fine-tune's touch set is directly readable as an address map:
which tensors/layers moved (and how much), which stayed bit-identical.
Caveat: byte-diff after quantization — a 0-byte tensor means identical
quantized values (quantizer is deterministic from the same source
dtype), small deltas below one quantum show as 0.

## Safetensors accurate measurement + other-tune search (2026-12-30)

Other-tune search for the same base (Qwen2.5-Coder-0.5B-Instruct):
no second distinct fine-tune found — only the abliterated family
(multiple quantizers of the same FT) and repacks (CISCai "SOTA" is a
quantized repack of the base itself, README base_model = the base).

Accurate path instead: base bf16 safetensors (`Qwen/...`, 988 MB) vs
abliterated bf16 safetensors (`C-Nocturnum/...`, 1260 MB, adds untied
lm_head). `safetensors_diff.py` element-level result:

- 290 common tensors; **99.84% of elements differ** (493,262,098 /
  494,032,768) — abliteration surgery moves almost every element a
  little. Embed/out also 99.85% at element level.
- Magnitudes are mostly small (mean |delta| ~1e-2 in biases), larger
  in layernorms (mean ~0.09, max ~1.1).
- Contrast with the GGUF receipt above: Q4_K_M byte diff = 8.78%
  ("other 0%"). Exact-element diff overstates (sub-quantum moves
  invisible after quantization), byte diff understates. The readable
  touch-map needs a magnitude threshold between the two — e.g.
  |delta| above a per-tensor quantum/relative band. That threshold,
  not the diff itself, is the remaining design choice.

### Correction (measured distribution, same session)

The "mostly small deltas" line above was wrong for this safetensors
pair. Percentiles over 4 tensors: median |delta| = 0.011 (embed),
0.010 (blk11 ffn_down), 0.032 (blk0 q_proj), 0.074 (blk0 layernorm);
only ~2-3% of elements are within 5% relative change, ~0.2% within
1 bf16 ulp. Cross-check inconsistency: this pair's embed differs in
99.85% of elements, yet the bartowski GGUF pair's embed/output group
changed **0 bytes** — so the C-Nocturnum safetensors FT and the
bartowski GGUF FT are different abliteration runs/lineages, not the
same weights at two precisions. "Small delta" holds for the bartowski
GGUF pair (by Q4_K_M byte evidence), not for this safetensors pair.

## Box distribution receipt (2026-12-30)

`box_dist.py` projects `model.layers.11.mlp.down_proj.weight` (bf16,
896x4864) flattened row-major into 20736-slot boxes (210 boxes):
box0 is banded (per-tes mean|w| 0.0061 -> 0.0168, ~2.7x within the box;
ASCII map shows dim/bright quarters), box1 is flat (~0.0155-0.0166
all tes). Across all boxes mean|w| spans 0.00987..0.02157 (2.18x).
Distribution inside the box is structured (row-group scale bands),
not uniform noise — box/tes magnitude is a queryable signature.

## Index-based API upgrade + what it can measure (2026-12-30)

Header upgraded (additive, old value-bucket API kept): `LCKey{box,pair,inner}`,
`lc_index_to_pair/inner`, `lc_pair_inner_to_slot` (full inner 0..863),
`lc_flat_to_key`/`lc_key_to_flat`; `lc_verify` T5 now sweeps the bijection.
`tests/test_lettercube.c` Test 11 (independent spec-formula oracle, 21/21;
mutation LC_INNER 864->863 -> 3 FAIL, restored green; `test_deterministic`
15/0 unaffected) and the test joined Makefile GEO_FAST.

`measure_lcc.py` receipts — same flat index, same LCC key, three GGUF types
vs the bf16 safetensors base (raw flat order aligns, no transpose):

- Correlation bf16 vs dequantized Q: embed Q8_0 **0.99998**, blk11 ffn_down
  Q6_K **0.99981**, blk0 attn_q Q5_0 **0.99890**.
- Quant error is per-type, NOT per-pair: median |delta| = 7.3e-5 (Q8_0),
  2.4e-4 (Q6_K), 1.45e-3 (Q5_0) — 20x across types; within a tensor the
  24 pair medians span only 1.00x / 1.06x / 1.24x (max/min). Pair position
  carries no quantization-error signal (quantizer acts per 32/256 block).
- FT touch (base-Q vs FT-Q element diff): embed **0.00%** and blk0 attn_q
  **0.00%** in every pair; blk11 ffn_down **87.21%** overall, 84.98–90.15%
  per pair. Touch resolution is tensor/layer; within-tensor pair spread
  is small. bf16 ablit pair shows the same per-pair uniformity
  (median |delta| ratio 1.04x / 1.20x).

Verdict: the LCC key is an identity/trace layer (same weight, every
representation) and a touch-map coordinate at tensor/layer/box grain.
It is not an error or magnitude predictor at pair grain. Runtime serve
wiring (tagging reads in geo_cube_serve) remains the next consumer step.
