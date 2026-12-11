# SANKAKU PUZZLE - 2026-12-11

Script: `experiments/sankaku-2026-12-11/puzzle/sankaku_puzzle.py` (seed 20736)
Run: `python experiments/sankaku-2026-12-11/puzzle/sankaku_puzzle.py`

## Model
- Board = all points of an n^d lattice.
- Sign value S = squared doubled area = Gram determinant |u|^2|v|^2 - (u.v)^2, integer for every
  lattice triangle. In 2D S = (2A)^2, so the 2D alphabet is {1,4,9,...,81} for 4x4.
- Puzzle: a hidden set H of k points; a clue is (a triangle from H, its S). Solver enumerates
  every k-subset of the board and keeps those that contain each clue triangle with matching S.
  Uniqueness is exact (whole k-subset space enumerated), not heuristic.

## Part 1 - area alphabet vs dimension
| board | points | triples | collinear | distinct S>0 | max bucket | max bucket share |
|---|---|---|---|---|---|---|
| 4^2 | 16 | 560 | 44 | 9 | 144 (S=4) | 25.7% |
| 5^2 | 25 | 2,300 | 152 | 16 | 424 (S=4) | 18.4% |
| 3^3 | 27 | 2,925 | 49 | 22 | 336 (S=2) | 11.5% |
| 4^3 | 64 | 41,664 | 376 | 94 | 2,304 (S=9) | 5.5% |
| 3^4 | 81 | 85,320 | 272 | 47 | 6,912 (S=5) | 8.1% |

The area label stays a weak identifier in absolute terms, but its relative collision share drops
as dimension grows: one area value covers 25.7% of triangles in 4^2 but 5.5% in 4^3. More
dimensions give the cross product more directions to separate triangles.

## Part 2 - clues needed to pin a hidden k-point set
| board | k | runs | clues used | unique | solutions before the last clue |
|---|---|---|---|---|---|
| 4^2 | 5 | 5 | 2.0 | 5/5 | 78.0 |
| 4^2 | 6 | 3 | 2.0 | 3/3 | 286.0 |
| 5^2 | 5 | 3 | 2.0 | 3/3 | 231.0 |
| 3^3 | 4 | 5 | 2.0 | 5/5 | 24.0 |
| 3^3 | 5 | 3 | 2.0 | 3/3 | 276.0 |

Every run: two clues are enough, and one clue never is. A clue is strong because it fixes
three points and an exact area at once (the triangle outline is visible, as in the real puzzle).
For k = 5 a shared point makes the two triangles cover exactly the five hidden points, so 2 clues
can force the set by containment alone; for k = 6 (one free point left) the area still collapses
286 candidates to 1, so the area condition does real work there.

## Demo (2D concept, text only)
`experiments/sankaku-2026-12-11/demo/sankaku_demo.py [--n 4] [--k 5] [--seed 7] [--reveal]`
draws the clue triangles as letters on the board with their exact areas and prints the solver
trace, e.g. seed 7: 4368 candidate 5-point sets -> 78 after clue A -> 1 after clue B.

## Round 3 - anonymous clues, anchors, labeled clues, full symmetry
Scripts: `puzzle/sankaku_anon.py`, `puzzle/sankaku_anchor.py`, `puzzle/sankaku_label.py`.

- Anonymous clue ("some 3 points of H span area S", vertices hidden) is the correct measure - with
  vertices shown, the area is redundant. Caveats on the anon run: 24^3 has fewer points than
  144^2, so cross-board bit counts are not comparable; the Monte Carlo floor is 1/200,000 hits
  (17.6 bits) so the "best clue" tail values are noisy and biased up. Only 144^2 vs 12^4 is
  apples-to-apples: 11.9 vs 12.6 bits, a tie within noise.
- Anchor re-run (reproduced here): survivors anchors 0/1/2 - 4^2: 1436.8/471.6/137.6;
  5^2: 1198.4/254.8/38.6; 3^3: 883.2/173.6/52.0. Shape orbits at 3^3 do not drop (7.6 at every
  anchor count).
- Symmetry correction (2D): the area-preserving integer group is all of GL(2,Z) with det +/-1
  (shears included), 360 matrices for a 4-board, not just the 8 of perm x sign. On 4^2 k=5 the
  orbit count drops from 84 -> 48 and 185 -> 98. In d >= 3 only orthogonal maps preserve
  |u x v|, and the integer orthogonal group is just signed permutations - so 2D is the special,
  soft case and higher dimensions are naturally stiffer. (In 2D the cross product is a scalar
  times det, so any unimodular map preserves it.)
- Labeled clues ("triangle P1 P2 P3 has area S", labels and incidence shown, coordinates hidden):
  4^2 k=5 -> 64 survivors, 1.2 distinct shapes on average; 3^3 k=4 -> 720 survivors, 6.0 shapes.
  Labeling pins the shape in 2D but not in 3D (non-congruent tetrahedra can share face areas).

## Round 4 - 144^2, merged with the Claude thread
Script: `puzzle/sankaku_144.py`.

- Exact: every doubled area 1..20449 is achievable on 144^2 - `d = 143k - r = det [[143, r], [1, k]]`
  with 0 <= r <= 142, verified for all 20449 values (0 exceptions).
- Monte Carlo for the anonymous clue with the split-sample fix (best clue chosen on half the
  sample, scored on the held-out half; 400,000 Q sets, 40 hidden sets, k=5):
  144^2 best 11.4 +/- 1.4 bits, typical 9.7 +/- 0.6; 12^4 best 12.3 +/- 1.9, typical 9.8 +/- 0.8.
  At equal point count (20,736) the 4D board is a TIE with the 2D board within noise - dimension
  does not make the anonymous clue sharper.
- Identifying 5 points out of 20,736 costs ~65 bits, so ~7 clues at 9.8 typical bits (not 5-6).
- Claude's last run before its usage limit: 3^3 k=5 anchors 153.6 -> 39.2 -> 11.0 survivors with
  shape orbits constant at 3.20 - anchors remove translated copies, not genuinely different shapes.

## Honest scope
- Boards are small and H is random, not adversarial.
- The clue shows the triangle's positions; a variant where only the area is shown was not tested.
- The earlier round proved the positional area is useless as a *value* sign in Futoshiki/Latin
  puzzles and that no area-based summary key is a lossless address. This round is the opposite
  face of the same fact: in a puzzle whose unknowns ARE positions, the area plus the outline is a
  very strong clue.
