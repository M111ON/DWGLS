# mmap_bench_moe — results (MoE expert read pattern)

Date: 2026-11-29 · script: mmap_bench_moe.py · raw: mmap_bench_moe_results.json
361 MB per layout, 2000 queries, 5 reps, evicted cache. Each query reads 256 slots (one expert block) scattered via scatter(i)=(i*37)%20736.

## Median microseconds per query (256 slots)

| layout | MOE (256 scattered slots) |
|---|---|
| B (lo-major, hi level-major) | 107.7 |
| E (native hi*81+lo) | 105.0 |
| D (hi-level, lo minor) | 95.7 |

## Reading

- MoE expert reads (256 scattered slots) are layout-insensitive: 95-108 µs, D marginally best (~10% faster than B/E).
- At 256 slots, the read touches most pages regardless of layout, so the inner/outer axis distinction washes out.
- Layout choice only matters for small, structured access patterns (descent ~4-5 slots, lettercube 36 slots, cross-lo 81 slots).