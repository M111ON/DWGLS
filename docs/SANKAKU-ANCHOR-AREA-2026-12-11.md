# SANKAKU x SPANNING FIELD - anchor-triangle area - 2026-12-11

Probe: `experiments/sankaku-2026-12-11/anchor-area/anchor_area_probe.py`
Run: `python experiments/sankaku-2026-12-11/anchor-area/anchor_area_probe.py`

Data: the real anchor table `I:\tools\ann\data\memcore\kv_anchors.bin` (K=64, dim=768,
ntrained=65,699, ANCHR magic + FNV-1a checksum verified by the probe). Label = Gram determinant
S = |u|^2|v|^2 - (u.v)^2 over all C(64,3) = 41,664 anchor triples, computed on the first k
coordinates for k = 2..768.

| k | distinct S (6 sig) | max triples sharing one S | min rel-gap | median rel-gap |
|---|---|---|---|---|
| 2 | 26,587 | 200 | 1.1e-12 | 9.2e-07 |
| 4 | 35,101 | 6 | 2.7e-11 | 2.2e-06 |
| 8 | 36,212 | 5 | 1.9e-11 | 2.7e-06 |
| 16 | 37,260 | 5 | 3.6e-11 | 3.3e-06 |
| 32 | 38,368 | 4 | 3.8e-11 | 4.5e-06 |
| 64 | 38,158 | 4 | 1.7e-11 | 4.2e-06 |
| 128 | 38,237 | 4 | 6.2e-10 | 4.2e-06 |
| 256 | 38,021 | 5 | 1.2e-10 | 4.1e-06 |
| 768 | 38,274 | 4 | 2.3e-10 | 4.2e-06 |

## Reading
- More dimensions do sharpen the label (2-d: 200 triples share one value; 768-d: at most 4),
  but the gain saturates after ~4 dimensions - most of it is won immediately.
- At 768-d the area separates 91.9% of triples, yet the median relative margin between
  neighbouring values is only ~4e-6. The label is therefore SENSITIVE (tiny centroid movement
  changes it) and NOT ROBUST (nothing survives a retrain).
- Consequence for the spanning field: an anchor-triangle area is a good "the geometry moved"
  drift flag on a locked route, and a bad identity to match an old route to a re-routed one.
  Route identity across churn must stay with the totem/registry, not with a geometric label.
