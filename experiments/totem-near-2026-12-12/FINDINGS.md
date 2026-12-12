# Totem proximity probe (2026-12-12)

Question (owner): a totem is pinned for an embedded item - how do we keep the totem
near the thing it points at? "Near" = hops on the bucket graph (one hop is one O(dim)
bucket lookup, independent of geometric distance), never Euclidean.

## Setup

Real data: memcore anchor table `kv_anchors.bin` (K=64, dim 768, ntrained 65,699)
+ 4,000 Scifact doc embeddings (768-d, L2-normalized).
Bucket graph = 6-NN over anchor centroids (connected, **diameter 4**).
Strategies: fixed totem (bucket at t0) · centroid totem (majority bucket of the 5 NN)
· reroute (follow the item's bucket) · coarse 256-d routing then 768-d rescore.

## Results

```
assign margin (best - 2nd)   mean 0.010   p5 0.001      <- items sit near boundaries
coarse 256-d bucket == fine 768-d bucket: 43.5%   hops(coarse, fine) mean 1.07
centroid-totem hops at t0    mean 1.44  p95 3  max 4     <- worse than fixed (0)

drift sigma 0.02   bucket changed 1.4%   fixed hops 0.03   detect: NOT separable
drift sigma 0.05   bucket changed 3.3%   fixed hops 0.06   detect: NOT separable
drift sigma 0.10   bucket changed 6.8%   fixed hops 0.12   detect: NOT separable
anchor retrain (1 Lloyd step)   bucket changed 54.8%   fixed hops 0.83
```

## What this says

1. **Nearness is not the binding constraint - detection is.** Even a fixed totem stays
   within ~0.1 hops on average under drift, because the K=64 bucket graph is small
   (diameter 4). What fails is knowing WHEN to move the totem: the distance between the
   stored and the current vector does NOT separate "bucket changed" from "bucket same"
   (changed min 0.0188 < same max 0.0218 at sigma 0.02; same at every sigma).
2. **Pinning at neighbour-majority is worse than leaving it fixed** (1.44 vs 0 hops):
   boundary items have neighbours in other buckets. Do not use a centroid totem.
3. **Anchor retrain moves half the buckets** (54.8%). A totem must be versioned to the
   anchor epoch and re-anchored when the anchor table changes - not only when the item
   drifts.
4. **Coarse 256-d routing agrees with fine 768-d only 43.5%** - the gear lesson repeats:
   256-d is good for ranking, not for a hard partition decision.
5. The hop metric saturates at K=64; a real proximity claim needs a larger K (the
   expert capacity is 6912) before hops mean anything.

## Proposed totem record

```
totem = { bucket_at_epoch_E, anchor_table_id, stored_vector_hash, payload_ref }
re-anchor trigger = anchor epoch change or hash mismatch   (NOT a distance threshold)
```

The item and the totem share one coordinate system, and the epoch id makes a stale
totem detectable instead of silently wrong.

## Next

- Re-run with a large anchor set (K >= 512) so hop distance has resolution.
- Try re-anchor on an explicit epoch bump and measure hops after it.

## Parked (owner, 2026-12-12)

Owner verdict after the first run: not worth continuing - the expectation was that
everything moves, and the retrain result (54.8%) confirms it. Reopen only on request
(large-K setup or an explicit anchor-epoch design).
