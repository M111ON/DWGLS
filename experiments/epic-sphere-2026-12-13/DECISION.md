# epic-sphere / 20736 address: decision record

date: 2026-12-13 · area: experiments · status: decided, probes done, no core consumer yet

## The question

`20736` was reached from `144 x 144`. Is it a number that must be kept, or a
by-product of that split?

**Answer: it is the count, and the split is free.** `20736 = 2^8*3^4 = 12^4 =
144^2 = 128*162 = 81*256`. `144` is one square root, not the source. Keep the
count, choose the split per use case.

## What to LOCK (changing it is a bug)

1. **Count 20736**, prime basis `{2,3}` for every factor and every scale.
2. **Address by a measure coordinate**, never the raw gear angle: `z = cos(theta)`
   for equal-area bands, or the flat torus coordinate. Angle-uniform loses to
   z-uniform 108x in cell balance.
3. **Quaternion canonical form** = flip by the first non-zero component, not by `w`.
4. **Bin at cell centres**, never on a pole edge (`atan2(+-0, +-0)` scatters).
5. **Neighbour margin = one cell radius.** Without it points inside the radius
   are missed (10-16 of 200k measured).
6. **Morton for hierarchy, row-major for locality.** Only Morton makes a cell's
   LOD subtree one contiguous range (1.000 vs 0.007).
7. **A cube face must be square.** For any `p != q` the seam cannot be glued
   (`k = 3/2`), so a cube-sphere count is always `6k^2`.
8. **Subdivision preserves the base mesh's area ratio** (1.588 -> 1.632), so the
   base mesh quality is final. Optimize the base, then refine.
9. **Holonomy = enclosed solid angle** (Gauss-Bonnet, measured exactly), not a
   fixed `pi/3` defect at the 12 valence-5 vertices. No path bookkeeping.
10. **Topology is a config, not a replacement.** `S^2` and `T^2` are not
    homeomorphic (`chi` 2 vs 0, `pi_1` 0 vs `Z^2`). One triangle-mesh engine may
    serve both; the torus never replaces the sphere address.
11. **A torus seam is only true on a genuinely periodic axis.** Measured on real
    directions: azimuth seam 2.07 deg vs 2.08 interior (true), z seam 166.6 deg
    vs 1.46 interior (false).

## Measured frontier (covering / balance / locality, degrees)

| chart | exact 20736 | nests | covering | ratio | locality |
|---|---|---|---|---|---|
| flat torus 144x144 | yes | yes | 0.997 | sqrt2 | 0.996 |
| golden-angle points | yes | no | 1.005 | 1.63 | none |
| cube k=64 (24576) | no | yes | 1.139 | 2.26 | 0.878 |
| icosphere L5 (20480) | no | yes | 1.368 | 2.56 | 1.072 |
| 324-root triangle L3 | yes | yes | 1.471 | 3.21 | 1.050 |
| lat-long 144x144 | yes | yes | 6.756 | 45.9 | 0.996 |

No chart keeps all four properties on `S^2`: the pole cap is 100% curvature, so
dropping the sphere is the only way to satisfy them all.

## Decision: which chart for what

- **Default for index-only work**: flat torus `144 x 144`. Exact, uniform, nests,
  best locality. Requires the consumer not to treat the seam as real adjacency,
  or a margin at the seam.
- **When the space is a real direction on `S^2`**: lat-long `144x144` (exact,
  equal-area, pole cap 6.756) or `324-root` (exact, hierarchy, ~1.5).
- **Backup when a consumer needs directional space and may move the count**:
  cube-sphere `k=64 -> 24576 = 2^13*3` (best structured worst case 1.139).
- **When only uniform placement is needed**: golden-angle points (1.005, no
  structure).
- **Not planned**: a codec. Two dof give `20736 s^2` slots; real directions
  collide at the birthday rate.

## Open questions

- Which consumer first: diagnostic (chi2 of a tensor's directions), DRamTile
  seek, KV zone, or tensor routing? Until one is named this stays in
  `experiments/`.
- ~~Does a rotated frame (principal axes) remove the axis-aligned sparsity
  heat?~~ **No**: any rotation removes it, and the heat is the quantization
  codebook, not weight structure. No frame to lock. (`epic_sphere_pca.py`)
- ~~Is a hexagonal lattice on the torus worth it (ratio `2/sqrt3` vs `sqrt2`),
  at the cost of a non-product address?~~ **The address stays a product
  grid.** Hex wins the flat torus (`1.155`) but loses on S^2 angular error
  (max 7.72 vs 6.756), so it is only for flat-index consumers.
  (`epic_sphere_hex.py`)

## Files

`epic_sphere_addr.py` (coordinate) · `epic_sphere_probe.py` · `epic_sphere_test.py`
(mutation) · `epic_sphere_tensor.py` · `epic_sphere_scale.py` ·
`epic_sphere_tensor_scale.py` · `epic_sphere_structure.py` · `epic_sphere_frame.py`
· `epic_sphere_chart.py` · `epic_sphere_block.py` · `epic_sphere_lod.py` ·
`epic_sphere_more_dof.py` · `epic_sphere_ico.py` · `epic_sphere_324.py` ·
`epic_sphere_cube.py` · `epic_sphere_torus.py` · `FINDINGS.md` · `PLAN.md`
