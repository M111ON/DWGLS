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

## Stateless walker addendum (snap_walk.py, same session)

Walker input per cell = (mask, tag) only; no position table, no map.
Exit rule searched over `exit = rotCW(apex, a + b*mirror + c*rot)`,
all 64 coefficient triples brute-forced:

- Depth1 (2x2): exactly **2/64** rules Hamiltonian —
  (1,1,2) gives the drawing CW order A->D->C->B->A and
  (2,1,2) gives the CCW mirror A->B->C->D->A. So a tag-only local
  rule for the 2x2 block exists and is essentially unique (up to chirality).
- Depth2 (4x4, fine tags = quadrant tag composed with fine tag,
  dihedral composition; fingerprints verified distinct 16/16):
  **0/64** rules in this family walk all 16 cells, for both surviving
  depth1 rules and by direct brute force. Negative result.
- Heading family (`exit = heading_in rotated by a+b*mirror+c*rot`):
  depth1 has exactly 1 solution (3,0,0) = always turn CCW, which does
  not use the tag at all (trivial perimeter rule); depth2: 0/64.

Mutation: flip delta sign in the heading walker -> 1 FAIL, restored green.

Verdict: tag-only stateless walking works at the 2x2 tile level.
Recursion needs one more ingredient the drawing's quadrant tags alone
do not provide in this form: a quadrant entry/exit port state (the
walker must know which port of the quadrant it entered, cf. Hilbert
tile orientation). That is the next probe step, not yet built.

## ad-seam orientation addendum (ad_probe.py, same session)

Owner's rule from the second drawing: the three dashed links are
typed by which ports meet — left-to-left = ab (A-B), right-to-left =
bc (B-C), right-to-right = cd (C-D), and no link =
ad (A-D top seam missing). Claim tested: knowing only ad determines
the whole block's orientation.

Receipts (8 orientations = mirror x rot0..3, all PASS):

- Blind scan of a transformed 2x2 block finds exactly ONE missing
  adjacency (ad) in every orientation.
- Descriptor (seam midpoint direction from centre, seam axis,
  entry->exit vector) takes 8 distinct values over the 8 orientations.
- Rule decoder recovers (mirror, rot) from the descriptor alone:
  offset direction -> rot; entry->exit vector vs rotCW(E, rot) -> mirror.
  E.g. plain template: ad=(N, V, E); mirrored: (N, V, W) — same seam
  position, opposite vector, mirror bit flips.
- Depth2 (4x4 whole block, coarse ad = seam between TL/TR quadrants,
  template offset NE, axis V, vec E): 8 orientations -> 8 distinct
  coarse-ad descriptors, all decode back.

Mutation: invert the mirror rule in the decoder -> FAIL, restored green.

Honest split: in code the entry/exit ends of ad are identified by the
template cell roles (A end / D end); in the drawing they are the two
red port arrowheads on that seam. The descriptor content is the same.
This gives the depth2 walker its missing quadrant-entry state:
the coarse ad descriptor of a quadrant supplies its (mirror, rot)
without reading any other cell — wiring that into snap_walk.py's
depth2 recursion is the next step, not yet done.

Prior art: `core/geo_lblock.h` + `geo_lblock_bridge.h` (glb_place) and
Hilbert4 rot/mirror variants already exist; this probe tests the
self-locating mask+tag encoding as a probe only (no serve consumer),
so it stays in experiments/ per the wiring gate.

## ad_walk addendum (2026-12-30, owner: "2x2 just check left/right connects")

Owner's claim checked live: quadrant orientation is recovered from its
own ad descriptor alone (decode == DRAW for all 4 quadrants), and feeding
that orientation + the shared-edge entry/exit ports into the depth2
recursion (the ingredient snap_walk.py lacked) closes a full 16-cell
Hamiltonian cycle on 4x4:

- Run: `python experiments/lblock-snap-2026-12-30/ad_walk.py` (exit 0)
- Quadrant transforms from ad alone: A(1,0) D(0,0) B(1,1) C(0,3) all decode back.
- Port-fed walk: 16 distinct cells, every step adjacent, cycle closes
  for 2 of 4 start ports (honest split: start port is a real degree of
  freedom, not unique). Winning order starts (0,1)->(0,0)->(1,0)->(1,1)->
  (2,1)->...->(0,2)->back to (0,1).
- So: tag-only recursion failed (0/64); tag + port state recurses.
  The port state is exactly what the left/right connection check gives.
- Naming (owner-approved simplification, 2026-12-30): cells are named by
  position NW/NE/SW/SE (was A/D/B/C in the drawing and probes above), and
  the four seam forms are LL=left-left(1), RL=right-left(2),
  RR=right-right(3), NONE=no-link(4) (was ab/bc/cd/ad). `ad_walk.py` uses
  the plain names; the earlier probes keep ABCD as their original record.
