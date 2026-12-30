# Totem promotion to a lower Matryoshka tier (2026-12-21)

Probe: `experiments/totem-promote-matryoshka-2026-12-21/probe.py`
Raw output: `results.txt`
Question (owner): as totems multiply, can the cold ones be promoted to a lower
Matryoshka tier (store the 256-d prefix) instead of keeping every totem at 768?

## Setup

- Real SciFact vectors from `experiments/ann-vs-spanning-2026-12-10/build`
  (5,183 docs x 768, 300 queries with qrels, nomic-embed-text-v2-moe,
  Matryoshka-trained 768/512/256). Copied from the I: machine over SSH.
- Score model: `(1-a) * cos768(q, x) + a * cos_d(t, x[:d])`, d = 768 or 256,
  with `t` renormalised after truncation. Same totem in both arms.
- Two totem sources:
  - **oracle**: `t` = mean of the query's relevant docs. Leaks qrels by
    construction, so its recall is a fidelity upper bound, NOT evidence of
    totem benefit.
  - **round1**: `t` = mean of the top-2 docs of the plain 768 baseline. No
    qrels, so its recall change is a real (if small) benefit signal.
- Also: top-10 overlap between the two arms, top-1 agreement, and the gear
  variant (shortlist B=100 by the 256-d mixed score, rescore at 768 without
  the totem term).

## Results

Oracle totem:

| a | mix768 | mix256 | delta | top10 overlap | top1 same |
|---|---|---|---|---|---|
| 1/64 | .8099 | .8099 | .0000 | .993 | 1.000 |
| 1/32 | .8316 | .8249 | -.0067 | .985 | .980 |
| 1/16 | .8866 | .8733 | -.0133 | .969 | .983 |
| 1/8 | .9317 | .9284 | -.0033 | .943 | .973 |
| 1/4 | .9970 | .9870 | -.0100 | .898 | .963 |

Round1 totem:

| a | mix768 | mix256 | delta | top10 overlap | top1 same |
|---|---|---|---|---|---|
| 1/64 | .7933 | .7933 | .0000 | .993 | .997 |
| 1/32 | .7933 | .7966 | +.0033 | .982 | .993 |
| 1/16 | .7959 | .7926 | -.0033 | .970 | .990 |
| 1/8 | .8059 | .7976 | -.0083 | .952 | .990 |
| 1/4 | .7993 | .8009 | +.0017 | .910 | .980 |

Baseline (no totem) recall@10 = .7933. Gear variant (256 mix shortlist B=100,
rescore base 768) = .7933 for every a and both totem sources.

## What this says

1. **Promotion is high-fidelity at the working force.** At a = 1/16 the top-10
   overlap is .97 and the worst-case recall delta (oracle upper bound) is
   -0.0133; with a realistic totem it is -0.0033. At a = 1/64 the two arms are
   effectively identical.
2. **The a cap, not the dimension, is what degrades ranking.** Overlap falls to
   .90 at a = 1/4 while recall delta stays small because recall saturates. Use
   overlap/top-1 when calibrating, not recall alone.
3. **The gear variant throws the totem benefit away.** Shortlisting by the
   256-d mixed score and rescoring at plain 768 returns exactly the baseline
   (.7933) for every a. The totem's effect is a reordering inside the shortlist,
   so variant (a) "mix into the final score" is the only one that keeps it.
4. **Cost is 1.5x, not 3x, end to end.** The base scan still costs N*768; only
   the totem term (and totem storage) shrinks 3x: 5.31M vs 7.96M dot-products
   per query (66.7%). The totem term alone is 3x cheaper, which matters as the
   number of totems per item grows.
5. **Averaged totems keep less energy at 256 than single docs.** Mean totem
   energy in the 256 prefix is ~.39 (oracle) / .40 (round1), vs .627 for a
   single nomic doc embedding. Renormalisation is mandatory and cosine-based
   gates must be recalibrated (percentile, not raw cos) after promotion.
6. **Real totems barely help at all** (best .8059 vs .7933 baseline). This
   probe's round1 totem is a crude stand-in; the benefit claim needs the real
   totem registry with acceptance weights.

## Caveats

- One dataset, one embedder, synthetic totem construction (not the real totem
  layer), and the oracle arm leaks qrels on purpose.
- Only one totem per query. Merge-order and multi-totem weight preservation
  (the "merge in 256-d keeping total weight" point) is not tested here.
- The base scan dominates cost accounting; a system that evaluates the totem
  term only for gated candidates gets a larger relative saving.

## Next

- Export real totem vectors + acceptance weights and rerun `round1` with them.
- Calibrate the promotion gate on the 256-d cosine distribution (percentiles).
- Test merge/renormalisation: promoting two totems and merging in 256-d must
  preserve total weight and be idempotent on replay.
