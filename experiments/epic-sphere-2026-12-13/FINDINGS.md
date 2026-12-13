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
  0.030 deg over 4 levels. The mean error 0.667 -> 0.0086 -> 0.0061 -> 0.0061
  looked saturated, but that was the `acos` measurement losing precision near 1.
  Re-measured with `atan2` (`epic_sphere_lod.py` section 5) the mean keeps falling
  0.651 -> 0.0046 -> 4e-5 -> 0 and **float32 matches float64**: deep levels are
  limited by neither the map nor the data grid.

## LOD composition with a breathing / magnifier pointer (`epic_sphere_lod.py`)

The pointer has two behaviours: breathing (reserve address space, commit pages on
demand) and magnifier (zoom at the seeker, bounded by the Voronoi mask). Measured:

- **Nesting.** Each level subdivides the cell by 144 x 144, so every level is
  exactly equal-area (solid angle `4pi/20736^(k+1)`). The level-3 spread of
  1.6e-8 is float64 precision, not geometry.
- **Prefix.** A cell's LOD subtree is one contiguous address range only in
  **Morton order** (parent digit most significant): 1.000 at every level.
  Row-major raster order fails it (0.007), because a parent is a 2D window, not a
  range. So: **Morton for hierarchical queries, row-major for locality**, and they
  are different layouts of the same cells.
- **Page cost.** Reserved space grows 20736x per level (40 -> 8.4e5 -> 1.7e10 ->
  3.6e14 pages at 512 cells/page), but a fixed-cell seeker window commits only
  1.6-2.2 pages at every level, because neighbouring cells share high digits.
  Committed fraction: 3.8e-2 -> 1.9e-6 -> 9.1e-11 -> 4.6e-15.
- **Query margin.** A point inside angular radius theta can sit one cell radius
  outside its cell centre, so the window must be widened by the cell radius: at
  r-1 points inside theta are missed (10-16 out of 200k). The dense window grows
  20736x per level, but **occupied cells and pages stop growing once the ball
  holds all the data** (~60 cells / ~60 pages at theta=2 deg), i.e. sparse descent
  costs O(points), not O(grid).

Verdict: LOD composes with the pointer, provided the address layout is Morton for
the hierarchy and the descent is sparse. Dense windows at deep LOD are not viable.
- **(c) concatenating the member cells as one block address destroys locality**:
  mean step 1.15 deg (k=1) -> 59.8 / 70.5 / 75.7 deg (k=2,3,4), even when sorting
  by the coarse key only. The block address must be computed from the block's
  **own mean direction**: locality stays 1.15-2.27 deg.
- Chain depth is set by `N/cells`, not by dof: max chain 18 at 50k blocks over
  20736 cells, 8 at 25k blocks.

## Icosphere check (`epic_sphere_ico.py`)

Another session proposed a unified triangle-mesh engine (icosphere + torus under
one 1->4 subdivision) and an "untwist" view with holonomy tracking. Only the
parts that survive a measurement:

- **Arithmetic: an icosphere can never hit 20736.** `faces = 20*4^n = 5*2^(2n+2)`
  and `20k^2` always carry exactly one factor 5, while `20736 = 2^8*3^4`.
  Nearest is `k=32` -> `20480 = 2^12*5` (-1.23%). So an icosphere is a different
  prime basis, not another chart of the same address space.
- **Geometry: icosphere wins the worst case decisively.** Exact covering radius
  (farthest point of a cell from its centre) vs packing radius (nearest edge):

| chart | cells | covering | packing | covering/packing |
|---|---|---|---|---|
| ico L4 | 5120 | 2.734 | 1.070 | 2.55 |
| ico L5 | 20480 | 1.368 | 0.535 | 2.56 |
| ico L6 | 81920 | 0.684 | 0.267 | 2.56 |
| latlong 144x144 | 20736 | 6.756 | 0.147 | 45.9 |
| latlong 128x160 | 20480 | 7.167 | 0.140 | 51.1 |

Lat-long is 4.9x worse in the worst case and 18x worse in balance. Its tight
packing radius exists only near the poles, which is exactly the imbalance.
- **Locality: no penalty.** 200k real directions sorted by icosphere face id
  (subdivision order is already Morton): mean step 1.072 deg; lat-long row order
  0.996 deg; shuffled 89.7 deg. Both are ~90x better than random.
- **Holonomy: the fixed pi/3 claim is wrong.** Parallel transport around a
  spherical triangle returns exactly the enclosed solid angle (0.048216 vs
  0.048216 at 0.05 rad; 19.607 vs 19.607 at 1 rad), i.e. Gauss-Bonnet `A/R^2`,
  not a constant defect at the 12 valence-5 vertices. Consequence: in a local
  read window the correction is ~0, so "minimal state" is even more true than
  claimed and no vertex bookkeeping is needed.
- **Topology (keep).** `S^2` and `T^2` are not homeomorphic (`chi` 2 vs 0,
  `pi_1` = 0 vs `Z^2`). Adopt the useful part: one triangle-mesh engine with the
  gluing rule as config, and torus as a **separate topology option**, never a
  replacement of the sphere address. Correction to the paste: the great
  dodecahedron is `chi = -6` (genus 4), not `chi = 0`.

Verdict: icosphere is the better **geometry** and the wrong **arithmetic** for
the locked 20736 coordinate. Keep it as an option only when a factor 5 is
acceptable, or as the reference mesh for measuring a chart.

## Golden ratio and pi (measured 2026-12-13)

- **phi is a placement tool, not a count.** The golden-angle (Vogel) sphere with
  exactly 20736 points keeps the count 2,3-smooth and beats every chart on
  geometry: covering radius 1.005 deg (ico L5 1.368, latlong 6.756) and balance
  1.63 (ico 2.56, latlong 45.9). What it loses is structure: no 1->4 hierarchy,
  and consecutive points jump 99.3 deg (the golden angle), so index order has no
  locality unless a 2D band+azimuth order is imposed.
- **pi cannot be a basis.** pi is transcendental, so `Z[pi]` is dense in R: no
  discrete lattice, no finite address. It stays a metric constant (the `4pi`).
- **phi can be a basis but buys nothing for counting.** `Z[phi] = {a + b phi}`
  is a real discrete rank-2 lattice and icosahedron coordinates live in it, but
  a cell count is an integer: the prime factorization is what the address
  algebra sees, and `144 = 2^4*3^2` regardless of `144 = F(12)`.
- `144 = F(12) = 12^2`, and it is the only non-trivial Fibonacci number that is
  a perfect square (proved). A nice coincidence, not an address property.

## 324-root hierarchy (`epic_sphere_324.py`)

Proposal: `20736 = 324 * 4^3` with `324 = 2^2*3^4`, a 324-face base mesh from a
golden-angle seed (`F = 2V - 4`, so 164 points) refined three times 1->4.

- **Arithmetic and hierarchy: yes.** Exactly 20736 leaves at L3, `leaf = root*64
  + path`, 324 contiguous blocks of 64, prefix query and LOD descent work, and
  no factor 5 enters.
- **Equal-area: no, and subdivision cannot fix it.** Geodesic 1->4 subdivision
  preserves the area ratio almost exactly (1.588 -> 1.632), so the base mesh is
  the final quality:

| variant | base area max/min | L3 area max/min | covering | ratio | min angle |
|---|---|---|---|---|---|
| A golden 164 | 1.588 | 1.632 | 1.829 | 4.49 | 39.1 |
| B compound 82+82 | 67.9 | 70.3 | 2.369 | 9.40 | 1.87 |
| C A + 40 relax | 1.907 | 1.944 | 1.471 | 3.21 | 47.5 |
| ico L5 (reference) | exact | exact | 1.368 | 2.56 | 60 |
| latlong 144x144 | exact | exact | 6.756 | 45.9 | - |
| golden points only | - | - | 1.005 | 1.63 | - |

- **Locality is fine**: mean step 1.028 (A) / 1.048 (B) / 1.050 (C) deg vs 89.7
  shuffled, comparable to icosphere (1.072) and lat-long (0.996).
- **The "compound = two identical halves" construction is arithmetically
  incompatible with a clean seam.** A hemisphere with `V = 82 + b` vertices and
  `b` boundary vertices has `F = 2V - 2 - b = 162 + b`. `F = 162` needs `b = 0`,
  i.e. no equator vertices, so the only way to get 324 faces from a mirror pair
  is to triangulate straight across the equator: that is exactly where the
  slivers come from (min angle 1.87 deg, area ratio 68).

Verdict: the 324-root hierarchy is a legitimate 20736-preserving hierarchy, but
it does not reach equal-area and does not beat an icosphere on the worst case.
For the best geometry alone, the plain golden-angle point set (1.005 deg) wins
and has no hierarchy at all.

## Cube-sphere and HEALPix (`epic_sphere_cube.py`)

Proposal: the 5 comes from the icosahedron's 5-fold symmetry, so use a cube-sphere
(6 faces, equiangular mapping, no pole) or HEALPix (`12*Nside^2`, exact equal area).

- **The 5-source argument is right.** Tetrahedron, cube and octahedron are
  `{2,3}`-smooth; only icosahedron and dodecahedron carry 5.
- **But neither reaches 20736.** `6k^2 = 20736 -> k^2 = 3456 = 2^7*3^3` (not a
  square, `k = 58.788`), and `12*Nside^2 = 20736 -> Nside^2 = 1728`
  (`Nside = 41.569`). Nearest cube-sphere: `k=59 -> 20886 = 2*3*59^2` (carries
  59), `k=64 -> 24576 = 2^13*3` (2,3-smooth).
- **A rectangular face p x q cannot be glued for any p != q.** At a cube vertex
  three faces meet, each contributing one edge of length p and one of q, so
  every incident edge is counted twice: `2(e1+e2+e3) = 3(p+q)`, and each e is p
  or q, i.e. `e1+e2+e3 = 3p + k(q-p)` for k = 0..3. Matching gives
  `k = 3/2`, impossible. So 48x72, 64x54 and every other rectangle fail, and a
  square grid leaves only `6k^2`.
- **Geometry: the best structured chart measured so far.**

| chart | cells | covering | ratio | area max/min | locality |
|---|---|---|---|---|---|
| cube k=59 | 20886 | 1.235 | 2.26 | 1.40 | 0.916 |
| cube k=64 | 24576 | 1.139 | 2.26 | 1.40 | 0.878 |
| cube 48x72 | 20736 | 1.276 | 2.84 | 1.40 | - (not gluable) |
| ico L5 | 20480 | 1.368 | 2.56 | exact | 1.072 |
| latlong 144x144 | 20736 | 6.756 | 45.9 | exact | 0.996 |
| golden points | 20736 | 1.005 | 1.63 | - | none |
| flat torus 144² (analytic) | 20736 | 0.997 | 1.414 | exact | best |

The flat torus row is exact, not measured: with the total area fixed at `4pi`,
the side is `2*sqrt(pi)`, the cell `2*sqrt(pi)/144`, so covering =
`sqrt(2*pi)/144` = 0.997 deg, packing = `sqrt(pi)/144` = 0.705 deg, ratio =
`sqrt(2)`. On a flat torus every split `n_lat*n_lon = 20736` is equally uniform
(the pole cap 6.756 deg is 100% curvature), so the chart choice collapses to a
choice of aspect. The one caveat: the seam is glued, so a neighbour query near
an edge returns points from the opposite side - correct only if the space is
genuinely periodic (phase, angle, FFT bin) or the query never crosses it.
Measured on real directions (`epic_sphere_torus.py`): the azimuth seam is
genuine (mean angle 2.07 deg across the seam vs 2.08 inside) but the z seam is
not (166.6 vs 1.46 deg), because the pole does not touch its antipode.

So the cube-sphere beats the icosphere on every measure at a comparable count,
and its cell area spread is 1.40 (the "1.x" claim holds). It still loses to the
plain golden-angle point set, which has no structure at all.
- **HEALPix** is exactly equal-area but has the same count problem, plus 12
  special base pixels; not measured here beyond the arithmetic.

## Diagnostic consumer (`epic_sphere_diag.py`)

The one use with a real consumer today: any tensor tool can call it. For each
tensor it samples directions, bins on `144x144`, and reports `chi2/df` in the
index frame, the mean over 8 random rotations (the rotation-invariant part), the
entropy, the max cell and the cells hit. Verdict: uniform if both are near 1,
frame-dependent if the base is over 2x the rotation mean, else clumped.

On Qwen3-Embedding-0.6B (Q8_0, 200k directions per tensor): every tensor is
uniform (`H = 14.25` of 14.34 bits) with a mild frame-dependent excess
(`chi2/df` 1.17-1.24 vs 1.01-1.06 rotated) and max cell 45-60 vs ~23 expected
for a uniform hash. Self-test: uniform 0.99, great circle 493 (clumped), point
clusters 7.6 (clumped).

Across 5 GGUF models `chi2/df` follows the quant type (Q8_0 1.2, Q6_K 4-5,
Q4_K 20), and the null test below shows that is quantization, not the weights.

## Rotated principal frame (`epic_sphere_pca.py`)

Open question: does rotating to the principal axes remove the axis-aligned
heat, and what is left that no rotation removes? One model per quant, 200k
directions, `chi2/df` never compared across quant types.

Q8_0 (Qwen3-Embedding-0.6B):

| tensor | base | rot-mean | pca (best z) | anisotropy | matched-cov |
|---|---|---|---|---|---|
| token_embd | 1.184 | 1.047 | 1.037 | 1.005 | 1.006 |
| blk.0.attn_v | 1.190 | 1.024 | 1.016 | 1.007 | 1.009 |
| blk.0.ffn_up | 1.203 | 1.024 | 1.034 | 1.006 | 0.998 |

- **The principal frame is not special.** `pca(best z)` ~ `rot-mean` (within
  noise): any rotation removes the heat, so there is no frame to lock.
- **Nothing rotation-invariant is left**: the residue is 1.02-1.05, i.e.
  uniform. The direction covariance is isotropic (anisotropy 1.005-1.007) and a
  cloud with the same covariance gives `chi2` ~1.0, so the heat is not the
  second moment (an ellipse) but higher-order discreteness.
- **It is the quantization codebook, not the weights.** On attn_v: real 1.190,
  re-quantize(real) 1.196, Gaussian cloud 1.020, Gaussian+quantize 1.178, real
  dithered by one Q8 step 1.007. Near-zero component share: real 2.28%,
  Gaussian+quant 2.25%, Gaussian 0.31%. The axis-aligned "sparsity" is what
  Q8_0 does to a smooth distribution.

Q6_K (Qwen3-4B-Q4_K_M, blk.0.attn_v, 2560x1024): base 210.3, rot-mean 213.4,
pca 211.1-211.9, anisotropy 1.009, matched-cov 0.989, unique directions 27.4%
(73% of triples are exact repeats), near-zero 35.2%, dithered one 6-bit step
22.3. Here the heat is **rotation invariant** - not axis alignment at all - and
it is still the codebook: a 6-bit block has few distinct values, so directions
repeat and cluster on a discrete set. The dither step for K-quants is
approximate ((max-min)/63 per 32 values while Q6_K scales per 16), so the
residual 22 is not claimed as real structure.

Verdict: the "axis-aligned heat" is a quant artifact in both quants, with two
signatures (frame-dependent at Q8_0, rotation-invariant at Q6_K). Do not lock a
PCA frame and do not read the heat as weight structure.

## Hexagonal lattice on the torus (`epic_sphere_hex.py`)

Question: a hex lattice gives covering/packing `2/sqrt3` = 1.155 instead of
`sqrt2` = 1.414, but the address would stop being a product grid. Measured on
the same 20736 points (area 4pi, spacing `a` = 0.026453 rad = 1.5157 deg):

| chart | covering | packing | ratio |
|---|---|---|---|
| square 144x144 | 0.997 | 0.705 | 1.414 |
| hex nearest (Voronoi) | 0.875 | 0.758 | **1.155** |
| hex rhombus cell (floor) | 1.313 | 0.758 | 1.732 |

- **20736 closes exactly and stays 2,3-smooth**: periods `144 e1` and `144 e2`
  (det 20736), roundtrip 20736/20736, 6 neighbours all at `a`. In fact a hex
  lattice on a torus exists for any `N` (the periods are an integer sublattice,
  det `N`), so the count stops being tied to a square. Smoothness only matters
  for refinement: `144 = 12^2`.
- **The address is still a product grid.** With periods `144 e1`, `144 e2` the
  index is `(i mod 144, j mod 144)` - the "non-product address" worry is false.
  What changes is the metric: 6 neighbours at `a` instead of 4 at `c`, so
  Morton, row-major and the LOD results carry over unchanged.
- **Hex wins the flat torus, loses on S^2.** Covering is 0.875 vs 0.997 (the
  measured max matches: 0.8749). But on 200k real directions the angular error
  is mean 0.684 / max 7.72 vs square 0.649 / 6.756: the hex Voronoi cell reaches
  2/3 in an axial coordinate while a square cell stops at 1/2, and the pole
  turns a z error into a large angle. Hex for a flat index (phase, FFT bin,
  index-only), square for a direction chart.
- **The rhombus cell is not the Voronoi cell.** If the index must name a region
  (decode = cell centre), floor binning gives covering 1.313, worse than the
  square torus; hex only pays off with nearest-point decode.
- **The z seam becomes structural.** Nearest encode crosses it for 1.38% of
  directions and a naive decode is then up to 180 deg off (mean 1.21 vs 0.68
  seam-aware); row-major locality is 1.556 deg with 635 steps >90 deg vs 1.004
  with 10 for the cell order. The z seam was already known to be a lie.

Verdict: hex is the better lattice for a flat index and the worse chart for
directions; it does not replace the square direction address.

## Quantization null (`epic_sphere_quant_null.py`)

The chi2/df ordering by quant type could be the quantizer lattice: L values per
weight give ~`L^3` directions, and `16^3 = 4096` is below the 20736 cells. Tested
on `qwen3-06b-base-q4km`:

| type | L^3 | L^3/20736 | real | gauss null | global perm | sub-block perm | real rotated |
|---|---|---|---|---|---|---|---|
| Q6_K | 262144 | 12.6 | 4.145 | 10.561 | 2.844 | **4.080** | 2.664 |
| Q4_K | 4096 | 0.20 | 20.046 | 607.9 | 1.062 | **19.069** | 17.041 |

- A Gaussian rounded to L levels is the wrong null (608 vs 20): it ignores the
  per-sub-block min offset and over-produces exact repeats.
- Permuting all values (same marginal, same lattice) gives ~1: the marginal
  distribution alone is innocent.
- Permuting inside each scale-sharing sub-block (32 values for Q4_K, 16 for
  Q6_K) reproduces the real value: 19.07 vs 20.05, 4.08 vs 4.15.

So the clumping is the shared scale and min of a sub-block, i.e. quantization,
not weight structure. No excess is claimed until a null that models the
K-quant exactly is compared.

## geo_bub consumer (`epic_bub_test.c`, C)

`20736 = 81 * 256 = 3^4 * 4^4` fits `core/geo_bub.h` exactly: sector = 81
equal-area latitude bands (the `3^4` half), path = 256 azimuth cells = `4^4` =
depth 4 of the fan-4 presence tree. All checks pass:

- T1 roundtrip 0/20736 bad
- T2 every prefix of a leaf is present, and only the path is materialized:
  5 non-zero nodes out of 341 reserved
- T3 the path digits recovered from the leaf index equal the base-4 digits
- T4 two distant leaves share only the root (`nz` 9 = 5 + 5 - 1)
- T5 `bub_valid_L` accepts the single-leaf tree

The whole field reserves `81 * 341 = 27621` cells while one seeker commits 5.
Build: `gcc -O2 -std=gnu11 -I../../core -o epic_bub_test.exe epic_bub_test.c`.

## Format independence (`epic_sphere_formats.py`)

The address needs only a flat float array. One real GGUF tensor round-tripped
through `.npy`, `.safetensors`, `.pt` and `.onnx` (read by both `onnx` and
`onnxruntime`) gives identical values and the same statistic: `chi2/df` 1.2364,
`H` 14.2464 in all five. So GGUF (llama.cpp's format) is one reader among many;
PyTorch and ONNX work unchanged. The only per-format work is getting the tensor
out, and dequantizing a QDQ ONNX first.

## WebGL viewer (`epic_sphere_view.html`, `epic_sphere_charts.js`)

Self-contained page: the cell centres of each chart coloured by that cell's
covering radius on one shared scale, drag to rotate, one button per chart. The
data path is checked against the Python probes in node (lat-long 6.7563,
cube k=64 1.1389, icosphere L5 1.3676 - identical), and `epic_sphere_view_test.js`
stubs the DOM and WebGL to check the page's data path (62208 floats uploaded,
4 buttons). Rendering itself needs a real browser, so it is unverified here.
Only direction binning is WebGL1-safe; tree descent and Morton need WebGL2
(`uint` + bit ops).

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
- `epic_sphere_lod.py` — LOD: nesting, Morton prefix, page cost, query margin
- `epic_sphere_pca.py` — principal frame vs random rotation, matched covariance,
  codebook (re-quantize, dither)
- `epic_sphere_hex.py` — hex lattice on the torus: address, covering/packing,
  real-direction error and locality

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
- The rotated-frame question is closed: no frame removes the heat because the
  heat is the quantization codebook, not weight structure (see the PCA section).
  The hex lattice is settled too: better flat index, worse direction chart.
