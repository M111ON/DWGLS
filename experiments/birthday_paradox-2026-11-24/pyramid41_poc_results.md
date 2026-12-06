# pyramid41_poc results (2026-11-28)

Model (owner-confirmed): one table of N slots; level(i) = trailing base-4 zeros of i; each level keeps 3/4 as horizontal (usable) and promotes 1/4 to the next level (1:4 pyramid). Path to a cell = its base-4 digits; ancestors = i with low digits zeroed (derived, not stored). Group of 4 at level k = (4u+j)*4^k. Positions only, no weight values.

## Slot counts per level (checked by running)
- N=64: 48/12/3/1 | N=128: 96/24/6/2 | N=256: 192/48/12/3/1 | level 0 = exactly 75% for every N.

## Pages touched per path descent (34 B cell, 4 KB page), mean over level-0 cells
anc = read the ancestor cells only; grp = read the full 4-slot group at every level (the choices)
| N | pages total | index anc / grp | level-major anc / grp |
|---|---|---|---|
| 128 | 2 | 1.06 / 1.13 | 1.08 / 1.09 |
| 256 | 3 | 1.59 / 2.25 | 1.71 / 1.73 |
| 1024 | 9 | 2.52 / 5.06 | 2.54 / 2.76 |
| 4096 | 34 | 3.38 / 8.13 | 3.30 / 3.78 |
| 16384 | 136 | 4.13 / 11.13 | 4.06 / 4.81 |
| 65536 | 544 | 4.88 / 14.13 | 4.81 / 5.83 |
Real field 162 rows x 128 packed (N=128 per row): index 1.26 / 1.72, level-major 1.63 / 1.64.

## Reading
- Level-major layout makes reading the choice groups along a path cheap at larger N (4096: 3.8 vs 8.1 pages; 65536: 5.8 vs 14.1). Reading ancestors only is about the same either way.
- Cost grows ~ +0.8 page per x4 in size (log4 N): one extra page per zone step 4/16/64/256.
- At the real row size (128 cells, 4352 B) there is no gain: rows straddle pages and index order is as good or better. The pyramid pays off only when zones are scaled up.
- Caveats: page-count model, not mmap timing; positions only (values/weights not modelled); ancestors are arithmetic (mask), so no index is stored.
