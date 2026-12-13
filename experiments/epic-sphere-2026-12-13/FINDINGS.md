# epic-sphere — equal-area address on S² from two gears

date: 2026-12-13 · agent: opencode-GN2TGb6U · area: experiments (probe, no core consumer)

## Question

The owner's idea: a sphere as a gear pair. Two epicycles (nested circles) rotate
around one centre, and a block on the sphere moves up/down just by rotating.
Can that be a usable address map, and does it hold on real GGUF weights?

## Prior-art verdict

**close-but-different.** The epicycle machinery already exists:

- `experiments/embedding-mural-2026-12-12/mural.py` — epicycle descriptors of embeddings (display)
- `experiments/Wave-Geometric FP16 Engine/wgfp16_epicycle.py` — epicycle waveform, exact 65536/65536
- `collection/beam_addressing/wave_analyze.c` — Fourier descriptor, error vs number of coefficients
- `docs/SPECTRAL-SIGNATURE-2026-12-11.md` — `|DFT|` gives no routing gain → spectral stays an observer (policy #7784)

Different: none of them builds an **equal-area spherical address** (`z = cos 2a`)
with a bijection/mutation test and a real-tensor measurement. That gap is what
this probe fills. It does not add a new compression claim.

## Wiring gate

No consumer named. `docs/WIRING-CHECKLIST-2026-12-07.md` has no spherical-address
island and no serve path would `#include` this. So: **probe → experiments only,
never `core/`.** Promote only if a real consumer appears.

## Method

- Model: `p = R_x(b)·R_y(a)·p0` (naive 2-gear) and the Hopf form `p = q·ẑ·q*`
  with `q = (cos a, sin a cos d, sin a sin d, 0)`.
- Address: `z = p_z` and azimuth `delta`, both binned into `144 x 144` equal-area
  cells (each cell = `4π/20736` steradian). Scale `s` gives `n = 144s`.
- The gear angle is **derived** (`a = acos(z)/2`), not stored.

## Results

**1. Rotation pairs.** Independent axes always give `n1·n2` distinct rotations
(8,4 → 32; no CRT condition). Forcing the same axis collapses it to `lcm`
(8,4 → 8). Mutation catches it.

**2. Covering degree.** `R_x·R_y·p0` is a **double cover** (area/4π = 1.999,
multiplicity 2.01): `(a,b)` and `(π−a, π−b)` land on the same point, and it is
really lat/long with pole squeeze. The Hopf form is degree 1 but has cell density
`2 sin2a da`; equal-area addressing needs the coordinate `z = cos2a`, not `a`.

**3. Address tests** (`epic_sphere_test.py`, 9/9 pass):

| test | result |
|---|---|
| roundtrip all 20736 cells | 100% |
| decode injective | 20736/20736 |
| max address error | 0.1159 rad (bound 0.1238) |
| uniform points in → uniform cells out | chi²/df = 1.004 |
| angle-uniform alternative rejected | max/min = 108x |
| mutations caught (flip_z, swap, n−1, asin) | 4/4 |
| off-centre decode caught | 3970 cells mismatch |

**4. Real tensor** (`F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf`, `token_embd.weight`
151669x1024 Q8_0, 1M 3-weight directions): 20728 cells hit, `H = 14.31/14.34`,
mean error 0.65°, relative reconstruction error 1.14%. Random baseline `H = 14.32`,
but max cell 79 vs real 227 → mostly uniform with a few hot cells.

**5. Scale law** `(128s)(162s) = (144s)² = 20736s²`:

| s | cells | mean err | max err | √(2/n) |
|---|---|---|---|---|
| 1 | 20736 | 0.647° | 6.692° | 6.752° |
| 4 | 331776 | 0.162° | 3.312° | 3.376° |
| 10 | 2073600 | 0.065° | 2.071° | 2.135° |

Mean error falls as `1/s`, but max error (the pole cap) only as `1/√s`.
`s` must stay 2,3-smooth: s=10 = 2·5 hits the 5-fence.

**6. Collisions vs capacity** (fixed 50k sample): observed/expected-birthday
ratio 1.00 at s=1 → 1.98 at s=10. At low capacity collisions are pure capacity;
at high capacity the remaining collisions are 2x the uniform expectation, i.e.
real clustering in the weights.

**7. Where the clustering is** (`epic_sphere_frame.py`, s=4, chi²/df lat/lon):
base 9.9/11.4, after dropping triples with `min|component| < 1e-3` 3.5/8.9,
after a random rotation 1.08/1.10. The near-zero component share is 2.2-2.4%
vs 0.3% random. So the heat is **axis alignment (sparsity)** in the index frame,
partly explained by near-zero components.

**8. Chart choice** (`epic_sphere_chart.py`, 200k real directions). Every split
of `20736` is equally equal-area, so only shape and worst case change:

| chart | mean err | max err | aspect | pole cap |
|---|---|---|---|---|
| 144x144 | 0.650 | 6.756 | 0.318 | 6.756 |
| 162x128 (icosphere F4 x binary) | 0.685 | 6.370 | 0.252 | 6.370 |
| 128x162 | 0.626 | 7.167 | 0.403 | 7.167 |
| **81x256** | 0.663 | 9.013 | **1.006** | 9.012 |
| **256x81** | 0.927 | **5.066** | 0.101 | 5.066 |

The trade-off is exact: `aspect = 20736/(pi n_lat^2)` and `pole cap ~ 1/sqrt(n_lat)`.
Square cells need `n_lat ~ 81` (= 3^4), worst-case error wants large `n_lat`
(= 2^8 at 256). Both are 2,3-smooth towers. `144x144` is a compromise.

## More than 2 dof (`epic_sphere_more_dof.py`)

Three different meanings, three different answers:

- **(a) more address space.** `k` cells cost `k*14.34` bits. For 50k..1e9 items the
  excess over `log2 N` is 2.1..13.1 bits: **never beats a flat index**. More cells
  buys structure, not bits.
- **(b) refinement.** Subdividing the cell: max error 9.01 -> 1.00 -> 0.111 ->
  0.030 deg over 4 levels. Mean error 0.667 -> 0.0086 -> 0.0061 -> 0.0061, i.e. it
  **saturates** at ~0.006 deg, likely the float32 weight precision (needs a
  float64 check before trusting deep levels). Only the worst case keeps improving.
- **(c) concatenating the member cells as one block address destroys locality**:
  mean step 1.15 deg (k=1) -> 59.8 / 70.5 / 75.7 deg (k=2,3,4), even when sorting
  by the coarse key only. The block address must be computed from the block's
  **own mean direction**: locality stays 1.15-2.27 deg.
- Chain depth is set by `N/cells`, not by dof: max chain 18 at 50k blocks over
  20736 cells, 8 at 25k blocks.

## Bugs found on the way (fences)

- quaternion at 180° has `w = 0`: canonicalising by `w` alone counts `(0,1)` and
  `(0,-1)` as two → flip by the first non-zero component instead.
- the exact pole gives `atan2(±0, ±0)` which scatters longitude → put sampling
  grids at cell centres, never on the edge.

## Files

- `epic_sphere_addr.py` — equal-area encode/decode + gear angles
- `epic_sphere_probe.py` — stage 1 (rotation counts, degree, coverage)
- `epic_sphere_test.py` — unit + mutation tests
- `epic_sphere_tensor.py` — real GGUF tensor measurement
- `epic_sphere_scale.py`, `epic_sphere_tensor_scale.py` — the scale law
- `epic_sphere_structure.py`, `epic_sphere_frame.py` — where the clustering sits

Run: `python epic_sphere_probe.py` · `python epic_sphere_test.py` ·
`python epic_sphere_tensor.py F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf`

## Verdict

The equal-area epic-sphere address is a correct, uniform coordinate on S² and
holds on real weights (entropy within 0.03 bit of the maximum). It is a
**coordinate/index**, not a lossless codec per element: 2 dof give 20736s² slots
and real directions collide at the birthday rate. Real weight directions are
uniform except for axis-aligned sparsity. No core consumer → stays in
experiments.

## Next

- If a consumer appears (DRamTile seek path, KV zone, tensor routing), wire it there.
- Otherwise the open question is whether a rotated frame (principal axes of the
  tensor) removes the axis-aligned heat and leaves any rotation-invariant structure.
