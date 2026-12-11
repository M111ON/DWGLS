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

## Honest scope
- Boards are small and H is random, not adversarial.
- The clue shows the triangle's positions; a variant where only the area is shown was not tested.
- The earlier round proved the positional area is useless as a *value* sign in Futoshiki/Latin
  puzzles and that no area-based summary key is a lossless address. This round is the opposite
  face of the same fact: in a puzzle whose unknowns ARE positions, the area plus the outline is a
  very strong clue.
