# X0-X6 summary (2026-11-30)

## X0 baseline (reproduced, ALL PASS)
- gemma: plain 13.598, ctx 13.059 b/val
- ANN 1000: plain 13.051, ctx 11.877 b/val

## X1 expand context (honest train/test)
- baseline prev>>2+sign: gemma 5.089, ANN 3.887 (HI b)
- (a) dim index: 5.778 / 3.957; (b) prev full: 5.216 / 3.909; (c) two-prev: 5.216 / 3.973; (d) adj dim: 5.752 / 5.090; (e) dim+prev: 6.927 / 4.532
- Result: none beat baseline (>=0.02). Keep baseline context.

## X2 context mixing
- Weighted mix lam=0.5: ANN 3.867 (gain 0.020), gemma 5.118 (worse).
- Fallback variants worse. Candidate only; marginal and not robust across datasets.

## X3 predictor low-rank + residual
- mean: gemma 13.583, ANN 11.977 (worse than baseline)
- svd k=8: 14.305 / 12.299; k=32: 16.153 / 13.463
- Result: factor cost dominates; no pass.

## X4 LO trim (lossy, needs approval)
- b=2: cos 1.000000, recall@10 0.9985, est 9.964 b
- b=4: cos 0.999994, recall@10 0.9945, est 7.964 b
- b=6: recall 0.9715 (<0.99); b=8: 0.9205
- Candidate b=4 (lossy, requires Po approval).

## X5 reorder rows
- greedy NN: HI cond 3.694 vs 3.924 (gain +0.230, net +0.205 after perm cost 0.025) on 2000 rows.
- PC1 sort: worse (-0.084).
- Candidate: greedy NN reordering.

## X6 rank energy (real weights, Qwen3-0.6B)
- Weights not low-rank: rank-8 energy 3-17%, rank-32 8-27%.
- LittleBit full form not justified without QAT.

## X7 gate A|S|C|B
- Occupancy cost 5.04 b/val (real) vs ctx codec HI 3.96 b/val.
- ctx codec remains better; full integration not needed for compression.