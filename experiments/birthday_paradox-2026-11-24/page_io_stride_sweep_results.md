# page_io_stride_sweep — results

Date: 2026-11-28 · script: `page_io_stride_sweep.py` · raw: `page_io_stride_sweep_results.json`
Layout from core/tess_resolver.h: cell = (slot*G) % 20736, ptr = base + cell*34 B (Q8), cube = 705,024 B = 172 pages, 120.5 cells/page.
Batch = 128 consecutive slots (one Q8_0 row of 4096 dims). All 6912 gears coprime to 20736 swept. Address-level only, no disk timings.
pages = distinct 4 KB pages touched · spread = worst ring-arc deviation / B (lower = more even over the cube).

| gear | G | pages (B=128) | spread |
|---|---|---|---|
| no scatter | 1 | 2.0 | 0.94 |
| tesspack stride | 37 | 40.2 | 0.75 |
| golden-CRT (earlier suggestion) | 20381 | 122.3 | 0.07 |
| best spread | 6479 | 30.2 | 0.008 |

## Findings
1. Stride 37 turns one 128-cell row into ~40 pages (vs 2 unscattered); the whole 576-cell batch touches the entire cube (172 pages). That is the price of the scatter.
2. Retraction: the earlier "golden-CRT is better" was spread-only. On IO it is 3x worse than 37 (122 pages). Do not use it.
3. 324 of 6912 gears dominate 37 (fewer pages AND more even). Examples: G=4147 -> 6.2 pages / spread 0.16; G=19441 -> 30.3 pages / 0.0078 (spread ~100x better, pages -25%).
4. Pareto front is only 11 gears (pages 2 -> 30). 106 of the 324 dominating gears are prime, best prime ones: 19441, 6481, 1297, 3889.
5. Smaller cells hurt less (cell 2 B: 3.5 pages for 37), so the gain depends on the dtype mix.

## Caveats / risks
- The stride is baked into packed files and owned by KIS (v6_slot / V6_STRIDE); changing it means re-packing every model and bumping the header version.
- Encoder v2 requires gcd(stride, tensor_count)=1; 37 is prime so this nearly always holds. Prefer a PRIME gear, composite gears fail on more tensor_counts.
- G=10369-type gears (W/2+1) look great on pages but only split the batch in two clusters: that is locality, not scatter. Whether scatter's purpose is spread or only collision-free bijection is the open design question.
- Real read patterns (row vs column vs random), OS readahead and timings were not measured.
