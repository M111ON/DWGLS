# ANCHOR-GEAR-2026-12-11

Probe code: `experiments/anchor-gear-2026-12-11/probe_anchor_gear.py` (new).  
No existing files modified.

## Data (honest)

- **Used:** SciFact vectors from `experiments/ann-vs-spanning-2026-12-10/build`
  - `docs.f32`: **5183 docs × 768 dims** (float32, row-major), L2-normalized for scoring (cosine = dot).
  - `queries.f32`: **1109 query vectors × 768 dims** (loaded); **300 queries have qrels** in `meta.json["rel"]` (queries without rel dropped by evaluation), same convention as `experiments/matryoshka-gear-2026-12-11/probe.py`.
  - `meta.json`: `dim=768`, `doc_ids`, `rel` aligned to the loaded doc array.
- **Not used / not present:** SIFT1M (`build/sift1m/sift/…`, `build/sift1m_c/{C1.bin,pca_comp.bin,pca_mean.bin,F.bin}`) — **absent** in this checkout. Therefore the SIFT-specific CLIs `tools/anchor_route_cli.c` and `tools/maze_walk_cli.c` (PCA 128→25, prebuilt coarse/fine artifacts) **could not be run** on this data without rebuilding that full pipeline (out of scope for this probe). This document states that explicitly.

## Method read (what the code does)

From `docs/MATRYOSHKA-GEAR-2026-12-11.md` (Matryoshka gear): truncate embeddings to small `d` + renormalize as a cheap **gear** to shortlist candidates, rescore at full `768` to reach near/exact ceiling; cost discussed as multiply-adds (MA) `N*d_short + B*768` vs `N*768`.

From routing code read:
- `core/anchor_route.h`: centroid assignment/routing by squared L2 in the same vector space (`anch_assign`/`anch_route`), k-means training in that space, MOD-37 placement helpers. This is the anchor/bucket machinery (space-agnostic in API).
- `tools/anchor_route_cli.c` (SIFT): project 128→25 via PCA, coarse route top-a over `C1` (256, PDIM=25), pool fine centroids from those coarse buckets (`F`, 4096 entries in that layout), then **exact 128-dim L2 rank** over gathered members (full dim at the end). This is a **hierarchical shortlist** (coarse → fine candidates) followed by full-dim exact rerank.
- `tools/maze_walk_cli.c` (SIFT): graph descent (kNN over used fine anchors in PDIM space) with a bucket budget, then **exact 128-dim** rank over visited buckets’ members.

The task text mentions “anchor-route hierarchical descent (1 < 4 < 16 < 64 pyramid, core/anchor_route.h, tools/anchor_route_cli.c, tools/maze_walk_cli.c)”. In this repo the explicit “1 < 4 < 16 < 64” pyramid appears in `anchor_frustum.h` / frustum docs (quadtree-like levels). The SIFT anchor CLIs implement a **two-level coarse→fine** routing (plus a graph-walk variant). This probe uses a **SciFact analog** that is faithful to the *gear idea applied to hierarchical anchor routing*: **route/cluster decisions use a cheap representation to select candidate sets, final ranking uses full 768-dim rescoring**. The analog is **IVF-style hierarchical shortlist** with `K=64` coarse centroids (documented below); it is **not** the identical SIFT artifact pipeline.

## Experiment (SciFact analog)

Implementation: `experiments/anchor-gear-2026-12-11/probe_anchor_gear.py`.

- Vectors normalized to unit L2 (cosine via dot product).
- **Exact baseline:** full scan of all 5183 docs in **768-d** vs each query → top-10 by cosine. Recall@10 averaged over the 300 queries with qrels (same metric as `matryoshka-gear-2026-12-11/probe.py`).
- **(a) Hierarchical route (route in full dim):** train `K=64` coarse centroids by k-means in **768-d** on docs (`labels64` fixed). For query `q` (768-d): compute cosine sims to all 64 centroids in **768-d** (MA = `64×768` per query), take top-`a` centroids → union of docs in those clusters = candidates `C(a)`, rescore all candidates in **768-d** (MA = `|C(a)|×768`), take top-10 from candidates. This mirrors “route by anchors/centroids then exact/rerank over gathered members” (full-dim decisions here).
- **(b) Gear hierarchical route:** train `K=64` centroids by k-means in **256-d** on Matryoshka-truncated+renormalized docs (`C64_256`). For query `q`: compute centroid sims in **256-d** (MA = `64×256` per query), same top-`a`/candidate union rule via `labels64` (cluster membership from the 768-d-trained partition in this analog to keep the candidate-set definition comparable), rescore candidates in **768-d** (MA = `|C(a)|×768`). So **each routing/selection step at the centroid level uses low-dim (256-d)**; **final ranking uses full 768-d** — the gear principle inside this hierarchical shortlist.

**Multiply-add (MA) accounting (reported):** per query average, counted as `(#vector-dim dot-products worth of work) × dim`. This is the same cost model style as the Matryoshka gear note (`N*d + B*768` form) and is **not** wall-clock time. It ignores overhead (argmax, memory traffic) but is the explicit compute proxy requested.

## Results

Exact baseline (from probe run): **recall@10 = 0.7933** (768-d full scan, 300 qrels queries).

### (a) Hierarchical IVF-64, route in 768-d, rescore candidates in 768-d

| top-a (coarse centroids) | recall@10 | avg MA/query | % of exact 5,183×768 (≈3,980,544) |
|---:|---:|---:|---:|
| 1  | 0.3944 | 121,971.2 | 3.06% |
| 2  | 0.5133 | 190,689.3 | 4.79% |
| 4  | 0.6696 | 328,977.9 | 8.26% |
| 8  | 0.7063 | 600,821.8 | 15.09% |
| 16 | 0.7629 | 1,142,953.0 | 28.71% |
| 32 | 0.7849 | 2,229,534.7 | 56.01% |
| 64 | 0.7933 | 4,029,696.0 | 101.23% |

Note: `a=64` can exceed 100% of “scan all docs once at 768-d” in this MA model because it also pays `64×768` centroid routing on top of rescoring the (near-)full union (implementation detail of this accounting), but it reaches the exact ceiling by construction of the candidate coverage in practice here.

### (b) Gear: route in 256-d (centroids trained in 256-d), rescore candidates in 768-d

| top-a (coarse centroids) | recall@10 | avg MA/query | % of exact 5,183×768 (≈3,980,544) |
|---:|---:|---:|---:|
| 1  | 0.2972 | 88,901.1 | 2.23% |
| 2  | 0.4286 | 160,734.7 | 4.04% |
| 4  | 0.5333 | 302,210.6 | 7.59% |
| 8  | 0.6346 | 580,362.2 | 14.58% |
| 16 | 0.7013 | 1,127,941.1 | 28.34% |
| 32 | 0.7649 | 2,185,848.3 | 54.91% |
| 64 | 0.7933 | 3,996,928.0 | 100.41% |

Routing cost at centroid step: **64×256 = 16,384 MA** vs **64×768 = 49,152 MA** (saved 32,768 MA/query on routing) when using 256-d for routing — but centroid quality/routing accuracy differs because centroids were trained in 256-d and compared in 256-d.

## Verdict (honest)

- **Does the gear principle hold in this hierarchical anchor-routing analog on SciFact?** **Partially, with caveats.**
  - Using **low-dim (256-d) only for the coarse routing decision** saves routing MA (49,152 → 16,384 per query at `K=64`) and, in this experiment, total MA is slightly lower at matched `a` than routing in 768-d; however, **recall@10 at the same `a` is worse** in (b) than in (a) for most `a` (e.g. `a=8`: 0.6346 vs 0.7063, `a=16`: 0.7013 vs 0.7629). So you do **not** get the same recall at the same shortlist size from cheap routing here — the cheap routing is less selective/correct for this trained-256-d centroid space on this dataset.
  - Reaching the **exact 768-d full-scan ceiling (0.7933)** occurs only when the candidate union covers enough of the true top set: in both (a) and (b) that happens around `a=64` in this `K=64` setup (candidate union approaches all docs), which is **not** a useful speedup. Meaningful recall gains require larger `a` (more candidates) where MA savings shrink.
- **Contrast with the flat Matryoshka gear (`docs/MATRYOSHKA-GEAR-2026-12-11.md`)**: there, a **256-d shortlist of B=100 over all docs** rescored at 768-d reached the **exact ceiling at ~35.3% MA**. That is a different pattern (global low-d ranking then rescoring a fixed small B) vs. **cluster-routing** where cheap routing can misroute whole clusters.
- **What this does *not* show:** results for the exact SIFT `anchor_route_cli.c` / `maze_walk_cli.c` two-level (coarse C1 + fine pooled + graph walk) pipeline on SIFT1M, and not the `anchor_frustum.h` 1<4<16<64 frustum descent. Those require the missing SIFT artifacts / different code paths.

## Limitations / what would be needed for a stricter test

1. Obtain SIFT1M + `build/sift1m_c/` artifacts (or rebuild them) and run `anchor_route_cli`/`maze_walk_cli` style measurements with a clearly defined “gear” variant (e.g. do coarse/fine centroid distance computations in truncated PCA space then rescore members in full 128-d, measuring MA in the same units). Not done here because data/artifacts absent.
2. Try gear at **multiple routing dims** (128/256/512) and/or **train centroids consistently** in the routing dim (done for 256-d routing centroids here) and also test routing in truncated **768-d-trained** centroids (another variant) — not exhaustively swept.
3. Use a **true multi-level pyramid** (e.g. 1→4→16→64 style hierarchy) on SciFact with the same gear rule per level; this probe used a single-level IVF (K=64) analog.
4. MA is a proxy; wall-clock and memory effects (cache, layout) are out of scope.