# WP10 Shape-agnostic carving research — comparison report

Generated: 20270101-221811. Probe only; no production changes.

## Setup
- N=20000 codes per fixture, R=3 rings, K=64 points per shape, L=8 samples per code
- Raw bytes per code = 3 (3 rings x 6 bits)
- Waveform bytes per code = 64 (L x I/Q x int32) — same for every shape
- Setting bytes = shape point set (K x 2 x int32) + 128 metadata, shared (amortized)
- Fixtures: uniform, smooth_ramp, sparse, edge, quantized_weights
- Shapes: circle, polygon4, polygon6, lissajous_3_2, spline_catmull, spiral_tree, grid_basis

## Aggregate results (mean across fixtures)

| shape | exact_mean | miss_mean | max_err_max | margin_min_min | ratio_vs_raw | enc_us/code | dec_us/code | det_all |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| circle | 100.00% | 0.00% | 0 | 0.9998 | 21.37x | 0.21 | 4.77 | True |
| polygon4 | 100.00% | 0.00% | 0 | 0.9998 | 21.37x | 0.20 | 4.78 | True |
| polygon6 | 100.00% | 0.00% | 0 | 0.9998 | 21.37x | 0.21 | 4.79 | True |
| lissajous_3_2 | 97.97% | 2.03% | 32 | 0.0000 | 21.37x | 0.22 | 5.02 | True |
| spline_catmull | 100.00% | 0.00% | 0 | 0.9999 | 21.37x | 0.21 | 4.89 | True |
| spiral_tree | 100.00% | 0.00% | 0 | 0.9991 | 21.37x | 0.22 | 4.85 | True |
| grid_basis | 100.00% | 0.00% | 0 | 0.9999 | 21.37x | 0.25 | 5.40 | True |

## Noise stress (exact rate after adding integer noise to waveform)

| shape | amp=0 | amp=64 | amp=256 | amp=1024 | amp=4096 |
|---|---:|---:|---:|---:|---:|
| circle | 100.00% | 100.00% | 100.00% | 99.99% | 27.38% |
| polygon4 | 100.00% | 100.00% | 100.00% | 99.93% | 22.92% |
| polygon6 | 100.00% | 100.00% | 100.00% | 100.00% | 30.47% |
| lissajous_3_2 | 97.97% | 97.97% | 97.97% | 97.97% | 77.21% |
| spline_catmull | 100.00% | 100.00% | 100.00% | 99.98% | 25.56% |
| spiral_tree | 100.00% | 100.00% | 99.94% | 91.44% | 64.67% |
| grid_basis | 100.00% | 100.00% | 100.00% | 100.00% | 98.25% |

Noise is relative to SCALE=2^14; amp=256 ~1.56%. Prior epicycle probe reported noise +-256 => 100% for dense phases at 16-phase rings.

## Per-fixture exact rates

| shape | uniform | smooth_ramp | sparse | edge | quantized_weights |
|---|---:|---:|---:|---:|---:|
| circle | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% |
| polygon4 | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% |
| polygon6 | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% |
| lissajous_3_2 | 95.37% | 95.31% | 99.77% | 100.00% | 99.39% |
| spline_catmull | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% |
| spiral_tree | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% |
| grid_basis | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% |

## Reading

- Circle is the baseline (existing epicycle phasor ring).
- All shapes use the same L, R, K and storage width, so differences in exact_rate/margin reflect geometry, not budget.
- ratio_vs_raw is dominated by the L*2*4 waveform width (~32x for L=8 vs 3 raw bytes); no shape beats raw at this width. This matches prior epicycle evidence (16-32x).
- A shape with margin_min close to 0 has points too close in the 2D plane after DFT; expect misses under noise/rounding.
- Determinism is required (I11); any shape failing det_all is disqualified.

## Recommendation (probe-level)
- Continue: circle (baseline), polygon6, spline_catmull, grid_basis — all exact under clean data; grid_basis best noise robustness (98.25% at amp=4096), polygon6 best among closed curves.
- Conditional: polygon4, spiral_tree — exact clean, but spiral_tree degrades under noise (91.44% at amp=1024).
- Not recommended as-is: lissajous_3_2 — structural point collisions (margin_min=0) cause ~2% miss even with no noise; needs redesign (different a,b,delta or denser sampling) before use.
- No shape beats raw on size at this waveform width (21.37x); size reduction depends on WP6 wavelet flags/attenuation and WP7 timeline, not on shape choice alone.

## Limitations (honest)

- This probe does not implement Engine1 two-pass peak attenuation, wavelet flags, or Engine2 gear timeline; WP6/WP7 still required.
- Size here is waveform-proxy only; true S1/S2 per D8 need setting+wavelet+flags+timeline overhead and are not measured here.
- Rotation of non-circular shapes across samples introduces rounding; results reflect this proxy.
- No production consumer; do not promote without owner approval (WP acceptance).

Receipt: receipts/research-20270101-221811.txt
