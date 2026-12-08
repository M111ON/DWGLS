# RING-CHECKPOINT-LADDER-2026-12-08

Source: owner design session 2026-12-08 (hourglass walk + `frame_seek` 1440 problem).
Status: design record, not yet implemented. Consumer to name before any code: the CLIM section
(`core/clim_record.h`, `TESS_SECTION_CLIM`) in the pack, or the hyper-Wang frame ring
(`core/geo_hyper_wang.h`).

## 1. The ring

`1440 = 144 hyper cells x 10 phases` (`geo_hyper_wang.h`). One ring is the whole temporal
period; a frame is `g in [0, 1440)`.

The ring does NOT tile the 20736 spatial field (`20736 / 1440 = 14.4`). That is fine: the ring is
a checkpoint ladder, not a partition of the field.

## 2. The ladder

Two ladders are the same generator with different seeds (x3, x4 alternating):

| ladder | steps |
|---|---|
| hourglass (existing) | 4 -> 12 -> 48 -> 144 -> 576 -> 1728 |
| ring (this design)  | 10 -> 30 -> 120 -> 360 -> 1440 |

Generator: `L(k+1) = L(k) * (3 if k even else 4)`, so two steps are x12 and
`1440 = 10 * 12^2`, `1728 = 4 * 12^3`.
Every level divides the next: `10 | 30 | 120 | 360 | 1440`.

## 3. Mixed-radix digits (the address)

`g` decomposes uniquely (d0 in [0,10), d1 in [0,3), d2 in [0,4), d3 in [0,3), d4 in [0,4)):

```
g = d0 + 10 * (d1 + 3 * (d2 + 4 * (d3 + 3 * d4)))
```

Digit extraction (integer only, no search):

```
d0 = g % 10;  q = g / 10
d1 = q % 3;   q = q / 3
d2 = q % 4;   q = q / 4
d3 = q % 3;   q = q / 3
d4 = q % 4
```

Reconstruction is the same formula read upward. Both are exact for every `g in [0,1440)`.

Worked example `g = 1000`: d = (0,1,1,2,2) and
`0 + 10*(1 + 3*(1 + 4*(2 + 3*2))) = 1000`.

## 4. Checkpoint record

One record per chunk, stored at the ladder level the chunk is aligned to:

```
struct RingCheckpoint {
    uint32_t ring_id;     /* which 1440-ring (g / 1440 of the global frame) */
    uint16_t r4;          /* g mod 1440  (always stored)                    */
    uint16_t r3;          /* g mod 360   (repeater)                         */
    uint16_t r2;          /* g mod 120   (repeater)                         */
    uint16_t r1;          /* g mod 30    (repeater)                         */
    uint16_t r0;          /* g mod 10    (repeater; phase)                  */
    uint32_t crc;         /* over the fields above                         */
}
```

Consistency is checkable, not trustable: `r_k == r_{k+1} % L_k` for every k.

## 5. Repeater rules

- **Resync (compute back)**: from any checkpoint `(ring_id, r_k)` the chunk start is
  `g = ring_id * 1440 + r_k`. Higher digits come from the stored higher levels; lower digits are
  recovered by walking the ladder down (`r_{k-1} = r_k % L_{k-1}`).
- **Forward step**: `g+1` is a digit increment with carry (odometer). A carry out of `d0` is one
  phase wrap; out of `d4` is one ring wrap (`ring_id + 1`, `g = 0`).
- **Re-anchor**: a chunk may re-anchor at any level whose checkpoint is present; the level must be
  a divisor of the chunk stride or the chunk straddles a boundary and must split.
- **No search**: every level is a divisor of the next, so `q = r_{k+1} / L_k` is exact.

## 6. A/B alternation (fixed constraint)

The field uses a fixed constraint alternating A, B, A, B. On the ladder A = x3, B = x4:

- A then B = x12 = one complete unit (the same 12 as `GEO_PENTAGONS`, `TH_PENTAGON_NODES`
  seed and `144 = 12^2`).
- Two steps always land on a multiple of 12, so every even level is `seed * 12^k`.
- The alternation is the same triangle/square parity as the tessellation (3-fold and 4-fold
  rotations are the only ones allowed on the plane), so the ladder and the tiling share one
  generator.

## 7. Open decisions

1. Chunk size: which ladder level is the chunk stride (10 / 30 / 120 / 360 / 1440)?
2. Where the records live: `TESS_SECTION_CLIM` window-slide records in the pack, or a sidecar.
3. Whether `ring_id` is bounded (one ring) or open (global frame).
4. Whether the hourglass ladder (seed 4) and the ring ladder (seed 10) are two views of one
   table `seed x 12^k` - if so, one checker can validate both.

## 8. Time identity (owner, 2026-12-08)

One day: `1440 minutes`, `86400 seconds`, `24 hours`. The owner's chain:

```
40 x 40 x 6 x 9 = 86400          (set 100 aside: 16 x 6 x 9 = 864)
864 x 24 = 20736                (exact)
144 x 10 = 1440                 (the ring: 144 cells x 10 phases)
36 x 40 = 1440 and 36 x 24 = 864 (the 36 "header" rounds meet both)
```

The clean invariant behind it:

```
86400 x 24 = 1440^2 = 2,073,600 = 20736 x 100
20736 = 144^2 = (1440 / 10)^2
```

Why it is exact: `86400 = 2^7 x 3^3 x 5^2`, `24 = 2^3 x 3`, `100 = 2^2 x 5^2`, so
`86400 x 24 / 100 = 2^8 x 3^4 = 20736` - the only prime outside the 3-smooth family (`5^2`) is
cancelled by the 100. The owner calls the /100 "unprincipled"; it is accepted because the result
is exact, and it is literally `10^2`, the ladder seed squared.

Read as a clock, the ladder is: **10 min < 30 min < 2 h < 6 h < 24 h**.

`36 = 6^2` is the shared unit: `1440 = 36 x 40`, `864 = 36 x 24`, `20736 = 36 x 576 = 6^2 x 24^2`.

Consequence that matters: time -> field is exact integer indexing (no rounding), so a video
frame index maps to `(ring_id = g / 1440, offset = g % 1440)` and then to
`(cell = offset / 10, phase = offset % 10)` with no search.

Caveat: this is an identity, not evidence that the field was designed from time.

