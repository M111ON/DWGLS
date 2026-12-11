# SPECTRAL-SIGNATURE-2026-12-11

Probe (archived: `experiments/spectral-signature-2026-12-11/probe.py`): is `|DFT(v)|`
a usable anchor signature, i.e. does a rotation-invariant harmonic descriptor keep
the neighbourhood that the exact cosine metric keeps?

**Data:** the real anchor centroid table `I:/tools/ann/data/memcore/kv_anchors.bin`
(K=64, dim=768, ntrained=65699, loaded with the `ANCR` header check).
**Metric:** exact top-8 by cosine vs top-8 by L2 on the descriptor; overlap@8.

## Results

| descriptor | overlap@8 with exact |
|---|---|
| magnitude `\|F\|` | **0.879** |
| `\|F\|^2` | 0.861 |
| `log1p\|F\|` | 0.881 |
| `\|F\|`, k <= 64 only | 0.686 |
| `\|F\|`, k <= 16 only | 0.461 |
| real part of F | 0.916 |
| random projection, same 385 dims (control) | **0.887** |
| plain first 385 dims (control) | **0.924** |
| random vectors, magnitude (sanity) | 0.160 (chance ~0.127) |

**Invariance (exact):** a circular shift of v changes `|F|` by at most 1.3e-15 for
shifts 1/37/137/384/767.

**Phase recovery (exact):** the shift is recovered by cross-correlation in
**256/256** cases (4 shifts x 64 anchors) - so magnitude is the bucket and the
phase is the refinement, with nothing lost.

## Verdict

- The invariance claim holds exactly: `|DFT|` is invariant to where the walk starts,
  and the lost degree of freedom is fully recoverable from the phase.
- As a **routing/bucket signature it gives no gain**: 0.879 does not beat a random
  projection of the same dimension (0.887), and plain prefix dimensions do better
  (0.924). Low frequency alone is much worse (0.461-0.686), so the neighbour
  information lives in the high frequencies that the rounding would have to keep.
- This is a measured no-benefit, not a failure: it agrees with the standing policy
  (memory #7784) that spectral methods stay an optional observer and are not
  embedded into Wang identity, storage or tensor routing until real spectral
  input shows a measured benefit.

Use what is proven: the exact (magnitude, phase) split when a rotation-invariant
key is genuinely wanted. Do not use `|F|` as an anchor bucket id.
