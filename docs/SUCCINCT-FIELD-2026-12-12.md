# SUCCINCT FIELD - 2026-12-12

Elias-Fano (EF) on the field's slot sets, lossless through stride-37.
Probe: `experiments/succinct-field-2026-12-12/ef_field_probe.py`

## What was proven
1. EF encode -> decode is exact on 200 random sets over universes 1..100000 plus edge
   cases (empty, single, full).
2. Real Q8_0 weights scattered into the 20736 field (slot = i*37 mod 20736, inverse
   16813): the stored slot set decodes back, inverts to the original index order and the
   value sequence is byte-identical - for full capos and for a partial capo.
3. Cost, universe 20736 (bitmap = 20736 bits, raw list = 10 b/element):

| density | n | EF bits | vs bitmap |
|---|---|---|---|
| 0.1% | 20 | 272 | 0.013 |
| 1% | 207 | 1,901 | 0.092 |
| 5% | 1,036 | 7,020 | 0.339 |
| 10% | 2,073 | 11,940 | 0.576 |
| 25% | 5,184 | 23,328 | 1.125 |
| 50% | 10,368 | 36,288 | 1.750 |
| 100% | 20,736 | 51,840 | 2.500 |

## Reading
- EF wins only for the minority side below ~12%: store whichever is smaller, active
  slots or holes, with one flag bit. A full capo then costs 0 bits for its address
  metadata (holes = empty set), and a 0.1% set costs 272 bits instead of 20,736.
- Above ~12% a plain bitmap is smaller; at 53% (the partial capo measured) both sides
  lose to the bitmap. Very small sets (<~30 elements) are cheaper as a raw position
  list than as EF.
- EF's format supports rank/select random access (select samples are part of the bit
  count); the probe decoder currently scans the unary vector, so O(1) select is a
  property of the format, not yet of this implementation.

## Relation to beam
EF stores the same information (a set) in near-optimal bits without any projection
map, and beats the beam codec 6-29x on sparse sets (see HANDOFF-BEAM-REVERSE). The beam
scheme's only distinct value is its queryable view algebra, not its size.
