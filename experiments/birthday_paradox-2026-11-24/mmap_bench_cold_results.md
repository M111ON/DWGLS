# mmap_bench_cold — results

Date: 2026-11-29 · script: mmap_bench_cold.py · raw: mmap_bench_cold_results.json
361 MB per layout (512 field copies), 20k queries, 5 reps, evicted page cache before each run (median reported; max spikes are eviction noise).

## Median microseconds per query

| layout | PATH (descent to level-0 slot) | LO (one hi slot across all 81 lo) |
|---|---|---|
| B lo-major + hi level-major | 3.94 | 21.87 |
| E native hi*81+lo | 6.28 | 11.96 |
| D hi-level + lo minor | 5.88 | 11.37 |

## Reading

- Cold cache widens the gap vs warm (warm was ~3.45/3.68/3.66 PATH, ~10-18 LO). PATH: B is ~1.6x faster than E/D. LO: E/D ~1.8x faster than B.
- Trade-off is real and stable across cache states: B favors descent; E/D (lo-minor family) favor cross-lo reads.
- Pick based on dominant access: if field primary op is descent (pyramid 1:4 path activation), B; if cross-lo / one-slot-across-field dominates, E/D.
- Not tested: mixed workload, actual disk (not page cache) timings, write cost, larger-than-RAM.