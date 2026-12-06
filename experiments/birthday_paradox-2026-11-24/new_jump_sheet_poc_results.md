# new_jump_sheet_poc results (2026-11-28)

Model: sheet = states (a in Z16, b in Z3, t). geo_jump t in Z3 (pos,neg,0) = 144 states; new_jump t in Z2 (pos,neg) = 96 states = 16x3x2. NOT compression; this tests whether neighbours (prev,next) pin the current cell.
ASSUMPTION: step = change one digit by +-1 (the real jump rule was not specified; this is my stand-in). Walks enumerated exhaustively (prev->cur->next, next != prev).

## Neighbour snap ambiguity (candidates left for current)
| variant | geo 144: mean / unique | new 96: mean / unique |
|---|---|---|
| prev+next only | 1.80 / 20% | 1.80 / 20% |
| + sign of current known | 1.27 / 73% | 1.40 / 60% |
| + canonical layer order | 1.00 / 100% | 1.00 / 100% |

## Pages (34 B cell, 4 KB page)
| cells/sheet | bytes | pages |
|---|---|---|
| 96 | 3264 | 1 |
| 128 | 4352 | 2 |
| 144 | 4896 | 2 |
bits per state: geo 7.17, new 6.585.

## Reading
- Neighbours alone leave 2 candidates 80% of the time (two digits changed -> two possible orders). Fixing the layer order (earliest layer moves first) removes it: ambiguity 1.0. This is by construction of the order rule, not an independent discovery.
- Sign-known helps less in new_jump (2 states carry 1 bit) than the 3-state tower.
- Real, assumption-free gain: a 96-cell sheet fits ONE 4 KB page (3264 B, 832 B slack); 128 or 144 cells need 2.
- Not tested: actual jump rule, 32-vertical zone, values, mmap timing.
