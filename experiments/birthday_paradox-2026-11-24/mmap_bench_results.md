# mmap_bench results (2026-11-28)

Machine: Windows 10, Python 3.14.4, 8.5 GB RAM. 3 layouts x 67.7 MB files (96 copies of the 20736-cell field, 34 B cells), 20000 random queries x 7 repetitions, fresh mmap per repetition, every cell read first+last byte. Content verified (3000 queries per kind per layout, untimed). Units: microseconds per query, median (min-max). WARM page cache only: no disk I/O measured.

| layout | PATH (hi descent, all groups) | LO (one hi slot over 81 lo) |
|---|---|---|
| B lo-major, hi level-major | 3.45 (2.67-4.23) | 18.39 (17.5-20.2) |
| E native hi*81+lo | 3.68 (3.48-4.59) | 10.64 (10.4-12.4) |
| D hi level-major, lo minor | 3.66 (3.45-4.98) | 10.87 (10.4-12.9) |

Page model predicted: PATH 2.15 vs 11.7/9.8 pages; LO 81.6 vs 1.67 pages.

## Reading
- Direction matches the page model: LO is ~1.7x slower in B (81 pages vs ~2). PATH differences (3.45 vs 3.67) are within run-to-run spread.
- Implied warm-cache cost is only ~0.1 us per extra page. Python's per-read overhead (~0.06 us per byte read) dominates both numbers, so absolute us here are not C speeds.
- Page layout therefore matters mainly when pages come from DISK (cold) or are evicted, which this run did not test (file fits in RAM). A cold test needs a file larger than RAM (~8.5 GB) or cache eviction.
- No layout is a clear winner on warm PATH; for LO the lo-minor layouts (E/D) win clearly.
