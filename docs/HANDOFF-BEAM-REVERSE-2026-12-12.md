# HANDOFF 2026-12-12 - Beam addressing: the reverse path (3 projections -> 3D)

Status: parked. No consumer yet - this is an experiment, not a wired primitive.

## Background (owner's earlier work, 2026-09)
- Beam addressing field: tensor points live in a container sphere; an angular map unrolls
  the 3 axes into 3 sawtooth lines. Record: `_recovery/gap_2026-09-04_to_09-15/01_sessions_json.md`
  (search "36 cube", "sort permutation cost").
- A 10x10x10 cube is stacked 36 times: 6 face origins x 6 face-aligned rotated copies,
  overlapping but physically non-colliding.
- Encoding: digits 0-9 sorted into 10 piles; 0 is dropped; each of 1-9 is flattened in 3
  directions and projected to 3 binary planes (10 sets of 3 rows, 0/1 = on/off). The saving
  comes mostly from removing the zeros.
- It was abandoned because the reverse path cost a sort/permutation.

## What was established 2026-12-12
- Three orthogonal projections determine a 3D set only up to switching components.
  Verified explicit pair in a 2x2x2 box: A = {000,011,101,110} vs B = {111,100,010,001} -
  A != B but the xy, xz, yz projections are identical (`experiments/beam-revival-2026-09-30/
  projection_ambiguity.py`).
- On random sets the ambiguity was never observed (2000 samples, k = 3, 10, 30, 100) - so the
  reverse is easy for generic data.
- On real model weights the owner reports the opposite: almost everything collides. This is
  the compression trap - a scheme that works on random data does not transfer to skewed data.
- A redundant 4th view (x+y, z) separates the demonstrated switching pair. The 36 overlapping
  cube copies are already redundant views and could serve this role for free.
- Key observation: a switching swap between two positions holding EQUAL values does not change
  the reconstructed weights. Quotient by equal values first, then store the resolution of the
  remaining switching components as a small index instead of sorting.

## Measured 2026-12-12 - real weights (`beam_reverse_probe.py`)
Ran the original zone scheme (beam_field_measure.c: 1000 weights per cube, zone =
high nibble of w+128) on `output.weight` of Qwen2.5-0.5B-Instruct-Q8_0: 102 cubes, 1632
zones. E = cells passing all projections (E == S proves unique recovery; ghost = |E| - |S|).

| views | exact zones | ghost/active |
|---|---|---|
| weights, 3 views | 12.7% | 1.721 |
| weights + diagonal (x+y, z) | 34.2% | 0.929 |
| random sets, 3 views | 13.0% | 1.762 |
| random sets + diagonal | 34.0% | 0.956 |

(21,206 zones over all 13 Q8_0 tensors of Qwen2.5-0.5B-Instruct-Q8_0-Q4_K_M-bake; the single-tensor
output.weight run gave 1.2%/15.6% - smaller tensors recover better because zones are smaller.)

Findings: weights recover exactly as badly as random sets of the same size (recoverability is
set by zone size alone, not by weight structure); 3 views recover little; one diagonal view cuts
ghost ~46% and doubles exactness - better, still not enough alone. Note E==S is sufficient, not
necessary, so true exactness is somewhat higher than the table.

MoE models on disk (huihui-moe-1b, LFM2.5-8B-A1B) are Q4_K/Q6_K only - no Q8_0 tensor, so the
probe cannot read them without a K-quant dequantizer (not written from memory; needs a reference).

nomic-embed-text-v2-moe.f16.gguf (I:\models-test, F16 quantized per 32 like Q8_0, expert tensors are
3D [3072,768,8]) - per family, weights vs random baseline:
  attn    9797 zones: 21.8/33.7% exact vs 22.1/32.7% random (3/4 views)
  expert  9582 zones: 20.5/31.3% vs 20.6/29.8%
  ffn     9627 zones: 21.0/31.0% vs 21.0/30.4%
  output  9094 zones: 17.8/24.4% vs 17.5/23.4%
  embd     864 zones: 26.7/36.6% vs 26.0/35.5%
Expert weights recover no better than random sets either: MoE is no different from dense here.
CONCLUSION: recoverability is governed by set size alone; weight structure buys nothing on the
reverse path. Only extra views (or a stored switching index) reduce ambiguity.

## 36-cube rotation group pins the reverse identity (2026-12-12)
Owner's framing: base does not matter - the piles are just labels so everything overlays; the
who-is-who identity on the reverse should be carried by the 36 cubes (6 face origins x 6
face-aligned rotations), not by a sort. Up to symmetry the 36 cubes give exactly 9 distinct
projections: 3 axis pairs + 6 signed diagonals (x±y,z), (x±z,y), (y±z,x). Measured with
beam_views_probe.py on the Q8_0 tensors of Qwen2.5-0.5B (1000 blocks each), weights vs random:

| views | exact | ghost/active |
|---|---|---|
| 3 pairs | 3.7% | 1.67 |
| 3 + 1 diagonal | 20.3% | 0.75 |
| all 9 (36 cubes) | 72.8% | 0.03 |

Ghost nearly vanishes with the full rotation group: the identity is structural, data-independent
(random rows are identical), and the residual ambiguity is a few cells per zone - a small stored
index finishes it, no sort needed. Map cost grows 3x (9 projections instead of 3) but kills the
permutation cost.

## View-count scaling (beam_view_scaling.py, 2026-12-12)
15 linear views on the same Q8_0 data (32,639 zones; views 10-15 are mixed planes of the kind a
tesseract slice or a twisted dodeca face would add). Exactness: 3 views 3.5%, 9 views 72.7%,
12 views 93.2%, 13 views 95.4%, 14 views 96.8%, 15 views 96.8% (saturated). Random sets track
identically at every step. So 96% needs 14 views, not 48, and the last 3.2% is not reachable by
adding views - it needs a stored index. Ambient dimension is irrelevant: every extra "face"
(tesseract, dodeca twist, unfolded cylinder) is just another 2D linear form of (x, y, z).

## Temporal frames on real KV (kv_frames_probe.py, 2026-12-12)
Owner recalled the missing piece: the cube is ONE frame of a sequence, packed dense so the
few empty slots are the lock that multiplies back with f_time across frames. Tested on real
per-token KV (Qwen2.5-0.5B, kv_dump_turns snapshots, turn4 = 136 tokens, 12,288 B/frame,
layer-major llama state layout):
- equal bytes between consecutive frames 4.31% (random 0.39% - 11x structure, F16 exponent
  bytes) but 95.69% of bytes change;
- zero-byte share 0.21%, zero-set Jaccard 0.003, zero-nibble lock stability over 64 frames
  0.000 (3 of 18,059 ever-zero nibbles persist);
- naive base+delta is 2.14x worse than storing frames whole.
So the lock x f_time hypothesis does NOT hold on real KV frames. What does hold is
append-only growth: old frames are never rewritten, so the KV win comes from storing the
base once plus the new-token log (KV-light-base, 2,707x), i.e. computation-over-storage,
not frame similarity.

## Next experiments (not started)
1. On a real GGUF Q8_0 tensor: fill 10^3 cubes (see `collection/beam_addressing/
   beam_field_measure.c`) and count ambiguous switching components before vs after the
   equal-value quotient.
2. Compare bit cost: full sort permutation vs switching-resolution index.
3. Use the 36 overlapping copies as redundant views to resolve switching with no extra storage.
4. Measure how much of the zero-removal saving survives once the reverse cost is paid.

## Files
- Probe: `experiments/beam-revival-2026-09-30/projection_ambiguity.py`
- Original beam code: `collection/beam_addressing/` (beam_field_measure.c, beam_position_codec.c, ...)
- Current beam primitive: `core/tess_beam.h` (12^4 = tick x cluster x pipe x field)
- Digit-nilpotence note: on Z/1000, x10 is nilpotent of index 3 (10^3 = 1000 = 0); the dropped 0s
  are the kernel part.
