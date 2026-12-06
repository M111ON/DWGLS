# mmap_bench_cold2 — results (lo level-major test)

Date: 2026-11-29 · script: mmap_bench_cold2.py · raw: mmap_bench_cold2_results.json
361 MB per layout, 20k queries, 5 reps, evicted cache.

## Median microseconds per query

| layout | PATH (descent) | LO (cross-lo) |
|---|---|---|
| B (lo-major outer, hi level-major inner) | 3.97 | 22.05 |
| E (native hi*81+lo, lo inner) | 6.50 | 11.46 |
| F (lo LEVEL-major outer, hi level-major inner) | 4.05 | 22.30 |

## Reading

- F (grouping lo by level in the outer axis) does NOT improve LO: 22.30 vs B 22.05 — identical within noise.
- Reason: stride for fixed-hi access is determined by the INNER (minor) axis size (S=256), not by how the outer axis is grouped. Level-grouping the outer axis changes page contiguity of the outer axis only, which doesn't affect the strided fixed-hi read.
- Conclusion: the PATH/LO trade-off is structural — it depends solely on which axis is inner (minor). Inner axis = fast cross-access for the other axis. No reordering of the outer axis can fix it.
- Therefore layout B (hi inner) is correct for descent-dominant, and LO reads will remain ~2x slower. To get both fast requires tiling/blocked layout (partial contiguity on both axes) — measured in helix_shell_poc as ~30 pages/row, i.e. neither fully fast.
- The earlier "lo level-major → 5 pages" page-touch estimate was wrong because it counted distinct levels, not actual pages; stride dominates.