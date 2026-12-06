# FINAL STATUS — Wave-Geometric FP16 Engine (2026-11-30)

## Core (lossless, code-verified)
- E1 Raw round-trip: 65536/65536 PASS
- E2 Ordered relation: swap changes address iff HI!=LO PASS
- E3 Geometry coverage: 65536 unique addresses, dense 0..65535 PASS
- E4 Waveform: inverse success 65536/65536, 0 collisions, tamper detect PASS
- Dual A/B: wave vs lookup cross-check PASS

## Upgrades (tested, PASS)
- Recursive bit-path mold (Morton/Z-order): bijection + inverse round-trip + swap + wave round-trip + code round-trip + address-only storage 65536/65536 ALL PASS
- Extended tests: deterministic, 0 collisions, tamper detect, address-only storage, noise 0 PASS, encode 1.29ms/decode 9.02ms
- Epicycle (harmonic wave): exact 65536/65536, 0 collisions, deterministic, noise tolerance tested
- Muscle (multi-string): exact 2000/2000 (2 strings x 4 harmonics), superposition separable by frequency

## Compression (ctx codec, embeddings)
- X0 baseline reproduced: gemma 13.598/13.059, ANN 13.051/11.877 b/val
- X5 reorder integrated: ANN 11.877 -> 11.779 (+0.098), gemma 13.059 -> 13.031 (+0.027), roundtrip EXACT
- X4 LO trim (lossy, pending approval): b=4 recall@10 0.9945, est 7.964 b/val

## Key insight
- Mold = rendering aid (KB, once), not storage requirement
- Core = bijection address <-> code (2 byte/code), lossless
- Wave = render on demand
- Recursive subdivision 2^n = upgrade to mold (bit-path, O(1) inverse)

## Files
- wgfp16 (2).py — core engine v0.1 (modules 01-09)
- wgfp16_epicycle.py — harmonic wave variant
- wgfp16_muscle.py — multi-string superposition
- x_recursive_morton.py / x_recursive_morton2.py — recursive bit-path mold tests
- wgfp16_ctxcodec.py — context compression (embeddings)
- x5_reorder_codec.py — reorder integration
- results/summary.md — X0-X6 experiment summary