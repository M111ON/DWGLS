# Epicycle seed-chain probe — results (2026-12-31)

Question (owner): drive seed16 through stacked recursive cycles (epicycle
chain, one ring per field) and peel back bottom-up — independent of fixed
stage sizes, bound = phases per ring only.

Setup (`probe.py`, standalone numpy, engine untouched):
- rings: colour 256 phases (freq1), symbol 4 (freq2), token 64 (freq3)
- waveform: sum of integer phasors, 1024-step circle, L=8 samples
- decode: DFT bin -> angle -> nearest phase (the "lens")
- data: real `fingerprints.seed16`, 150,000 codes

## Results

| test | result |
|---|---|
| A seed16 3-ring encode->decode | exact 150000/150000, worst margin 0.499/0.5, enc 38 ms / dec 82 ms |
| B bottom-up peel (token bin alone) | exact |
| C widened bound (4096 circle, token split 16+16 phases, 4 rings) | exact 150000/150000, margin 0.499/0.5 |
| D noise on seed16 chain (first 8192) | +-256: 100.00% · +-1024: 65.99% · +-4096: 11.95% |

## Reading

- Exactness does not depend on fixed stage sizes: C proves the same values
  survive re-rung gears (token 64-phase ring -> two 16-phase rings) under a
  wider circle. Bound is a knob, gear count is free — as owner specified.
- D is the trade-off knob: dense phases (colour 256 phases = 1.4° apart)
  are noise-fragile vs wgfp16's 16-phase rings (noise +-25% -> 99.98%).
  Phase density is where robustness is spent; choose per ring.

Related: `experiments/Wave-Geometric FP16 Engine/wgfp16_epicycle.py`
(4 nibble rings, FP16 codes, ALL PASS 65536/65536, re-run 2026-12-31).

## End-to-end chain (chain_e2e.py, same day)

Real weight bytes (nomic-embed Q3_K_M `token_embd.weight`, type 14 Q3_K,
200,000 uint16 codes viewed value-agnostically) driven through:

    codes -> ring waveform -> stride-37 scatter (20736-field capos)
          -> gather -> bottom-up peel -> original codes

| leg | result |
|---|---|
| A nibble rings (4x16ph) on real weights | exact, margin 0.500 |
| B seed rings (256/4/64) on real weights | exact, margin 0.499 |
| C container scatter/gather, 3.2M int32 stream | identical, 28 ms |
| D peel token ring alone from recovered waveform | exact |
| D full peel -> original codes | exact |

First run FAILED leg C/D: my probe's inverse direction was wrong
(gathered by x16813 in stream order instead of rebuilding by inverse
index); fixed to container semantics (cell -> weight = cell*16813 mod
20736, `tess_stride_gather`). Ring legs A/B were exact throughout —
the bug was in the probe's container replica, not the chain.

Honest bounds: codes are raw tensor bytes viewed as uint16 (chain is
value-agnostic by construction); container leg is a numpy replica of
the geo_jump placement math (byte-identity of the real packer was
proven separately, sha AB746160..46E30 both modes).

## Promoted to core + FP16-true e2e (same day)

- `core/geo_epicycle_chain.h`: Ring(freq, phases) API (encode chain /
  peel one ring / margin). Self-consistent integer phasor tables.
- `tests/test_epicycle_chain.c`: ALL PASS — T1 nibble rings 65536 codes
  exact margin 0.500; T4 noise +-1024 exact; T2 real seed16 file exact
  margin 0.499 + token-ring peel alone exact; T3 stride-37 container
  roundtrip + decode-from-container exact.
- `fp16_e2e.py`: real F16 tensor (nomic f16 `token_embd.weight` type 1,
  200,000 strided samples of 384M) through python twin of the header +
  container leg: bit patterns exact, float16 values equal (NaN-aware,
  1 NaN in sample).

## Wired into the real packer (--ring)

`tess_gguf_pack --ring`: F16 tensors go to capos as epicycle waveforms
(64B/code, marker "RING" in fml._pad, header version untouched);
`tesspack_verify` peels them back (version-aware via marker).
Proof: nomic f16 `blk.0.attn_qkv.weight` (86 capos, 114.5 MB pack)
verifies 86/86 matched 0 failed. Default mode byte-identical to the
pre-change packer (same filter, sha256 826EEE59..102 both builds).
Cost known: waveform repr is 32x raw F16 bytes.

## Inference-goal experiments (2026-12-31, owner: stable/fast/cheap)

Baseline same-session (llama-bench, RTX 5060 Ti, qwen2.5-0.5B Q8_0):
pp512 36224 t/s, tg128 474.6 t/s.

1. **Container readers peel ring capos themselves** —
   `tess_capo_load_range`/`load_elem` now branch on the "RING" marker:
   gather waveform cells by placement slot, peel nibble rings, return
   raw F16 codes. Any consumer (bridge/serve/verifier) reads ring packs
   with zero ring-specific code. Proof (`tests/test_ring_loadrange.c`):
   86 capos / 3,538,944 B decoded via load_range == GGUF bytes, twice
   (deterministic), ~465 ms → **7.6 MB/s code-decode throughput**
   (one-time at load; per-token inference untouched).
2. **int16 waveform variant** (`int16_probe.py`): amp 2^13 clips on
   nibble rings (32 samples >32767, not exact) but is safe for 3-ring
   seed config (hard bound 3*8192=24576); amp 2^12 exact everywhere
   (margin .495-.500) → wave cell 32B instead of 64B, pack halves.
   Not yet promoted to C (needs EC_AMP_BITS knob + int16 store path).
3. **Default mode untouched**: Q3_K_M filtered pack new-vs-old packer
   sha256 identical (CD602CC9..1952); epicycle C test still ALL PASS.

Verdict for the goal: ring mode buys representation/provenance, NOT
speed — it adds one-time load decode (~0.47 s per 1.77M-elem F16
tensor) and 16-32x storage. Whole-model ring packs (e.g. 384M-elem
token_embd -> ~50 s decode, ~12 GB) are not viable; ring mode fits
selected tensors / seed-size data. tok/s of the baseline path is
unchanged (decode happens at load only).

## int16 waveform promoted (--ring16, same day)

Store scaled >>2 as int16 (marker "RG16"), restore <<2 in load_range —
no amp-table fork. Proof on the same tensor: pack 60.5 MB (vs 114.5 MB
int32), load_range decode exact 86 capos (470 ms), verifier 86/86;
int32 --ring still exact; default pack sha unchanged (CD602CC9..1952).

## Runtime proof (tesspack_bridge, production path)

Tiny random F16 llama GGUF (`make_tiny_f16.py`, 21 tensors), packed
--ring16 whole (13.0 MB), loaded by `tesspack_bridge` (built with new
container header; needs -DGGML_TYPE_SIZE_DECL):
Phase A plain GGUF vs Phase B bridge-from-pack: **tokens IDENTICAL,
logits diffs=0 maxdiff=0** (8 tok, temp 0), callback pack=21/21
zero=0 errors=0. Default (onion) pack also PASS bitwise. Load cost:
bridge 115 ms vs plain 56 ms on this 0.9 MB model (ring peel at load).

## GPU run + usable recipe (2026-12-31, same day continues)

`make tess-bridge` fixed (real b13532 CUDA paths, `-DGGML_TYPE_SIZE_DECL`,
overridable `TESS_PACK/TESS_GGUF/TESS_NGPU/TESS_NGPU_A/TESS_BUFT`); bridge
Phase A now honors `TESS_NGPU_A`. Re-measured: CPU default PASS bitwise
(diffs=0, load 66.8 vs 116.2 ms); GPU host-buft (`TESS_NGPU=99 TESS_BUFT=host`)
runs on GPU (splits 22/13, callback errors=0) but tokens mismatch vs CPU ref
(maxdiff 2.0e-3) and vs GPU-device ref (`TESS_NGPU_A=99`, maxdiff 1.0e-3) —
known CUDA_Host-vs-CUDA path numerics (rounds 165/193), byte proof remains
the CPU same-backend bitwise PASS. See `HANDOFF-2026-12-31.md` at repo root.

geo_gpu_pipeline wire-in (`TESS_PIPELINE=1`): bridge builds the DRamTile
PointIndex over the pack mmap post-load (20736 entries, 1,327,104 B indexed,
verify=OK) and CPU proof still PASS bitwise; GPU run completes too.
`test_gpu_pipeline` 42/42 PASS.
