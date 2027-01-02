# Coarse-scan add-ring / collision ledger (generated)

Question: in the coarse first pass, how many points force adding
a ring? A: codes with max|residual| > tol after R rings.
B: R=3 code triples colliding across different target waves.
Samples: 262144 codes each (per-120k column = count x 120000/262144).

## blk.0.ffn_gate.weight

| rings R | resid>0 | resid>32 | resid>128 | resid>512 | per120k(resid>128) |
|---|---|---|---|---|---|
| 1 | 262144 | 262144 | 262144 | 262144 | 120000 |
| 2 | 262144 | 262144 | 262144 | 262144 | 120000 |
| 3 | 262144 | 262144 | 262144 | 262144 | 120000 |
| 4 | 262144 | 262144 | 262144 | 262144 | 120000 |

R=3 triple collisions: distinct triples=122331, duplicate-extra codes=139813, dup groups=59341, triples mapping to >1 distinct wave=139813.

## token_embd.weight

| rings R | resid>0 | resid>32 | resid>128 | resid>512 | per120k(resid>128) |
|---|---|---|---|---|---|
| 1 | 262144 | 262144 | 262144 | 262144 | 120000 |
| 2 | 262144 | 262144 | 262144 | 262144 | 120000 |
| 3 | 262144 | 262144 | 262144 | 262144 | 120000 |
| 4 | 262144 | 262144 | 262144 | 262144 | 120000 |

R=3 triple collisions: distinct triples=160884, duplicate-extra codes=101260, dup groups=68667, triples mapping to >1 distinct wave=99935.

## Reading
- resid>0 at any R: exact playback needs more than rings
  (radial/DC/Nyquist content) — see per-tol curve.
- bad triples = true playback collisions at R=3.
- Probe only.
