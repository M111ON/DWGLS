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
