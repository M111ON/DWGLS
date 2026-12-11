# MATRYOSHKA-GEAR-2026-12-11

Probe: `experiments/matryoshka-gear-2026-12-11/probe.py`
Question: can a small-dim embedding act as a cheap **gear** that shortlists for the
full-dim one, instead of being an independent lossy index?

**Data:** the fresh SciFact vectors already in the repo
(`experiments/ann-vs-spanning-2026-12-10/build`: 5,183 docs x 768, 300 queries with
BEIR qrels). nomic-embed-text-v2-moe is Matryoshka-trained (768/512/256).
**Metric:** recall@10 against qrels, prefix truncation then L2 renormalise.

## Results

| dim | recall@10 |
|---|---|
| 128 | 0.6348 |
| 256 | 0.7293 |
| 512 | 0.7776 |
| 768 (exact ceiling) | 0.7933 |

**Gear** - shortlist B by dim 256, rescore those B at 768:

| B | scan | recall@10 |
|---|---|---|
| 10 | 0.19% | 0.7293 |
| 20 | 0.39% | 0.7759 |
| 50 | 0.96% | 0.7899 |
| 100 | 1.93% | **0.7933 (= ceiling)** |
| 200 | 3.86% | 0.7933 |
| 500 | 9.65% | 0.7933 |

**Nesting:** top-10 at 768 sits inside top-100 at 256 for **96.9%** of slots;
top-10 at 256 overlaps top-10 at 768 by 0.608.

## Verdict

The gear works: a 256-dim shortlist of 100 (1.93% of docs) reaches the exact 768
ceiling. Cost accounting, not scan accounting, is the honest number: the shortlist
pass is still a full scan at 256 dims, so multiply-adds are
`N*256 + 100*768 = 35.3%` of the exact `N*768` - about **2.8x less compute for the
same recall**, not 50x.

Caveats: 5,183 docs is small, so B should be treated as a ratio to re-measure at
scale; and this is one dataset (SciFact / nomic).
