# WP10 — Shape-agnostic carving research method

## Hypothesis
The carving unit need not be a circle/phasor ring. Alternative loci (polygon, Lissajous, spline, spiral tree, integer grid) may offer different margin/error/latency trade-offs. Geometry that packs points farther apart in the 2D decode plane should reduce misses; geometry with clustered points will miss.

## Prior-art gate verdict
`new` — no shape-agnostic carving implementation exists in indexed files.
Evidence:
- `trail ask "shape-agnostic carving arbitrary shape epicycle wavelet polygon Lissajous"` returned only torus knot (rejected for ANN, not a shape) and existing wavelet/epicycle files.
- `trail grep "epicycle"` shows only circle/ring implementations (`core/geo_epicycle_chain.h`) and data-dependent S-transform (`experiments/Wave-Geometric FP16 Engine/wgfp16_wavelet.py`).
- `git log --all -S "shape_agnostic"` and `git log --all -S "research-shapes"` empty.
- `docs/SHORTREF-WORK-PACKAGES-2027-01-01.md` lists WP10 not started, waiting WP6 baseline.
- `experiments/epicycle-seed-chain-probe/RESULTS.md` shows ring mode 16-32x larger than raw.

## Method
- Same fixtures, ring count (R=3), point count (K=64), sample count (L=8) for every shape.
- Encode: waveform[t] = sum_rings rotate(shape_r[value_r], freq_r*t).
- Decode: DFT bin per freq -> nearest shape point.
- Metrics: exact roundtrip rate, miss rate, max/mean value error, margin (nearest vs second-nearest distance ratio), encode/decode latency, bytes ratio vs raw, determinism.

## Shapes
- circle: baseline phasor ring (existing).
- polygon4, polygon6: points sampled along regular polygon perimeter.
- lissajous_3_2: points along Lissajous curve.
- spline_catmull: points along closed Catmull-Rom spline.
- spiral_tree: points along logarithmic spiral (tree-like recursion proxy).
- grid_basis: integer grid (arbitrary basis proxy).

## Limitations
- WP6 Engine1 two-pass peak attenuation/wavelet flags/timeline not implemented; this probe uses waveform-proxy storage only.
- True S1/S2 per D8 (setting+wavelet+flags+timeline+headers) not measured here.
- Rotation of non-circular shapes across samples requires rounding; results reflect this proxy.
- No production consumer; promotion requires owner approval.