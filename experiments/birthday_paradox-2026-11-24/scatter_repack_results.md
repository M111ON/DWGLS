# scatter purpose + re-pack cost — results

Date: 2026-11-29 · structural analysis only, no code changed.

## Scatter purpose: bijection only (NOT spread)

- Definition: `v6_slot(i) = (i * 37) % 20736` (kis_codec_v6.h). Used everywhere as `tess_stride_scatter`. Tests verify only bijection: `gather(scatter(i)) == i` (test_scatter_single, test_fibo_dual_rail, test_chain_compile).
- Rationale in code: "Fixes v5 collision by decoupling weight VALUE from slot ADDRESS. Each weight at index i gets a unique slot regardless of its value." → purpose is collision-free addressing, not IO.
- Spread (page distribution) is an incidental side effect and a COST: page_io_stride_sweep measured stride 37 touches ~40 pages per 128-cell row vs 2 unscattered. Gears with better locality (e.g. 4147: 6.2 pages) "only split the batch in two clusters: that is locality, not scatter" — i.e. they stop scattering.
- No consumer relies on spread for correctness; only bijection is tested/required.
- Conclusion: scatter exists for bijection only. A gear swap for "better spread" is not justified: a truly scattering gear stays costly, a clustering gear ceases to scatter (no benefit over stride 1). Keep stride 37. No re-pack needed.

## Re-pack cost of a gear change (if ever undertaken)

- Stride is a compile-time constant (V6_STRIDE in kis_codec_v6.h), NOT stored in the file. Old packs packed with stride 37 are unreadable by a binary built with a different stride — silent corruption. No partial migration possible.
- Steps: change V6_STRIDE → recompile all tools (core header) → re-pack every .tesspack (one per model). No header version field tracks the stride (V6_MAGIC is the codec magic; stride is implicit).
- Cost: ~1–2 min per model (Qwen3-4B mmap pack ~73s @ 50.6 MB/s per recovery notes; smaller models ~30–60s). All models must be re-packed atomically.
- Risk: high if any stale pack remains; must verify all packs re-packed before serving. Recommend against unless a measured IO benefit exists (none found).