# WP6 epicycle engine probe

Faithful composition of the owner design in `EPICYCLE-SPEC.md`:
LCC registration -> coarse ring estimation -> dual-line actual pass
(wavelet form with peak flags + attenuation) -> size check ->
Engine2 gear-coordinate timeline (`setting + timeline` redraw).

## Files

| File | Role |
|---|---|
| `EPICYCLE-SPEC.md` | 7 design rules restated + primitive mapping + frozen probe choices |
| `epicycle_engine.py` | coarse peel estimator, Engine1 lines 0/1/2, Engine2 timeline, CRC records, standalone decoders |
| `test_epicycle.py` | 25 checks (independent LCKey spec formulas, input-code oracles, CRC mutation, reverse-walk refusal) |
| `run_epicycle_probe.py` | fixtures x shapes x forms runner |
| `fullmodel_gpu.cu` + `run_fullmodel_gpu.py` | full-model GPU measurement (Qwen2.5-0.5B Q8_0, every code on GPU) |
| `run_fullmodel_probe.py` | CPU full-model runner (killed at ~11 min; kept as probe history) |
| `nibble_writeback_probe.py` | documented bit-ring route demo (core `geo_epicycle_chain.h` mirror, exact bytes) |
| `EPICYCLE-LEDGER.md` | measured size ledger + receipts |

## Run

```text
python test_epicycle.py        # 25/25 PASS
python run_epicycle_probe.py   # regenerates EPICYCLE-LEDGER.md + receipts/epicycle_probe.txt
# full model (GPU): build with vcvars64 + cu13 nvcc -arch=sm_120, then
python run_fullmodel_gpu.py    # FULLMODEL-GPU-LEDGER.md + receipts/fullmodel_gpu.txt (~17 s)
```

## Verdict (measured)

- LCC registration: 60,000 positions -> 60,000 keys, 0 collisions.
  Coarse pass estimates R=3 on circle/polygon6/grid_basis.
- Engine1 waveform forms decode exact 100% but FAIL the 1.20x ceiling:
  normal 21.33x, peak-tamed 22.00x (flags are additive), scaled-int16
  10.67x vs WP10 raw (3 B/code).
- Engine2 timeline: 0.7509x raw3, lossless 100% on all rows.
- Engine2 reverse walk (reset-0, backward peel): exact on
  circle/polygon6 with residual_max=0; collided lissajous points are
  refused with CorruptError instead of being trusted.
  Honest note: its win is bit-packing the codes (18 vs 24 bits/code);
  the epicycle wavelet is the redraw/render path, not compression.

Full model (Qwen2.5-0.5B Q8_0, GPU, every code): E2 = 0.2647x payload
(EXPECT), E1 analytic FAIL (7.53x/7.76x/3.76x vs payload), GPU reverse
mismatch=0 residual_max=0 on all 78,770,928 codes, wall 17.18 s
(kernel 1.30 s). BUT weights->codes fidelity is catastrophic under
the per-tensor-amax (w,0) projection: MAE_int 16,123.9/16,384 (98%),
exact 0.13% — typical weights sit far below amax while every ring
point is at full radius (sample corr 0.74: direction partially
preserved, amplitude inflated ~43x RMS). Sizes pass trivially (packed codes); the
projection is not a viable weight codec as-is.

Documented exact write-back route (core gears, demoed): nibble
bit-rings 4xRing(k,16) on real Q8_0 bytes -> peel -> bytes EXACT
(200,000/200,000 per ring), packed ratio 1.0000x payload (lossless
transcode, not compression). Contour gauge itself (octagram docs)
remains theory-only/unproven roundtrip; bit rings sidestep it.

Next: owner decision whether codes->wavelet rendering (Engine2 as
render layer) is the product shape; weights->codes quantizer and
full-pack runs remain open. Probe only; no `core/` promotion.
