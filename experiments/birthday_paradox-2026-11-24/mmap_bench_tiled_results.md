# mmap_bench_tiled — results

Date: 2026-11-29 · script: mmap_bench_tiled.py · raw: mmap_bench_tiled_results.json
361 MB per layout, 20k queries, 5 reps, evicted cache. Tiles: lo-tile outer, hi-tile inner, hi varies fastest within tile.

## Median microseconds per query

| layout | PATH (descent) | LO (cross-lo) |
|---|---|---|
| B (lo-major, hi level-major) | 3.93 | 22.54 |
| T_16x8 | 5.79 | 19.83 |
| T_8x8  | 5.82 | 18.77 |
| T_32x4 | 5.32 | 20.96 |
| T_16x4 | 5.39 | 21.29 |

## Reading

- Tiling does not resolve the trade-off: PATH regresses ~35-48% (3.93 → 5.3-5.8) while LO improves only ~6-17% (22.5 → 18.8-21.3). Net negative for descent-dominant workload.
- Best LO among tiled (T_8x8, 18.77) is still worse than E/D's ~11.5, and its PATH (5.82) is worse than B's (3.93).
- No tile shape tested makes both axes fast; the inner/outer axis choice dominates, and tiling only softens the secondary axis at cost to the primary.
- Conclusion: layout B (hi inner) stands for descent-dominant. Tiled layouts are not worth the PATH regression. Cross-lo reads remain ~2x slower; accept or use a second layout (E/D) for that access path.