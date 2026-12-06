# step3_model_poc — results

Date: 2026-11-29 · script: step3_model_poc.py

## Counts

| side | base | rule | level counts (level 0..4) | total |
|---|---|---|---|---|
| hi (xyz) | 4 | 1:4 (3 usable + 1 promoted) | 192, 48, 12, 3, 1 | 256 |
| lo (ijk) | 3 | 1:3 (2 usable + 1 promoted) | 54, 18, 6, 2, 1 | 81 |

- node = hi*81 + lo is bijective over 20736 (verified).
- Combined level (max of hi/lo level): 10368 / 6912 / 2376 / 744 / 336 (sum 20736).
- Sign/side encoded in corner/axis; indices stay non-negative.

## Octant mapping (CONFIRMED 2026-11-29)

Active set = tetrahedron with even parity (4 corners, no antipodal pair):
- corner 0 = promoted/parent = (+,+,+)
- corner 1 = usable = (+,-,-)
- corner 2 = usable = (-,+,-)
- corner 3 = usable = (-,-,+)
Opposite tetrahedron (odd parity) unused.

Selection: at level L, digit L = (i >> (2*L)) & 3 selects the corner. digit 0 = promoted (parent, up a level); digits 1/2/3 = the three usable corners. Sign per axis = that corner's coordinate (±1); axis identity (x/y/z) tells which coordinate's sign is read. Indices stay non-negative; sign lives in the corner.

Per-level distribution (verified): each level L has 3 usable corners appearing equally (64/16/4/1 per corner for levels 0/1/2/3) plus corner 0 absent (promoted). Level 4 (root, i=0) = corner 0. Consistent across all levels.

## Layout implication (bonus finding)

If lo is also stored level-major (not natural order), LO (cross-lo) reads drop from ~81 pages to ~5 pages (one per distinct lo level). That would substantially soften the B-vs-E/D trade-off, at the cost of lo no longer being contiguous in natural order. Worth measuring before committing.

## Open after this step
- Octant mapping spec (owner).
- Whether to make lo level-major (measure page-touch impact).