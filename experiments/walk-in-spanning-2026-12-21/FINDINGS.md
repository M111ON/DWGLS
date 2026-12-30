# WALK-IN-SPANNING-2026-12-21

Probe: `probe.py` · Raw: `results.txt` · Data: SciFact (5,183 docs x 768, 300 qrels
queries, nomic-embed-text-v2-moe) + real `kv_anchors.bin` (K=64, dim 768).

Owner point tested: the path must be created by walking in from the query
first, otherwise the numbers differ a lot. Every order below starts at the
query's entry bucket and the candidate set is the members of visited buckets.

## Results

Recall@10 by visited buckets (m):

| m | flat (map-first) | best-first walk | BFS walk | DFS walk |
|---|---|---|---|---|
| 1 | .1944 | .1944 | .1944 | .1944 |
| 2 | .3256 | .3139 | .2272 | .2272 |
| 4 | .4739 | .4447 | .3397 | .2472 |
| 8 | .6342 | .6292 | .4405 | .2672 |
| 16 | .7366 | **.7399** | .4972 | .2922 |
| 32 | .7716 | .7716 | .5702 | .5028 |
| 64 | .7933 | .7933 | .7933 | .7933 |

Steps to the bucket of the true top-1 doc: flat 5.10 · best 5.29 · BFS 17.73 · DFS 28.15.

Bonds (152 extra edges from bucket pairs co-occurring in top-10): BFS steps
17.73 -> 10.17, but recall at m=2/4/8 falls to .2078/.2672/.3406
(without bonds .2272/.3397/.4405).

Walk created at 256-d: the entry bucket agrees with 768-d only 36.7% of the
time; recall at m=8 is .4113 (best-first) vs .6292 at 768-d, m=16 .5563 vs .7399.

## What this says

1. **The order does change the result a lot** - but the direction matters:
   a BFS/DFS walk first costs 20-35 recall points at m=4-8 against a flat
   ranking. The walk that reproduces (and at m=16 slightly beats) flat is
   best-first by query distance.
2. **The tree is connectivity, the query is similarity.** BFS follows the
   onion tree, which is short in steps (2.88 mean in the 2026-12-10 probe) but
   not aligned with the query. Best-first is a flat ranking restricted to
   reachable buckets, which is why it matches flat.
3. **Bonds help the path, not the answer.** Extra edges cut steps almost in
   half yet move the early candidate set toward popular buckets, lowering
   recall at small m. A totem registry that adds edges must not reorder the
   walk ahead of similarity.
4. **The path must be created in the full dimension.** At 256-d the entry is
   wrong 63% of the time and recall at m=8 loses ~22 points. Low-dim is for
   rescoring, not for choosing where to walk (consistent with the 43.5%
   coarse/fine agreement in `totem-near-2026-12-12`).
5. Steps saturate at K=64: the bucket graph diameter is 4, so the step metric
   needs a larger anchor set (K >= 512) before proximity claims mean much.

## Next

- Same sweep with K >= 512 anchors (real memcore table is trained for 6912).
- Bonds limited to edges that agree with best-first order (gate by distance).
- Path-address test: does the 3-prefix path of the best-first walk identify the
  destination bucket better than the BFS path (collision rate)?
