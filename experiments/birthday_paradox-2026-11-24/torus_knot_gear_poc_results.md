# torus_knot_gear_poc — results

Date: 2026-11-28 · script: `torus_knot_gear_poc.py` (python 3.14, reuses helix_shell_poc metrics)
Setup: node96 = Z32 x Z3 torus, knot cell(k) = (k mod 32, k mod 3), CRT inverse k = (33j + 64b) mod 96.
One vector = 64 dims placed at (v + k*G) mod 96. All 32 gears G coprime to 96 swept. Structural only.

| check | result |
|---|---|
| CRT bijection (96 cells, inverse by arithmetic) | PASS |
| gear shift by G = one add on both axes (all k, G) | PASS |
| lines (32): dims per line for one vector | exactly 2 on every line, every coprime G |
| bands (3): dims per band | 21/22/21 for every coprime G (free from CRT, not a differentiator) |

Gear spread of one vector's 64 dims on the 96-ring (ideal gap 1.5; 64/96 occupied so min gap 1 is unavoidable):

| gear | G | max/min gap | worst sector discrepancy (arc 6/12/24) |
|---|---|---|---|
| 1 (plain knot) | 1 | 33 | 15 |
| 37 (existing stride) | 37 | 4 | 2 |
| golden (nearest coprime to 96/phi) | 59 | 4 | 2 |
| best of sweep | 13 (and 83 = 96-13) | 2 | 1 |
| worst | 1, 95 | 33 | 15 |

Reading: G=1 (the pure (1,1) knot) clusters a vector's dims in one arc; any good gear fixes it.
At cap 96 golden is not special (ties with 37); G=13/83 is better. Sweep is exhaustive (32 gears), so this is the ranking, not a sample.

## Not tested / caveats
- helix_shell_poc shells use Cap = 3^L (no factor 32), so the 32x3 knot fits the node96 level, not those shells as built. Integration choice is open.
- Page-touch cost not measured; no real weights; planck/conic joint and Gabor address not wired here.
