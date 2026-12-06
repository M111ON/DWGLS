# crt_stack_vs_stride37 — results

Date: 2026-11-28 · script: `crt_stack_vs_stride37.py` · raw: `crt_stack_vs_stride37_results.json` (3.7 s)
Structural only (addresses, no values). Constants from DWGLS_GEOMETRIC_STRUCTURES_REFERENCE.md.

## Finding 1 — the existing system already is a torus knot
tesspack `cell = (slot*37) % 20736` with 20736 = 256 x 81 (coprime) is the (G=37) knot on Z256 x Z81.
256 x 81 is the ONLY coprime split of 20736 (2^8 and 3^4). Every chain level also splits coprime:
4, 48=16x3, 144=16x9, 576=64x9, 1728=64x27, 6912=256x27, 20736=256x81.
So "knot + gear" is not new for DWGLS (fan24 CRT is the same idea at 24 = 8x3); what is new is choosing the gear.

## Finding 2 — gear choice (all 6912 gears coprime to 20736 swept)
Batch of consecutive slots (48 / 144 / 576), spread over the 256-axis and the 81-axis.
Score = sum over 6 cases of worst |count - expected| in arcs M/16, M/8, M/4 (lower = more even).

| gear | G | G mod 256 | G mod 81 | score | rank / 6912 |
|---|---|---|---|---|---|
| tesspack stride | 37 | 37 | 37 | 13.8 | 3141 (about median 14.4) |
| golden-CRT (G≈256/phi on one axis, 81/phi on the other, joined by CRT) | 20381 | 157 | 50 | 9.5 | 319 |
| best of sweep | 3679 | 95 | 34 | 7.8 | 1 |
| worst | 20735 | 255 | 80 | 151.3 | 6912 |

Reading: stride 37 is an average gear, not a bad one. Golden-CRT lowers the score ~31%, best gear ~43%.
In absolute terms the 256-axis worst deviation drops from 3 columns to 1-2. Real but small.
All gears keep the O(1) modular inverse (checked), so the swap costs nothing at lookup.

## Finding 3 — Fibonacci circles vs the geojump tower (step cost, 144 cells)
Layers re-entered per step t -> t+1: Fibonacci tree 1.17 (max 8) · geojump-style mixed radix 3x3x16 = 1.07 · 3x48 = 1.01.
Fibonacci is NOT cheaper than the existing mixed radix for moving along one line.

## Not tested / caveats
- Whether a more even batch spread helps real routing/IO is an assumption (goal: equal containers + equal processing).
- Batch = consecutive slots from 0; arc metric only (no page/IO cost). The "levels" block in the JSON is unreliable (loop bug), ignore it.
- 2D Hilbert/Peano locality was not part of this test (stride knot has none by design).
