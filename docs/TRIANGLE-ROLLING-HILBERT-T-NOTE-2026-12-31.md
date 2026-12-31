# Triangle rolling walk + Hilbert T — design note (owner, 2026-12-30 night)

Saved because owner said the picture is hard to find again. Canonical spec
still lives in docs/HANDOFF-CURRENT.md (owner spec, lines 33-42) and
docs/ABDC-ORIENTATION-MANUAL-2026-12-30.md; this note adds tonight's T-form.

## Square grid: Hilbert T (new, 2026-12-30)

- Orientation code is one-hot `[#]###` — exactly ONE '1' among 4 slots,
  not 4 independent bits. Position of the single 1 = direction.
  - `1000` = T (head on top = north)
  - `0100` = —|  (U-U line on the left)
  - `0010` = inverted T (owner types _|_ ; no glyph on keyboard)
  - `0001` = |—
- T is not drawn from scratch: it is H rotated 90deg after Hilbert has
  walked past the bottom bar — what remains ahead is T. The single '1'
  is the one remaining moving stem.
- Why + and X cannot work: fully symmetric, all 4 rotations identical,
  carry no heading (arrow without a tip). T breaks symmetry with bar+stem.
- If T head is not on top, up is NOT north: read orientation from the
  invisible U-U line position instead (the — line / cyan segments).
  Exactly one marker exists at all times (T head or U-U line).
- Crown pairing rule: left-to-left = left pair; right-to-left = bottom
  pair; right-to-right = right pair; no connection = the — line itself
  (the only non-connecting line in 4x4).
- Implemented 2026-12-31 (round364, external review fixes):
  `ht_crown_pair` encodes the four cases above in `geo_hilbertT.h`
  (left-to-right returns -1 = unlisted); `ht_turn` counts rotation
  steps between headings; `ht_uu_index` = opposite slot of the head;
  2-bit index storage helpers (`ht_to_index2`/`ht_from_index2`, exact
  roundtrip but no invalid-state detection vs one-hot). Gear seams in
  `geo_triangle_roll.h` now read each side from its own face via
  `tr3_seam_sum` (12 octa seams sum 0 + 12 half-edge seams sum 2);
  test_hilbertT ALL PASS under -Wall -Wextra.
- Verified 2026-12-31 by hilbertT_probe.py (workspace root): one-hot set,
  rotation 4-cycle, mirror involution matching glyph symmetry
  (dihedral srs=r^-1), glyph<->code bijection, Hamiltonian tiling evidence
  from round201 (hilbert_local201_results.json, bad_steps=0 all tilings).
- Per-plane only: one plane at a time; every axis/plane knows its heading
  locally (local edge rule, no global direction memory).

## Triangle grid: rolling walk (owner design, recorded earlier)

- Walk = ROLLING, not stepping: the triangle rolls over an edge each step
  and rotates continuously; straight-line walking is impossible — heading
  turns ±60deg per roll, up/down faces alternate.
- 6 rotations around a point = one hexagon cycle (hence hexagon involvement).
- Edge values: 1 normally; the edge touching octa = 0. Each small face
  reads 011 / 101 / 110 (exactly one 0 per face — mirror of square's
  exactly-one-1 per block).
- Walking states have exactly two 1s (110/101/011); 111/000 reserved as
  front-back/top-bottom axis markers (never walking states).
- 111 also = stride-37 x 3 axes bound in core/tess_resolver.h
  (111^3 walking engine, clamp +-111/axis).
- Harder than square: involves hexagon rings + subdivision into 4
  sub-triangles (Thompson net: central inverted triangle). Subdividing a
  tetrahedron by edge midpoints gives 4 corner tetrahedra + 1 central
  octahedron — the 0-edge set must stay consistent at both levels.
- Parity sets (beam-reverse): A={000,011,101,110}, B={111,100,010,001};
  3 projections ambiguous by parity, 4th view resolves.
- Open (owner, not yet calculated): gear addition (210/102) hypothesis;
  which edges count as octa-touching in the net (candidates: shared edge
  CD of two Thompson tetrahedra + inner ABC edges).
- Square Hilbert T and triangle rolling are the same design at two
  geometries: heading is carried by the moving piece itself (one-hot
  marker on square, rolling contact edge on triangle), never by coordinates.

## Core promotion 2026-12-31 (owner: integrate, staged)

- `core/geo_hilbertT.h` — T one-hot code + rotation/mirror dihedral.
- `core/geo_triangle_roll.h` — doubled-FCC Thompson tetra, octa skeleton
  derived by incidence (12 edges), corner/central face patterns,
  rolling state machine (6-step hexagon close; measured heading
  sequence 2,2,4,4,0,0 from start 0).
- `tests/test_hilbertT.c` — ALL PASS (build: gcc -O2 -std=c11 -Icore).
- Consumer wiring (hbv_geo_stream opt-in / mockup swarm) deferred until
  a consumer task calls for it; existing paths untouched.

## Probe results 2026-12-31 (experiments/lblock-snap-2026-12-30/triangle_rolling_probe.py, ALL PASS)

Model: triangular lattice via rhombus split; edge dirs 0=e1, 1=e2, 2=diag.
Zero class = all edges of one direction (octa-touching class), tested all 3.

- A one-0-per-triangle: every unit triangle reads exactly one 0
  (011 / 101 / 110 by zero-dir choice). PASS all 3.
- B hexagon ring: 6 triangles around interior vertex, each exactly one 0,
  ring total 6 zeros. PASS all 3 zero-dirs.
- C subdivision x4 consistency: finer lattice (n=8, 128 triangles) built by
  the same direction rule — every fine triangle still exactly one 0.
  PASS all 3. (Rule by direction is level-invariant by construction.)
- D rolling around a vertex (geometric, centroids): measured headings
  [0,0,2,2,4,4] in 60deg units — travel direction repeats once per roll
  pair, then turns 120deg; turn diffs [2,0,2,0,2,0]. Faces alternate
  U/D/U/D/U/D every roll. NOTE: naive claim "heading changes every step"
  is REFUTED by geometry — the PIECE flips every roll, centre-of-mass
  heading turns every second roll. Owner's point stands at piece level:
  the triangle rotates/flips continuously, straight rolling impossible
  as a face sequence.
- E gear addition: shared edge (two Thompson tetrahedra along CD) =
  sum of both sides: 0 only when shared dir == zero dir, else 2 (=210
  seam state). Seam values always in {0,2}; 2 arises iff both sides 1.
  PASS. So gear addition 210/102 is exactly the seam state — pattern on
  both faces stays valid, the 2 lives only on the shared edge.

Open after probe: which physical direction class is the octa-touching
one in a real tetra+octa honeycomb patch (probe shows property holds
for any choice; physics must pick); 3D rolling on net folds (Thompson
net -> solid) not yet simulated — 2D lattice only.

## 3D net probe 2026-12-31 (triangle_3d_net_probe.py, ALL PASS)

One regular tetrahedron subdivided at edge midpoints: 4 corner
tetrahedra (edge 1) + central octahedron (vertices = 6 midpoints).

- A octa skeleton derived structurally: midpoint pairs at distance 1
  (half big edge) = exactly 12 edges. No direction was chosen.
- A2 every octa edge is parallel to the opposite segment of the face
  spanned by its two parent edges (mid-segment theorem) — structural.
- B the 4 big faces each subdivide into 3 corner triangles + 1 central:
  corner-tetra faces (12) ALL read exactly one 0 (all '101' under this
  vertex ordering); central faces (4) read 000 — they ARE octa faces,
  excluded from the tetra walk. => zero set = octa skeleton, NOT a
  global direction class. On a big face, each corner triangle's zero
  edge is its inner edge (midpoint-midpoint), parallel to opposite side.
- C unfold (Thompson net, per-face placements — boundary points exist
  once per incident face in the net): every small-triangle edge length
  preserved, glued shared edges identical between copies, patterns
  preserved. (First implementation stored one 2D coord per 3D point and
  failed exactly on D copies — fixed by per-face placements.)
- D rolling on the FOLDED solid surface graph (16 small triangles):
  ring around edge-midpoint M_AB = 6 triangles, kind sequence
  corner/corner/central/corner/corner/central — hexagon cycle closes.
- E crossing a 0-edge (inner edge) moves corner<->central, i.e.
  tetra cell <-> octa cell: the prime-side flip on the folded solid.

Resolved: (1) no global 0-direction — zeros are the octa skeleton;
(2) Thompson net folds closed (net lengths + ring closure);
(3) central 000 faces are octa faces, correctly excluded from walk.
Remaining open: infinite honeycomb patch beyond one subdivided tetra
(same incidence rule per cell), gear-addition seam values on folded
CD edge in 3D (2D probe E already covers the arithmetic).

## Honeycomb patch probe 2026-12-31 (triangle_honeycomb_patch_probe.py, ALL PASS)

Patch = central octahedron + tetrahedron on every face (8 tetras,
apexes at (+-2,+-2,+-2) = cube corners, 14 vertices total).
- Octa skeleton re-derived: 12 edges among octa vertices at dist2==8.
- Octa faces 8x000; outer tetra faces 24x exactly one 0 (base edge,
  the octa edge) — same incidence rule, no direction chosen.
- Around octa edge X-Y in patch: central octa + 2 tetras = 3 of the
  4 alternating T-O-T-O slots of the infinite honeycomb (4th slot =
  neighbouring octa outside patch; honest boundary count).
- Gear seams measured: two tetras NEVER share an apex edge — tetras
  meet each other only along octa edges (seam sum 0+0); within one
  tetra, face seams along apex edges sum 1+1=2, along base edges 0.
  So the 210 seam state lives inside the tetra fold, the 0 seam is
  exactly the tetra-octa boundary. (First assertion assumed apex
  seams between tetras; refuted by geometry, corrected.)
- Surface ring around octa vertex +X: 8 outer faces, single closed
  cycle through vertex-incident edges (not 6 — patch surface ring at
  an octa vertex joins 4 tetras x 2 faces).

Closes the two remaining items from the 3D probe: multi-cell patch
incidence + folded-CD gear seams. Still open by design: infinite
patch dilation beyond 1 layer (rule is per-cell local, no blocker).

## Honeycomb layers probe 2026-12-31 (triangle_honeycomb_layers_probe.py, ALL PASS)

BFS dilation across faces (octa<->tetra neighbours by exact reflection
formulas; apex across octa face = sum(face) - 2*centre):
depth counts octa/tetra = 1 / 8 / 12 / 48 (depths 0..3).
- No global zero set in a multi-cell patch: every honeycomb edge lies
  in some octahedron (census: 120 of 216 patch edges in >=1 patch
  octa; membership 1x84, 2x36, rest boundary). The zero rule is LOCAL
  per octahedron: for each octa, every neighbouring tetra's other
  faces carry exactly one edge of that octa's skeleton (104 adjacent
  pairs checked), shared face reads 000. Holds at every layer.
- Cells around central vertex (+2,0,0): 8 tetra + 5 octa present
  (6th octa at dual-depth 4, outside patch) — tetra count matches the
  cuboctahedron vertex figure (8 triangular faces) exactly.
Closes the infinite-dilation item: the rule is per-cell local and
survives dilation to depth 3 with no drift.

## Decode-book sections (owner summary, 2026-12-31 night)

One 256-entry book, token spine byte//4 (52 letters + 12 numbers),
second axis named by section. Two lines of use:

- ANN line: split pools — outer letter pool 52 + inner card pool
  12x4=48 (identity/fingerprint; inner derived from outer pair,
  full name 6+24+24=54 symbols, independent 30, per-view use 15).
  Implemented in seed engine (gen_swarm.py PAIRMODE, commit 27ccb8a):
  token stage coarse, symbol stage refine.
- Tensor line: letter x color = 256 byte lookup for model weights
  (full byte per position; joint pair16 token|symbol|colour form
  measured lossless round111 when a pair of bytes is coded jointly).
- Lookbook (decode book) line: card x symbol = 256 — the inner-face
  reading of the same byte (symbol = second axis on card side,
  colour = second axis on letter side).

Expansion lever if pools ever run short: add colours on the letter
side only (4->8->16 colours: 256->512->1024); symbol side stays 4
(structural). Capacity check: factorial/no-repeat pool use is a
negligible fraction of P(52,15) ~ 1e25 paths for ~70k items.

## Diamond seam / sliding window / Peano tetra walk (owner, 2026-12-31 late)

- Octahedron vertex axes (6 vertices) ARE xyz (the 3 center squares);
  face normals are <111>, tilted 54.7deg from xyz — triangle planes live
  on the tilted set, square planes on the straight set.
- The 8 tetrahedra around an octahedron: apex across each face lands at
  (+-1,+-1,+-1) = cube corners = the 8 octants (sign triples).
- Octahedron drawn vertex-up = diamond: upper pyramid (+) base-to-base
  with lower pyramid (-). Its equator square is the SEAM between the
  two sides; every face touching the seam belongs to a pyramid — the
  border is pyramids all along. Crossing the seam: + here = - there,
  face flips to its prime mirror (alpha<->alpha'), the invisible U-U
  line in triangle terms, the shared CD edge in Thompson-pair terms.
  No third territory at the seam: no zero zone, both sides always present.
- The seam works as a SLIDING WINDOW: the window slides across it, the
  visible side swaps +/-, the register behind never changes.
- Tetra rolling walk = Peano curve structurally: both base-3 recursive
  (triangle midpoint subdivision 1->3->9; Peano 3^n blocks) vs Hilbert
  base-2/4; the up/down flip per roll matches Peano's U-turn motif.
  Recorded distinction (HANDOFF-CURRENT): square Peano = 4-point U-turn
  motif cutting Hilbert every 3 points (core/isometric_map.h:114);
  triangle rolling is the separate variant of the same idea.

## Isometric promotion + hourglass offset + Metatron skeleton (owner image, 2026-12-31)

- The same pattern promotes across geometries: 3 rhombus sets
  (red/green/blue, the diamond pair of triangles) meet at the center
  point and read as the 3 visible faces of an ISOMETRIC CUBE; their
  union outline is a hexagon. Square<->triangle is a view change of
  one rhombus cell, not a rebuild.
- Six outer vector pairs around the hexagon are OFFSET pairs
  (hourglass push/pull): each pair is the +/- antipode offset pushed
  across the seam — sliding-window motion, register unchanged.
- The overlapping-circles lattice underneath carries the Metatron's
  cube skeleton: circles at triangular-lattice points with connecting
  lines expose the platonic nesting (tetra/octa/cube) in one figure.
