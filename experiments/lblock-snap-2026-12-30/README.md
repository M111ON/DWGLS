# L-Block snap tag probe (2026-12-30)

Source: owner's drawing (2x2 block `A D / B C`, red edge + triangle per
cell, clockwise outer frame). Independent oracle = direction/mask table
read off the drawing by hand inside `snap_probe.py`; encoder under test
derives everything from template + (mirror, rot) transform only.

Run: `python experiments/lblock-snap-2026-12-30/snap_probe.py`

## Receipts (all PASS, mutation-checked)

- One-hot mask self-locates: A=1000 B=0100 C=0010 D=0001 (letter order
  A,B,C,D) -> letter -> (x,y) roundtrip, 4 distinct.
- Colour/K tag = mirror*4+rot decodes to the drawing's red/apex world
  directions for all 4 cells. Tags: A=4 (m1,r0), D=0 (m0,r0),
  B=5 (m1,r1), C=3 (m0,r3).
- Mirror bit is necessary: A and D share rot=0 (red both N) but apex
  differs (W vs E); rot alone cannot recover direction.
- CW snap walk A->D->C->B->A visits all 4 cells and returns to start.
- Quadtree recursion depth 1..3 (2x2, 4x4, 8x8 = 64 cells): every cell
  blind-decodes its full (x,y) from per-level masks, 0 collisions.

Mutation: flip rotation sign in `decode_dirs` -> claim 2 FAILs
(1 failure), restored green. 

## Honest split (what carries what)

- Position recovery is carried by the **mask** (per-level letter bits;
  this is exactly quadtree/Morton addressing, proven collision-free).
- Direction recovery is carried by the **tag** (rot+mirror): given the
  cell, tag->(red,apex) matches the drawing. A walker that navigates by
  local red/apex cues (instead of a global position table) uses this;
  that walk mode is NOT yet implemented — the CW walk above used the
  letter table. Next probe step if wanted: stateless walker whose only
  input per cell is (mask, tag).

Prior art: `core/geo_lblock.h` + `geo_lblock_bridge.h` (glb_place) and
Hilbert4 rot/mirror variants already exist; this probe tests the
self-locating mask+tag encoding as a probe only (no serve consumer),
so it stays in experiments/ per the wiring gate.
