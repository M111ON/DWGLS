# helix_shell_poc — results

Date: 2026-11-27 · script: `helix_shell_poc.py` (python3, pure int addressing, 1.9 s)
Setup: N=4096 vectors, D=64 dims, zone plan `[(16 shells, 1 dim), (8, 2), (4, 4), (2, 8)]`
→ 30 shells cover 64 dims (deeper shells hold more dims). fp16, 4096 B pages.
Structural only: no real weights, no value access.

## A. Zone-scaled shells (not 1:1)

| zone | shells | dims/shell | slots needed | L (3^L ≥ need) | active cap | quad addr space | utilization | active/addr |
|---|---|---|---|---|---|---|---|---|
| 0 | 16 | 1 | 4096 | 8 | 6561 | 65536 | 0.62 | 0.100 |
| 1 | 8 | 2 | 8192 | 9 | 19683 | 262144 | 0.42 | 0.075 |
| 2 | 4 | 4 | 16384 | 9 | 19683 | 262144 | 0.83 | 0.075 |
| 3 | 2 | 8 | 32768 | 10 | 59049 | 1048576 | 0.55 | 0.056 |

- (vector, dim) → (shell, slot) is a bijection for all three gears: 262,144 distinct cells = 4096 × 64.
- Deeper shells grow by one quad level per ×3 slots; utilization swings 0.42–0.83 because 3^L is coarse.
  Zones with other ratios (e.g. ×2, ×3, ×4 … ×16) would fit better — "experiment later".

## B. Gear helix: slot = (v·g + j + k·G) mod Cap

Bijection holds for any G (a rotation per shell). The gear only changes where one vector's dims land.

One vector's 64 dims on the circle of Cap=6561 (ideal gap 102.5):

| gear | G | min gap | max gap | max/min |
|---|---|---|---|---|
| 1 | 1 | 1 | 6498 | 6498 (all clustered in one arc) |
| 37 | 37 | 37 | 4230 | 114 (covers 36% of the circle) |
| golden (nearest coprime to Cap/φ) | 4055 | 49 | 138 | **2.8** |

Worst |count − expected| of a vector's dims inside an arc (arc = Cap/16, Cap/8, Cap/4):

| gear | Cap/16 | Cap/8 | Cap/4 |
|---|---|---|---|
| 1 | 60.0 | 56.0 | 48.0 |
| 37 | 8.0 | 15.0 | 29.0 |
| golden | **1.0** | **2.0** | **2.0** |

Reading: with the golden gear any angular sector holds an evenly spaced subset of every vector's dims
(error ≤ 2 of 64). This is an address-defined, value-blind subsample. Whether a dim-subsample is a
useful coarse view of real weights is NOT tested here (hypothesis only).

## C. 3/4-active quad address

- rank (base 3) ↔ 4-ary address, skipping the inactive child at each depth (rule: inactive child = depth mod 4,
  fixed by address). Round-trip OK on all 30 shells.
- If physical layout = rank space → no memory cost. If the 4-ary address space is allocated, only
  (3/4)^L of it is active: 10% at L=8, 7.5% at L=9, 5.6% at L=10. The rule compounds per level.

## D. Page-touch cost (shell layout vs plain row-major), 4 KB pages

| read | shell layout | row-major |
|---|---|---|
| one row (64 dims) | 30 | 1 |
| 256-row block, all dims | 38 | 9 |
| one dim, 256 rows (column) | 2 | 9 |

Shell layout is column-friendly, row-hostile: a single row touches one page per shell (30).
Matches the "1/D per shell, 1 vector via helix" design; the cost lands on row reads.

## Not tested / caveats

- Cross-zone angle normalization (different Cap per zone): gear applied per shell as an integer rotation only.
- "More own roots with 3/4" not measured (needs a definition of root and an allocation policy).
- Real model dims (2048/4096) and real tensors not used; N=4096, D=64 synthetic.
- Which 1/4 is inactive (depth-fixed here) was an assumption.
