# LBLOCK-SNAP-2026-12-30 — session record (LCC trace + L-Block snap + AD + triangle field spec)

Branch `feat/geo-native-fs`. Commits this session: `a0a55a1` (LCC),
`2ff9ca3` (snap probe), `76df671` (stateless walker), `93eae86` (AD probe).
Owner spec statements are marked **[owner]**; everything else is measured
in this session. Probe sources: `experiments/lcc-wire-2026-12-30/`,
`experiments/lblock-snap-2026-12-30/`.

## 1. LCC trace across representations (measured, a0a55a1)

- `core/tess_lettercube.h` upgraded additively: index-based `LCKey{box,pair,inner}`,
  `lc_flat_to_key`/`lc_key_to_flat`, full inner 0..863. Old value-bucket API kept
  (256 weights x 36 layers reach only 864/20736 slots — bucket, not address).
- `tests/test_lettercube.c` Test 11: 21/21 PASS, independent spec-formula oracle;
  mutation LC_INNER 864->863 -> 3 FAIL, restored. Test joined Makefile GEO_FAST.
  `test_deterministic` 15/0 unaffected.
- Cross-representation trace (bf16 safetensors base vs dequantized GGUF):
  corr embed Q8_0 0.99998, blk11 ffn_down Q6_K 0.99981, blk0 attn_q Q5_0 0.99890.
  Quant error is per-type (median |delta| 7.3e-5 / 2.4e-4 / 1.45e-3), NOT per-pair
  (within-tensor pair medians span 1.00x–1.24x). FT touch: embed 0.00%, blk0 attn_q
  0.00%, blk11 ffn_down 87.21% (85–90% per pair). Verdict: LCC key = identity/trace
  + touch-map coordinate at tensor/layer grain, not an error predictor.
- Hallucination trace bound **[owner discussion, agreed]**: weight trace localizes
  *suspect tensors* (touch-map, quant error) and `TESS_LOGIT_HASH`
  (`tools/tesspack_server.c:342`) shows *where answers diverge*, but neither gives
  per-token causality. Causal proof needs layer ablation swaps. Weights are the
  ingredient registry; activations are the cooking record (not yet recorded).

## 2. L-Block snap: 2x2 self-location + colour tag (measured, 2ff9ca3)

Owner drawing spec: 2x2 arrangement `A D / B C`, one-hot mask per cell in letter
order A,B,C,D (B=0100), red edge + triangle apex per cell, clockwise outer frame.

- mask<->letter<->(x,y) bijection; tag mirror*4+rot decodes to drawing red/apex
  dirs for all 4 cells; mirror bit necessary (A,D share rot=0, apex W vs E).
- Quadtree recursion depth1-3 (<=8x8): blind decode from per-level masks, 0 collisions.
- Honest split: position carried by mask (= standard quadtree bits); direction
  carried by tag. Mutation-checked.

## 3. Stateless walker (measured negative at depth2, 76df671)

Walker input per cell = (mask, tag) only. Rule family
`exit = rotCW(apex, a + b*mirror + c*rot)`, all 64 triples brute-forced:

- Depth1: exactly 2/64 Hamiltonian — (1,1,2) = CW A->D->C->B->A (drawing order),
  (2,1,2) = CCW mirror. Essentially unique up to chirality.
- Depth2 (4x4, quadrant-composed tags, fingerprints distinct 16/16): 0/64 in this
  family AND 0/64 in the heading family (`exit = heading_in rotated by tag`).
  Depth1 heading solution (3,0,0) never reads the tag (trivial perimeter rule).
- Missing ingredient identified by owner in the next drawing: quadrant entry/exit
  port typing (see section 4), not yet wired into the depth2 walk.

## 4. AD seam: one missing line orients the whole block (measured, 93eae86)

Owner drawing 2: three dashed links typed by meeting ports —
left-left = ab (A-B), right-left = bc (B-C), right-right = cd (C-D),
no link = ad (A-D). Chain A->B->C->D; ad is the open seam (tile entry/exit
to the level above).

- Blind scan: exactly one missing adjacency (ad) in all 8 orientations.
- Descriptor (seam-midpoint direction from centre, axis, entry->exit vector)
  is a bijection over the 8 dihedral orientations; rule decoder
  (offset-dir -> rot, vector -> mirror) recovers T from ad alone.
- Depth2 whole-block coarse ad: same bijection, 8/8.
- Owner summary **[owner]**: everything folds to finding the single AD line;
  the rest was the story that discovers it. Two gears: AD orients (gear 1),
  ab/bc/cd links walk (gear 2). Orientation needs AD only; walking still
  needs the links and a block frame to define "north" of the seam.
- **[owner]** Scope: AD principle does not apply inside the 2x2 field itself
  (different detail/formula — 2x2 and first composite 4x4 are hand-defined
  base cases); from fields larger than 4x4 the two gears apply uniformly
  per quadtree level. NOT yet probe-verified above depth2 (descriptor
  bijection only); the port-typed depth2 walk is the queued next step.

## 5. Triangle field: rolling on octa+tetra **[owner spec, not yet implemented/tested]**

- Field = octahedron core with tetrahedra on its faces (drawing);
  a cell always has a face glued to an octa face.
- Walk = rolling (wheel-like) over octa edges; the face touching octa is
  state `0` — it encodes *which face is down/contacting*, NOT a step count.
- Triangle subdivides into 4 (3 corners + central inverted); initial state
  must be set before walking. Walking states carry exactly two `1`s among
  three slots (110, 101, 011); `111`/`000` are reserved to mark axes
  (front/back, top/bottom — the two gears). Owner open question: whether
  the two gears' codes can be added (digit sums producing `2`, e.g. 210, 102).
- Distinct branches, do not mix: square plane = Hilbert base-2 (2D, AD system);
  triangle = Peano base-3; Hilbert 3D (octant-threading) is a separate branch
  whose 2D tile rules do not transfer.

## 6. Peano records vs owner triangle variant

Recorded in repo (memory #8546, `core/isometric_map.h:114-115`): the square
Peano motif is 4 points / 3 steps (0,0)->(0,1)->(1,1)->(1,0) = down,right,up
(U-turn, turn at every step), used to cut Hilbert every 3 points into
successive L orientations (_, \|, -, |\).
Owner triangle variant (section 5) is separate: rolling on octa edges,
`0` = contact face. Owner corrected an earlier "111 then turn" recollection:
`0` counts facing, not steps.

## 7. Field skeleton and two worlds **[owner spec]**

- Field built from 3 octahedra; their square cross-sections are the xyz
  planes. 8 octants exist per axis as 8x3 (per-axis). Usable numbers
  everywhere: 3 and 4 (8x3=24 = the 24 LCC pairs; same skeleton in many
  places, but each place reads it differently per use — structure shared,
  readout local).
- Two worlds: positive (visible) and negative/hyperbolic (invisible),
  not counted together but required equal; x2 -> 48 (24 visible + 24 hidden,
  cf. cube 2x2x2 x 6 faces = 48). Triangle world likewise has a hidden side.
  Conservation: nothing vanishes — removed from one side reappears on the other.
- The hidden side works automatically by construction; it only needs
  instrumentation installed if its state/balance must be observed.
- **No zero (hard rule, also `.agents/rules.md:66`)**: every 0 must gain an
  offset/delta or the walk loops forever at a fixed point.
- **[owner]** 0..1 is reserved space (memory #7808 records owner reserving
  0<=x<1; source file lives on another drive, not verifiable from this box):
  intended as micro/nano scale space, and as the decimal slice of an
  int+decimal split (int part >=1 in the main world, decimal part in the
  reserved band) for a possible future beyond int-only.

## Open next steps (not done)

1. Port-typed depth2 walk: use coarse-ad descriptor (section 4) as the
   quadrant entry state inside `snap_walk.py` recursion; retest 4x4->8x8.
2. Triangle rolling probe: implement section 5 codes (two-1s states,
   111/000 axis markers, optional gear addition) as a standalone test
   before any core promotion (wiring gate: name consumer first).
3. Runtime activation tap in serve path (only if a divergence hunt needs it).
