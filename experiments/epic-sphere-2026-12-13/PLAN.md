# epic-sphere — development plan (how to use it well)

date: 2026-12-13 · rule: **lock the coordinate, vary the size.**

Everything shares one coordinate definition. What changes between use cases is
only the chart split and the scale, and both are chosen from a measurement, not
a taste.

## What to LOCK (invariants, changing them is a bug)

1. **Coordinate** = `z = cos 2a` (height) + azimuth `d`. Never the raw gear angle:
   the angle is not equal-area (angle-uniform loses to z-uniform by 108x in cell
   balance, `epic_sphere_test.py` T5/T6).
2. **Prime basis {2,3}.** Every factor and every scale. `s = 10 = 2*5` is out.
3. **Quaternion canonical form** = flip by the first non-zero component, not by
   `w`: at 180 deg `w = 0` and `(0,1)` / `(0,-1)` are the same rotation.
4. **Bin at cell centres, never on the pole edge**: exact poles give `atan2(±0,±0)`.
5. **Equal-area is exact for any split**: `area = 4pi / 20736` per cell, so area is
   never a reason to prefer one chart.

## What to keep as PARAMETER (adapt to the situation)

- `(n_lat, n_lon)` with `n_lat * n_lon = 20736`.
- scale `s` (cells `20736 s^2`), 2,3-smooth.
- bucket chain bound (how deep an index layer may go).

## Chart decision table (measured, `epic_sphere_chart.py`)

| use case | chart | why |
|---|---|---|
| need a worst-case error bound | `256x81` | pole cap 5.066 deg (best) |
| need square cells / spatial locality | `81x256` | aspect 1.006 |
| align with icosphere F4 | `162x128` | 162 = V(2), 128 = cells per vertex |
| balanced default | `144x144` | 6.756 deg, aspect 0.318 |

Trade-off is exact: `aspect = 20736/(pi*n_lat^2)`, `pole cap ~ 1/sqrt(n_lat)`.

## Deploy as an index (measured, `epic_sphere_block.py`)

- **Locality works**: sorting 200k real directions by address gives a mean step
  of **0.948 deg** between neighbours vs **89.957 deg** shuffled, **94.9x** better.
  That is a space-filling order over S^2, useful for cache-friendly traversal and
  clustering.
- **Bucket chains are heavier than a uniform hash**: at s=1 mean load 9.65, max
  chain 62 (uniform random 23); at s=4 max 38 (uniform 6); at s=10 max 23 (4).
  So pick `s` from the measured chain depth, not from the mean load. Real weights
  need roughly 3-6x more capacity than the uniform estimate suggests, because of
  the axis-aligned hot cells.

## Deploy as an LOD pointer (measured, `epic_sphere_lod.py`)

- **Two layouts, two jobs**: Morton (parent digit first) is the only one where a
  cell's subtree is a contiguous range (1.000 at every level; row-major 0.007).
  Use Morton for the hierarchy / prefix queries, row-major for locality walks.
- **Breathing**: reserve the level grid, commit only the seeker window. A
  fixed-cell window commits 1.6-2.2 pages at every level while reserved space
  grows 20736x per level.
- **Magnifier**: descend sparsely. The dense window inside a fixed angular radius
  grows 20736x per level, but occupied cells and pages saturate at the number of
  points in the ball (~60 at theta=2 deg with 200k directions).
- **Margin**: widen the query by one cell radius, otherwise points inside theta
  are missed (10-16 out of 200k). Keep LOD deep levels on `atan2`, never `acos`.

## Icosphere as an option (measured 2026-12-13, `epic_sphere_ico.py`)

- **Not a chart of 20736.** `20*4^n` and `20k^2` always carry a factor 5; the
  nearest count is `20480 = 2^12*5`. Use it only when a factor 5 is acceptable,
  or as a reference mesh.
- **Worst case is 4.9x better** than lat-long at equal cell count (covering
  radius 1.368 deg vs 6.756 deg) and the cell-size balance is 18x better
  (2.56 vs 45.9). Locality is unchanged (1.072 vs 0.996 deg mean step).
- **No holonomy bookkeeping.** Parallel transport returns the enclosed solid
  angle exactly; there is no fixed defect to correct at the 12 valence-5
  vertices.
- **Topology is a config, not a replacement.** One triangle-mesh engine may
  serve sphere and torus, but `S^2` and `T^2` are not homeomorphic: the torus is
  a separate option, never a substitute for the sphere address.

## Stages

- **A. Index probe (done)** - address, tests, real GGUF, scale law, chart choice.
- **A2. LOD probe (done)** - nesting, prefix layout, page cost, query margin.
- **B. Diagnostic** - expose `chi2` of a tensor's directions vs uniform as a
  health check (a tensor that deviates is sparse / structured). This is the one
  use with a real consumer today: any tensor tool can call it.
- **C. Wire** - only when a serve path needs a locality key (DRamTile seek, KV
  zone, tensor routing). Name the caller first; until then stay in experiments.
- **D. Codec** - not planned. 2 dof cannot hold an element losslessly; keep the
  layered `(cell, layer)` idea only as an index chain.

## Rule for more than 2 dof (measured 2026-12-13)

Extra dof is allowed only as **finer resolution** (worst case improves 10x per
level; the mean keeps improving too once measured with `atan2`, see
`epic_sphere_lod.py`) or as a **second property of the same object keyed
separately**.
It is not allowed as:
- extra bucket bits hoping to beat a flat index (`k*14.34 >= log2 N` always),
- concatenated member cells as one block address (locality 1.15 -> 60-76 deg).

## Rule for "many forms"

Multiple forms are fine **only if they differ in the split or the scale**. A form
that changes the coordinate (raw angle, lat/long double cover, `asin(z)`) is a
different map and must not share the name: `R_x*R_y` is a double cover (degree 2)
and lat/long-squeezed, while the Hopf form with `z` is degree 1 and equal-area.

## Files

`epic_sphere_addr.py` (coordinate) · `epic_sphere_probe.py` · `epic_sphere_test.py`
(mutation) · `epic_sphere_tensor.py` · `epic_sphere_scale.py` ·
`epic_sphere_tensor_scale.py` · `epic_sphere_structure.py` · `epic_sphere_frame.py`
· `epic_sphere_chart.py` · `epic_sphere_block.py` · `epic_sphere_lod.py` ·
`FINDINGS.md`
