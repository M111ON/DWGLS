# GEOMATRIX-SCALE-2026-12-10

**Owner's framing (recorded as stated):** the 12⁴ ladder is not shrinking or expanding. Both
directions *add* cells - it is subdivision, the same operation seen from a small field or a big
field. This is the way the owner often works: find a way for the pieces to connect.

## Verified ladder (all exact)

```
128 x 6 = 32 x 24 = 16 x 48 = 768
768 x 27 = 20,736
rebalance one 3:  768 / 3 = 256 = 16 x 16 = 4^4
                  27  x 3 =  81 = 3^4
4^4 x 3^4 = (4x3)^4 = 12^4 = 20,736
```

## Rubik face x bitboard

| product | value | factorization | x back to 20736 |
|---|---|---|---|
| 54 x 64 (8x8) | 3,456 | 2^7 x 3^3 = 128 x 27 | x 6 |
| 54 x 16 (4x4) | 864 | 2^5 x 3^3 = 27 x 32 | x 24 |
| 54 x 4 (2x2) | 216 | 2^3 x 3^3 = 6^3 | x 96 |
| 54 x 32 | 1,728 | 12^3 | x 12 |

The bitboard sizes 2x2, 4x4, 8x8 = 4, 16, 64 are the quadtree ladder `1 < 4 < 16 < 64`
(memory #7166), so the Geomatrix product and the quadtree anchor are the same numbers.
`54 x 64 = 128 x 27` and `128 x 162 = 20736` (162 = 6 x 27) is the field's core equation
(#6497: 128 x 162 = 144 x 144 = 20736).

## Hexagonal cylinder

Owner's sketch: unfold the cube into a cylinder, forced hexagonal, giving 3456 in 3 sets of
opposite pairs.

Verified arithmetic:

- `3456 = 54 x 64 = 128 x 27 = 3 x 1152` - exactly 3 tesseracts (one tesseract = 8 cube x 144 = 1152).
- `3 x 3456 = 10368 = 20736 / 2` - exactly half the field = 9 tesseracts.
- 18 tesseracts pair into 9 antipodal pairs, so 9 tesseracts is exactly one representative per
  pair. That matches the antipodal 1/2 rule (#6191: antipodal pairing is the only real
  compression; everything else conserves bits).
- Also `3456 = 6 x 576 = 6 x 24^2` (24 = the cube's rotation group), and `144 = 6 x 24` - a
  hexagonal reading of 6 sides x 24 per side is arithmetically available.

**Not fixed yet:** which 3 sets, and how the cube actually unfolds onto the hexagonal cylinder.
The number matches (3456 x 3 = antipodal half); the embedding is a sketch to be pinned down.

## Dodecahedron (owner's construction, arithmetic verified)

12 pentagonal faces, each holding `4^3 x 3^3 = 1728`:

- `1728 x 12 = 20736` - the 12 faces tile the field exactly (it is 12^4 = 12 x 12^3).
- Faces do not align, so merge opposite faces: `1728 x 2 = 3456` per pair, 6 pairs,
  `3456 x 6 = 20736`.
- This is already the field's own structure: `GEO_PENTAGONS = 12` (tri_hex_tess.h) with
  "12 pentagons x 1728 nodes" (geo_hyperbolic_walk.h) - the Goldberg pentagon islands - and
  `test_ring_compat` already recorded that 1728 x 12 and 3456 x 6 tile 20736 while 1440/720
  do not (CHECKPOINT-2026-12-07).
- The icosahedron is the dual: it has 12 vertices, so `12 x 1728` is simultaneously the
  dodecahedron's faces and the icosahedron's vertices.

Honest caveat on "icosphere is in the equation from the start" - now resolved: the owner
supplied the derivation. An icosphere at L2 / frequency 4 has
`V = 10 F^2 + 2 = 162` vertices (12 pentagonal + 150 hexagonal), `E = 30 F^2 = 480` and
`F = 20 F^2 = 320` triangular faces, and Euler checks: 162 - 480 + 320 = 2. So
`128 x 162` reads as **128 cells per icosphere vertex** and `144 x 144` is the square view of
the same field. The 12 pentagonal vertices are GEO_PENTAGONS; the field is 12 pentagon islands
x 1728 OR 162 vertices x 128, two partitions of the same 20736.

## L3 field (owner's continuation)

"Just add a zero everywhere": 1280 x 1620 = 1440 x 1440 = 2,073,600 = 20736 x 100.

- Verified: 1280 x 1620 = 2,073,600 and 1440^2 = 2,073,600, so the square form survives.
- 1280 = 20 x 8^2 is the icosphere's FACE count at frequency 8 (L3), so the face side grows
  exactly as 20 F^2.
- But 1620 = 162 x 10 is the decimal zero-fill of the L2 VERTEX count, not the L3 one: at
  F = 8, V = 10 x 64 + 2 = 642. And 2,073,600 is not divisible by 642, so this L3 field is not
  vertex-aligned the way L2 is (128 per vertex). The x100 rule keeps the square and the time
  identity - 2,073,600 = 86400 x 24 = 1440^2, one day of seconds x 24 - but not the vertex split.
