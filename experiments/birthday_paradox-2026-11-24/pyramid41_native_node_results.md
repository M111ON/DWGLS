# pyramid41_native_node results (2026-11-28)

Native field coordinates: node = hi*81 + lo (hi = 256 xyz 4-ladder -> 1:4 pyramid 192/48/12/3/1; lo = 81 ijk 3-ladder). So 81 is the second stacked coordinate system, not a zone count that must fit base 4. 34 B cell, 4 KB page, packed, bijection checked (20736).

| layout | PATH pages (groups along a hi descent, fixed lo) | one hi slot over all 81 lo |
|---|---|---|
| A lo-major, hi index order | 2.62 | 81.6 |
| B lo-major, hi level-major | **2.15** | 81.6 |
| E native node = hi*81+lo (hi index order) | 11.74 | **1.67** |
| D/F hi level-major, lo minor | 9.83 | **1.67** |

## Reading
- The native node formula hi*81+lo is the lo-minor (column-friendly) family: reading all 81 lo of one hi slot is ~1.7 pages, but a hi descent costs ~11.7 pages (each slot sits 81 cells = 2754 B apart).
- Reordering hi level-major inside the lo-minor layout cuts PATH 11.7 -> 9.8 and keeps the column cost.
- lo-major + hi level-major (B) is the opposite corner: PATH 2.15, column 81.6. Same row/column trade-off as the shell/helix results.
- NOT done: pyramid rule on the lo (3-ladder) side; mixed radix 4*4*6*6*6*6 = 20736 (rule for base 6, '3 usable of 6', not yet specified).
- Caveats: page-count model, positions only, no mmap timing.
