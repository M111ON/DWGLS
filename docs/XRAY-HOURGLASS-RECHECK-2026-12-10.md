# XRAY-HOURGLASS-RECHECK-2026-12-10

Re-check of the "entropy x-ray / hourglass / apex" thread at the owner's request. Sources read:
`I:\tools\entropy_xray.{c,h}`, `I:\tools\ann\docs\failed-experiments\xray\README.md`,
`experiments\Hourglass-2026-10-01\hourglass_probe.py`,
`experiments\apex-hidden-2026-09-29\REPORT-2026-10-30.md`,
`C:\Users\Administrator.AVENTADOR\Downloads\captures\2026-11-10\notebook.md`.

## 1. entropy_xray - the previous verdict is right about this code

`xray_scan_cell` (entropy_xray.c:16-53) never reads stored bytes: it feeds the cell ordinal
into splitmix64 for 8 rounds and measures popcount. The "entropy" is a function of the row
number, so the 470-530 density band prunes ~17% of anything (README: 17.10 / 16.96 / 17.06 /
16.84 / 17.14% over five domains). `ann_search.c` does not call it (grep: no match).

The self-test passes 6/6 (`test_entropy_xray.exe`), but it only checks determinism,
statelessness and performance - not that the statistic means anything.

The concept the owner remembered (hourglass push, overpush, folding into the apex) is NOT in
this code, so "does not work" applies to the ordinal version only.

## 2. hourglass fold on real Q8_0 weights - re-run, GATE 1 FAIL

`python hourglass_probe.py Qwen2.5-0.5B-Instruct-Q8_0.gguf --zcap 2000000 --max-elems 8000000`
(120 tensors, 55.9% of Q8_0 2D values):

```
layout     vmap     H1      zlib    dH1     dzlib
id         raw     7.632   7.714   +0.000  +0.000
fold_il    raw     7.635   7.713   +0.003  -0.001
best non-baseline by zlib: transpose/zigzag (+0.06%)
GATE 1: FAIL -> layout is organization only, not size.
```

The hourglass fold is a valid bijection and roundtrips exactly, but it does not make the
stream cheaper to code. All layouts are within noise of identity.

## 3. stride codec - re-run, PASS

`python stride_codec.py Qwen2.5-0.5B-Instruct-Q8_0.gguf 34000022 1020000 q8`:
frustum strides collapse by `v2(k)` (k=2 -> 1 bit, 4 -> 2, 8 -> 3, 12 -> 2, 16 -> 4),
`exact=True` at every level. A frustum push is priced exactly: the bits it hides are the bits
that must be stored.

## 4. the apex is a ledger, not a free lunch

The apex-hidden report (REPORT-2026-10-30.md §2-3) states the two facts that close this:

- `x * 2^j mod 256` is coarse-grain-by-`2^j` then relabel - "that is the frustum operation exactly".
- Delta H = Delta I exactly (7.6733 -> 8.6729 against 0.0003 -> 1.0000): the entropy that
  appears in the values IS the bit moved into the address. Net gain zero.

So an overpush folds real entropy into the apex, and the apex holds exactly what was folded -
nothing is lost, nothing is saved.

## 5. the notebook's entropy-routing model - independently compiled and verified

The marimo notebook (`Constrained Entropy Routing`) embeds a complete C model: 4 quadrants +
a central void that is the entropy ledger, with `shift_diagonal` (homothety), `shift_perpendicular`
(inject/extract to the void) and `reflect_quadrant` (involution). Extracted the three embedded C
sources and built them with `gcc -std=c11 -Wall -Wextra -O2` (MinGW):

```
test_entropy_routing.exe : Results: 20 passed, 0 failed  (ALL TESTS PASSED - LOSSLESS PROVEN)
test_entropy_fuzz.exe    : Results: 31 passed, 0 failed  (ALL EXTENDED TESTS PASSED)
```

The void-ledger model is lossless and conservative as claimed. The notebook also records a real
bug it caught: `>> 1` is floor division and breaks odd-value inverses; the fix is symmetric
division (round-toward-zero).

**Parking asymmetry** (owner's observation: pushing up/down parks the figure as a line, shifting
left/right does not). Ran the extracted model 10 pushes with `(dx,dy) = (R,0)`, tracking the
quadrant spread (max-min) and the void:

```
step   perp spread   perp void   diag spread   diag void
   0        196608      327680        196608      327680
   5        196603      311295        262148      327680
  10        196598      294910        327688      327680
```

Perpendicular push keeps the spread parked (196608 -> 196598, rigid) and drains the void
(327680 -> 294910): the shape stays, the ledger moves. Diagonal push does the opposite - the
spread grows (196608 -> 327688) and the void is untouched. That is the numeric form of the
remembered asymmetry, and it matches the Minkowski reading: a boost is a hyperbolic rotation
that slides points along the invariant hyperbola `x^2 - (ct)^2` (and tilts the simultaneity
planes - the red/blue planes of the twin-paradox figure), while a spatial translation does not
preserve the interval family.

**0 is a value, not emptiness** (owner's remembered lesson, re-measured). Pushed a state 64x
perpendicular with `(-0x1000, 0)` until one quadrant became exactly 0, then inverted:

```
after 64 pushes: quad=[32768, 0, 163840, 229376] void=458752
inverse keeping zeros : bit-exact
inverse dropping zeros: LOST - cannot go home
```

The zero quadrant is real state; a "clean" that skips or clears it breaks the inverse
immediately. Same lesson as the tess zero-fill bug (#6229): a zero-filled tensor is a value,
and llama reads it as garbage output - zero is never "missing".

Also worth noting: the alternating `x3, x4, x3, x4` pattern the owner remembers (up to x12) is
the same repeater as the time/ring ladder `10 < 30 < 120 < 360 < 1440` (x3, x4, x3, x4) in
`docs/RING-CHECKPOINT-LADDER-2026-12-08.md` - 12 = 3 x 4 either way.

## Verdict

- xray: dead as a ranking signal (ordinal hash), and the previous agent's retired note is correct
  for that code.
- hourglass fold as a *size* device: dead on real weights (GATE 1 FAIL, re-measured).
- apex/void as a *ledger* for lossless routing: works (20/0, 31/0 re-verified) - useful for
  state movement and reversible transforms, not for compression, consistent with MAP not COMPRESS.
