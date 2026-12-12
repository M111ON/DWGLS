# MAGIC144 — Diamond view of the 4×4 cell grid (45° embedding)

- Date: 2026-12-12
- Repo: `I:\DWGLS-native-fs` (Windows, pwsh)
- New artifacts (no existing files modified):
  - `experiments/magic-square-2026-12-12/diamond/build_model.py`
  - `experiments/magic-square-2026-12-12/diamond/compute_all.py`
  - `experiments/magic-square-2026-12-12/diamond/model_partA.json`
  - `experiments/magic-square-2026-12-12/diamond/results.json`

This note records the geometry implied by the owner’s drawing:
a 24×24 mesh with alternating band widths **3,4,3,4,3,4,3** (sum 24), rotated 45°, producing the diamond layout of **16 pink numbers = 4×4 cells** and **9 grey numbers = interior vertices of the 4×4 grid** (total 25). All numbers below come from running the scripts above (receipts).

---

## 0) Commands (receipts)

Run from repo root (`I:\DWGLS-native-fs`), PowerShell/pwsh:

```powershell
python experiments/magic-square-2026-12-12/diamond/build_model.py
python experiments/magic-square-2026-12-12/diamond/compute_all.py
```

Key outputs are embedded in sections 1–4. Full machine outputs are in:
- `experiments/magic-square-2026-12-12/diamond/model_partA.json`
- `experiments/magic-square-2026-12-12/diamond/results.json`

---

## 1) Exact embedding (reproducing the diamond)

### 1.1 Axis-aligned 24×24 mesh (from the drawing)
From `build_model.py` (Part A):

- `bands = [3, 4, 3, 4, 3, 4, 3]`, `sum = 24`
- Gridline positions along x (and y): `xs = [0, 3, 7, 10, 14, 17, 21, 24]`
- This gives an 8×8 grid of intersection points and **7×7 = 49** rectangular cells with alternating sizes `(w_i,w_j)`, `w_i ∈ {3,4}`.

### 1.2 45° rotation about center (12,12)
Rotate each grid intersection `(x,y)` by 45° about center `(cx,cy)=(12,12)`:

```
X = cx + (x-cx)*cos45° - (y-cy)*sin45°
Y = cy + (x-cx)*sin45° + (y-cy)*cos45°
```

`build_model.py` (Part B) prints all 64 rotated points; rotated X/Y ranges are `[-4.970563, 28.970563]`, `[-4.970563, 28.970563]` (values are `±12±12*cos45°` scaled in that offset form).

### 1.3 The diamond (ASCII) and element mapping
The owner’s pasted diamond (rows top→bottom) is:

```
             1
         5  18   2
       9 21  6  19   3
  13  24 10 22   7  20  4
      14 25 11  23   8
         15 26  12
            16
```

From `compute_all.py` verification:
- **16 pink (cell) numbers**: `{1..16}` (all present)
- **9 grey (interior vertices of the 4×4 grid) numbers**: `{18,19,20,21,22,23,24,25,26}` (all present; note `17` is not used)

Total = 25 = 4² + 3².

### 1.4 Why diagonals alternate 4,3,4,3,4,3,4 (and the “odd/even offsets” note)
In the **original axis-aligned** mesh, moving along a gridline direction between consecutive gridpoints gives segment lengths equal to the band widths: `3,4,3,4,3,4,3` (verified by rotation-preserved distances in `build_model.py` context). After 45° rotation these same segments become the diagonal-direction spacings in the rotated view.

For a general **n×n cell grid** diamond, the combined diagonal is partitioned into **2n−1** alternating segments:
- values: `v_i = n` if `i` is even, else `v_{i}=n−1`, for `i = 0..2n−2`
- for **n=4**: `4,3,4,3,4,3,4` (sum 25)

Counts:
- even indices: **n** segments of length **n** → total contribution **n²**
- odd indices: **n−1** segments of length **n−1** → total contribution **(n−1)²**
- total items = **n² + (n−1)²**

The problem states: “(cells on odd offsets, vertices on even offsets)”. In this drawing’s row/element-type alternation, **cell-type elements** appear on the odd-offset rows of that diamond layout and **vertex-type elements** on even-offset rows; geometrically the segment-length assignment is the alternating pair `(n, n−1)` over the 2n−1 diagonal steps. The script output above states this mapping explicitly (see `compute_all.py` Part 1&2 note). In short: the 4×4 cell grid yields 16 “cell” items and 9 “vertex” items placed in that alternating diamond; the diagonal step lengths come from the `n,(n−1),…` sequence with that offset convention as written in the problem.

---

## 2) n² + (n−1)² = (n+1)² holds only for n = 4

From `compute_all.py` (Part 1&2 table, n=1..12):

| n | n²+(n−1)² | diagonal segments (count) | sequence | sum | perfect square? |
|---|---:|---:|---|---:|---|
| 1 | 1+0=1 | 1 | `[1]` | 1 | yes (1²) |
| 2 | 4+1=5 | 3 | `[2,1,2]` | 5 | no |
| 3 | 9+4=13 | 5 | `[3,2,3,2,3]` | 13 | no |
| 4 | 16+9=25 | 7 | `[4,3,4,3,4,3,4]` | 25 | **yes (5²)** |
| 5 | 25+16=41 | 9 | `[5,4,5,4,5,4,5,4,5]` | 41 | no |
| 6 | 36+25=61 | 11 | `[6,5,6,5,6,5,6,5,6,5,6]` | 61 | no |
| 7 | 49+36=85 | 13 | `[7,6,7,6,7,6,7,6,7,6,7,6,7]` | 85 | no |
| 8 | 64+49=113 | 15 | `[8,7,8,7,8,7,8,7,8,7,8,7,8,7,8]` | 113 | no |
| 9 | 81+64=145 | 17 | `[9,8,9,8,9,8,9,8,9,8,9,8,9,8,9,8,9]` | 145 | no |
| 10 | 100+81=181 | 19 | `[10,9,10,9,...,10,9,10]` | 181 | no |
| 11 | 121+100=221 | 21 | `[11,10,11,10,...,11,10,11]` | 221 | no |
| 12 | 144+121=265 | 23 | `[12,11,12,11,...,12,11,12]` | 265 | no |

Algebraically, `n² + (n−1)² = 2n² − 2n + 1 = m², m∈ℤ⁺` gives integer solutions in this positive range only at **n=4 (m=5)** (and n=1 trivial). This is why the “3²+4²=5²” picture is exact for the 4×4 case and not elsewhere among these n.

---

## 3) Lattice points of intersection: rotated n×n square with Z², n=4..9

Setup (from `compute_all.py` Part 3): square `S_n = [0, n−1]²` (side `s = n−1` in grid units, continuous area `s² = (n−1)²`), rotated **45° about its center** `(s/2,s/2)`. Count integer lattice points `(i,j)∈ℤ²` whose inverse-rotated point lies inside (or on) `S_n` (ε-tolerance for float).

Results:

| n | square | side s=n−1 | area_cont = s² | lattice count (inside rotated S_n) | notes (sample for small n) |
|---:|---|---:|---:|---:|---|
| 4 | [0,3]² | 3 | 9 | **12** | points include e.g. (0,1),(0,2),(1,0)..,(3,2) (see JSON) |
| 5 | [0,4]² | 4 | 16 | **13** | e.g. (0,2),(1,1)..,(4,2) |
| 6 | [0,5]² | 5 | 25 | **24** | — |
| 7 | [0,6]² | 6 | 36 | **41** | — |
| 8 | [0,7]² | 7 | 49 | **40** | — |
| 9 | [0,8]² | 8 | 64 | **61** | — |

### Continuous formulas cited (from the problem statement)
“For two unit squares rotated 45 degrees the central overlap is a regular octagon with side `(√2−1)*s`, apothem `s/2`, area `2(√2−1)*s² = 82.84% of the square` (for `s=1`)”.  
**This is the overlap of two squares (a different configuration).** It does **not** state the area of a single rotated square: rotating a single square preserves area `s²`.

### Where discrete counts differ from continuous expectations
- A single rotated square has continuous area `s² = (n−1)²` (unchanged). Lattice-point counts are integer “shape points” and differ from `s²` by boundary/grid-alignment effects (a discrete analogue of Pick/shape lattice counts), not by the 82.84% two-square-overlap octagon.
- The rotated shape is diamond-like; edges cut across the integer grid so counts can be **above or below** naïve rounding (e.g. n=5 gives 13 vs area 16). The cited octagon `2(√2−1)s²` applies only to the **two-square overlap** case mentioned in the problem text and is not the area formula for one rotated `S_n`.

---

## 4) Octagonal bipyramid over that octagon: V,E,F

For a **k-gonal bipyramid** (base a convex k-gon, plus apex above and apex below, joined to every base vertex):
- `V = k + 2`
- `E = k (base) + k (to top) + k (to bottom) = 3k`
- `F = k (top triangles) + k (bottom triangles) = 2k`
- Euler: `V − E + F = (k+2) − 3k + 2k = 2`

**Octagon k=8** (from `compute_all.py` Part 4):
- `V = 8+2 = 10`
- `E = 3*8 = 24`
- `F = 2*8 = 16`
- `V−E+F = 10−24+16 = 2` ✓

---

## Appendix: files and integrity note
- All numeric results above were produced by `experiments/magic-square-2026-12-12/diamond/compute_all.py` and `build_model.py` in this repo (no hand-copied constants except the problem statement text quoted above).
- If you need, re-run the commands in section 0 and compare with `results.json` / console output.
