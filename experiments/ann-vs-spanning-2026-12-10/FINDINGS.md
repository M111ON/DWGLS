# ANN vs spanning field on one clean vector set (SciFact)

Date 2026-12-10 · folder `experiments/ann-vs-spanning-2026-12-10/`

## Fairness contract

- One vector set for every method: BEIR SciFact, embedded fresh with the production embedder
  (nomic-embed-text-v2-moe, 768-d, L2-normalised, `search_document:` / `search_query:` prefixes).
  5183 docs, 1109 queries, 300 with test qrels.
- Same yardstick: recall@10 (capped by min(|rel|,10)), nDCG@10, hit@10, share of corpus scanned.
- Same exact ceiling checked by two independent implementations: both the C harness and the live
  ANN server in exact mode report recall@10 0.7933 / nDCG 0.6707 / hit 0.8100.

## Routers (C harness, `route_compare.c`, real `core/anchor_route.h` anchors)

- `flat top-b` - rank buckets by centroid distance, take the best b (classic anchor pruning).
- `tree BFS` - expand the onion spanning tree from the query's bucket, breadth first.
- `tree best-first` - same tree frontier, but always expand the nearest bucket (a heap).

K=64 anchors, scan share and recall@10 / nDCG@10:

| b | scan | flat top-b | tree BFS | tree best-first |
|---|---|---|---|---|
| 1 | 1.9% | .4302 / .3687 | .4302 / .3687 | .4302 / .3687 |
| 2 | 3.8% | **.5479 / .4619** | .4598 / .3947 | .4602 / .3980 |
| 4 | 7.4% | **.6429 / .5443** | .4882 / .4162 | .5502 / .4572 |
| 8 | 14.6% | **.7119 / .6048** | .5648 / .4834 | .6452 / .5389 |
| 16 | 28.5% | **.7536 / .6364** | .6465 / .5602 | .7192 / .5987 |
| 32 | 55.4% | .7836 / .6620 | .7272 / .6226 | **.7936 / .6631** |

K=8 anchors (the ANN server's own auto-derived count):

| b | scan | flat top-b | tree BFS | tree best-first |
|---|---|---|---|---|
| 1 | 13.3% | .5764 | .5764 | .5764 |
| 2 | 27.1% | **.6994** | .5998 | .6644 |
| 4 | 52.1% | .7686 | .6728 | **.7786** |
| 8 | 100% | .7933 | .7933 | .7933 |

## Live ANN server (`ann_eval.py`, same index, auto K=8)

| budget | recall@10 | nDCG@10 | hit@10 | ms/query |
|---|---|---|---|---|
| exact (all) | .7933 | .6707 | .8100 | 10.7 |
| 62.5% | .4797 | .4095 | .4967 | 9.1 |
| 40% | .2798 | .2424 | .2900 | 7.7 |
| 25% | .1644 | .1523 | .1733 | 7.0 |

## Findings

1. **The spanning tree does not beat flat top-b for retrieval.** It wins the tree-path metric
   (onion 2.88 vs Kruskal 6.61 steps) but loses candidate quality at every matched bucket count
   up to b=16, because tree neighbours are connectivity, not similarity.
2. **Best-first is the only tree variant worth keeping**: at b=32 (K=64) it edges past flat
   (.7936 vs .7836) and at K=8 b=4 it wins (.7786 vs .7686) - the tree helps only when the
   budget is large enough to want coverage, not precision.
3. **The live ANN at its defaults scores far below plain anchor pruning on this index**
   (.4797 at 62.5% budget vs .7686 at 52.1% scan). This is a CONFIG observation, not a verdict:
   K was auto-derived as 8, walk-pruning knobs were left at defaults, and the budget counts rows,
   not buckets. A tuned ANN run is required before any claim about the ANN's routing.
4. **Anchor count is the dominant knob**: flat top-b at K=8 reaches .7686 at 52% scan, while K=64
   at 14.6% already reaches .7119 - more buckets buy precision per row scanned.

## Open

- Tuned ANN run (fixed K, walk-pruning floor, same budget unit) before comparing routers.
- A query-intent split (memory #7819: relation queries regress under multi-view union).
- The production ANN runs on memcore, not SciFact; this comparison is about routing, not the
  deployed service.
