# layered_route_poc results (2026-11-28)

Design read as: 20736 = 8 layers, radices 4,4,4,4 (all 4 usable) + 3,3,3,3 (3/4 forced). Cell = 8-digit mixed-radix route. Bijection by construction (checked: 20736 unique). NOT compression; the route is the ADDRESS of a cell.
Layout: 34 B cell, 4 KB page, 162 rows x 128 cols. Score = mean pages touched per row / per column. All 8! = 40320 digit orderings tried.

| layout | pages/row | pages/col |
|---|---|---|
| identity (row-major) | 2.0 | 162.0 |
| stride 37 | 40.1 | 162.0 |
| best row+col sum, order [5,6,0,1,2,3,4,7] | 16.9 | 11.7 |

Pareto front (row, col): (2.0, 162) -> (2.7, 102) -> (3.0, 82) -> (3.9, 68) -> (4.1, 55) -> (5.0, 43) -> (7.0, 34.6) ...
Nodes per layer in the best order: 4, 16, 48, 144, 432, 1296, 5184, 20736 (the 48 matches the +-48 split).

## Reading
- Layer order (which digit is most significant) is a free knob: it trades row cost against column cost smoothly. Stride 37 is dominated: 16.9/11.7 beats 40/162.
- The route needs no table: cell <-> 8 digits is arithmetic.
- Caveat: pure page-count model, no disk/mmap timing. Route does not carry values (value entropy still ~7.65 b/val).
- Not tested: +-48 sign structure as a per-layer constraint; cross-zone arity mixing (3/4 vs 5/6).
