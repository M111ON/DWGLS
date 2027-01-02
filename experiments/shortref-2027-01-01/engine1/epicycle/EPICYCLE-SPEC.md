# WP6 Epicycle Engine — spec restated from owner design (2027-01-02)

Status: experiment-only (`experiments/shortref-2027-01-01/engine1/epicycle/`).
No production consumer; do not promote to `core/` without owner approval.
This spec restates the owner design (same design recorded in
`docs/SHORTREF-DESIGN-2027-01-01.md` §4.8) as explicit rules and freezes
the probe choices. The earlier byte-codebook probe in `../` is a
different, simpler model; this folder implements the epicycle form.

## Design rules (owner)

1. **LCC registration.** Project weights into accessor boxes labelled
   with LCC keys and register them in the system. Every weight
   coordinate gets a traceable address before carving.
2. **Coarse pass.** Run one coarse round over the epicycle carving to
   estimate how many recursive circles (rings) are needed.
3. **Actual pass, dual line.** Run the real pass with two lines at
   once: line A normal; line B peak-taming — high peaks are tapped
   down so the `lowest:highest` range narrows toward the centre as
   much as possible. Peak flags and the attenuation rate are recorded.
4. **Coordinate collapse.** Coordinates of a vector of any dimension
   are converted into one single dataset.
5. **Wavelet form.** The data is carved into wavelet (waveform) form
   carrying peak flags + attenuation rate in the setting.
6. **Size check.** Check whether the total size is smaller. If it is
   still very large, add Engine 2.
7. **Engine 2 timeline.** Put the coordinates of every epicycle gear
   (ring) into a timeline, like a video recording. Then
   `engine setting + timeline` redraws the wavelet lines back.

## Mapping onto existing primitives (prior-art gate: extend, not new)

| Design element | Existing primitive | Evidence |
|---|---|---|
| LCC registration | `LCKey{box,pair,inner}` index bijection | `core/tess_lettercube.h:117-145`; core test 21/21 (`a0a55a1`) |
| Epicycle rings | `EcRing{freq,phases}`, `ec_encode_chain`, `ec_decode_ring` | `core/geo_epicycle_chain.h:44-116` |
| Shape loci (circle baseline) | WP10 `shape_framework.py` encode/decode (NP implementation of the same ring model over arbitrary shape point sets) | `../research-shapes/shape_framework.py`; WP10 COMPARISON.md |
| Coordinate collapse | row-major flatten `[N][R] -> codes` | `shape_framework.encode` input layout |
| Setting record + CRC | tess CRC-64 params | `core/geo_tess_container.h:579` |
| Size tiers (D8) | expected `<1.00x raw`; hard ceiling `1.20x raw` | `docs/SHORTREF-DESIGN-2027-01-01.md` D8 (corrected 2027-01-02) |

Verdict: `close-but-different on one axis` — the primitives exist, but
no code yet composes them into the two-pass dual-line engine with a
setting record and the Engine1->Engine2 size decision. This probe is
that composition; it adds no new geometry.

## Frozen probe choices

- Input: WP10 fixture codes `(N=20000, R=3, K=64)` (collapsed
  coordinates). Weights->codes quantization is out of scope for this
  slice and is a declared lossy choice when used later.
- Shapes: `circle` (baseline), `polygon6`, `grid_basis` (WP10 shortlist).
- Coarse pass: peel rings bottom-up from the sample waveform;
  `R_est` = smallest ring count whose reconstruction residual is 0.
- Engine1 (wavelet form, three line variants):
  - line 0 normal: int32 waveform, no taming.
  - line 1 peak-tamed: samples with `|x| > T` (T = 90th percentile of
    |waveform|) have their excess scaled by `alpha = T/max|x|`;
    per-sample flags bitmap stored; decode untames then nearest-code.
  - line 2 scaled-int16: whole waveform linearly scaled to int16
    (best-case waveform storage, no flags).
- Engine2 (timeline): setting + packed gear coordinates
  (`ceil(log2 K)` bits per ring value, row-major) + CRC trailer.
  Decode reads the timeline standalone (forward unpack);
  `decode_engine2_reverse` additionally walks it BACKWARD per the
  owner rule — reset to 0, last code -> first, rings peeled in
  reverse order (subtract each ring's contribution after its DFT
  decode) until the residual is exactly 0; any disagreement with
  the timeline raises CorruptError. The runner additionally
  verifies wavelet redraw via the WP10 encoder/decoder pair.
- Setting record (48 B header, LE): magic `SRE2`, version,
  engine_id (1/2), line_id (0/1/2), shape_id, N, ring_count, K, L,
  lcc_formula_id, alpha f32, threshold i32; then flags (line 1 only);
  then payload; CRC-64 trailer over all preceding bytes.
- Size ledger: `S1`/`S2` = exact serialized length vs WP10 raw
  (3 B/code) and vs packed-codes raw (`R*6` bits/code).

## Honest expectations (from prior measurement)

- Waveform storage was measured at 21.37x raw (WP10) — Engine1 forms
  are expected to FAIL the 1.20x ceiling; the probe exists to measure
  the owner's exact dual-line form, not to assume the outcome.
- Engine2 stores the gear coordinates themselves, so it is lossless
  by construction; any size win vs raw packing comes from bit
  packing, which the ledger states explicitly.
