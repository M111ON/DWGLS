# SANKAKU + PYRAMID PATH — 2026-12-12

Two puzzle experiments that produced measured rules for invariants and search
direction. Nothing here touches `core/`; the output is rules + probes.

Files:
- `experiments/sankaku-2026-12-11/puzzle/sankaku_spectrum.py` (S-spectrum of a board)
- `experiments/sankaku-2026-12-11/puzzle/sankaku_mult.py` (exact multiplicity of S)
- `experiments/sankaku-2026-12-11/puzzle/sankaku_label_gain.py` (labelled vs unlabelled clues)
- `experiments/sankaku-2026-12-11/puzzle/sankaku_anon2.py`, `sankaku_anchor2.py` (bias-corrected
  bits/clue and the full unimodular-affine orbit count; written by the owner/Claude, run here)
- `experiments/pyramid-path-2026-12-12/solve_pyramid.py`, `solve_pyramid_2lane.py`, `pyramid_robust.py`

## 1. Sankaku: the 27^3 vs 144^2 gap is the S support, not the dimension

S = squared parallelogram area = |u|^2|v|^2 - (u.v)^2 (Gram determinant). The bits a
clue gives are -log2 P(a random k-set has a triple with area S), so the board that
wins is the one whose S distribution has the larger effective support.

| board | points | support cap | distinct S (2M triples) | H(S) | 2^H | S a perfect square |
|---|---|---|---|---|---|---|
| 144^2 | 20,736 | 20,736 | 16,518 | 12.98 | 8,060 | **100.0%** |
| 12^4 | 20,736 | 234,256 | 24,803 | 13.01 | 8,233 | 0.7% |
| 27^3 | 19,683 | 4,112,784 | 236,085 | 16.70 | 106,503 | 0.3% |
| 20^4 | 160,000 | 2,085,136 | 136,637 | 15.89 | 60,808 | 0.3% |

- H(S) reproduces the ranking of `sankaku_anon2.py` exactly: best clue 11.97 / 12.30 /
  15.75 bits for H = 12.98 / 13.01 / 16.70 (the clue is H minus ~1 bit).
- In 2D, S = cross^2, so S is always a perfect square and the support is capped at
  n^2 no matter how many points the board has. For d >= 3 the cap is the full range
  (d(n-1)^2)^2, which is why 27^3 (range 4.1M) beats 12^4 (range 234k) at equal
  point count, and why 20^4 needs a much bigger board to catch up.
- Earlier conclusion "higher dimension does not sharpen" was half wrong: 144^2 and
  12^4 are equal within noise, 27^3 is ~4 bits better.
- The exact multiplicity probe (`sankaku_mult.py`, all triples enumerated):
  E[multiplicity of a random triple's area] = 586 (6^2), 1999 (8^2), 9144 (6^3),
  41,735 (8^3) -> a labelled clue is worth log2 E[m] = 9.2 / 11.0 / 13.2 / 15.4 bits
  more than an unlabelled one.
- Exact enumeration over all k-sets (labelled vs unlabelled, k=5):
  6^2: 9.48/1.24, 15.04/2.33, 17.99/3.47, 18.47/4.48 (clues 1..4)
  8^2: 12.02/1.75, 18.90/3.25, 22.04/4.75, 22.69/6.31
  The labelled side is the counting formula C(N,k)/C(N-u,k-u) (u = points fixed), so
  at k=5 two labelled clues nearly solve it and three solve it exactly. Small-board
  unlabelled bits do NOT transfer to 144^2 (few area values -> everything collides).

## 2. Pyramid Path Puzzle 1-27 (Sarah Carter / Math = Love)

Triangular grid, row r has r+1 square cells (378 cells, numbers 1..27), adjacency =
shared side, goal = one path from the top cell to the bottom row visiting each number
exactly once. Transcribed from the worksheet image.

- Self-check built into the transcription: 378 cells / 27 numbers -> each number must
  appear exactly 14 times, sum 5,292. **As read it fails** (sum 5,260, e.g. 18 appears
  22 times, 4 only 7) -> digits were misread from the image; the answer is contingent.
- Solver (DFS + reachability prune + dead-state memo): 2,238,233 nodes, exactly **one**
  solution, and it is monotone (one cell per row, top to bottom):
  `14 12 27 16 19 21 10 22 3 18 5 24 13 4 11 20 9 25 23 7 26 15 8 1 2 6 17`
- Robustness under the checksum constraint (`pyramid_robust.py`, 2,000 random repairs
  that make every count 14): 1,740 have no solution, 231 have exactly one, 112 of them
  are the same path; the next most frequent alternative path appears 11 times.
- Two-lane (meet in the middle, forward table from the top + backward from the bottom):
  KF=18/KB=10 -> F 5.0M + B 1.6M nodes = 6.6M, same single solution. Balanced 14/14 is
  impractical (the backward lane alone passes 57M nodes to depth 14). Reason: the top
  is ONE cell and the bottom is 27, so the lane that starts at the bottom has 27 entry
  points and grows faster. The forward lane at 14 cells is only 60,044 states.

## Rules that came out

- The information of an invariant is bounded by H(invariant), not by the ambient
  dimension: measure H before using it as a routing or dedup key.
- A squared-form invariant (cross^2, det^2) caps its own support: in 2D at n^2.
- Identity clues dominate value clues by ~log2(multiplicity); multiplicity grows with d.
- Bottom-up is a return trigger over an already-written path, not a search: it cannot be
  priced by node count against a top-down search (owner 2026-12-12; memory 8598).
