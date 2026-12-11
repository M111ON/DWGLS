# SANKAKU–LO SHU APEX (4×4) — 2026-12-11

Repo: `I:\DWGLS-native-fs` (Windows). This is a **NEW** analysis doc (no existing files modified).  
Sources read: `.agents/rules.md`, `AGENTS.md`, `experiments/magic-puzzle/HANDOFF_2026-12-11_loshu-tower.md`, `experiments/magic-puzzle/tower_poc.py`, `core/geo_fractal_addr.h`, `experiments/magic-puzzle/tower144_bottom.csv`.

> Prior-art / context note (from repo): `core/geo_fractal_addr.h` states Lo Shu is treated as a deliberately **LOCAL** 3×3 invariant (not a universal address). The “alphabet coincidence” below is checked by enumeration and reported honestly (no numerology).

## 0) What was checked (commands / reproducibility)

All commands run from repo root `I:\DWGLS-native-fs`.

- Re-ran tower to confirm apex:
  - `python experiments/magic-puzzle/tower_poc.py` (seed default `20736`)
  - Printed **Top 4×4 (coarse symbols 1..4)** is:
    ```
    1 2 3 4
    3 4 1 2
    4 1 2 3
    2 3 4 1
    ```
- Confirmed this is taken from `experiments/magic-puzzle/tower144_bottom.csv` via the tower rule (level-1 coarse, footprint `f=36`, sample at `g[R*f][C*f]//f+1`). (Script `experiments/sankaku-2026-12-11/loshu-apex/part1_enum.py` / quick Python checks.)
- Part 1 enumeration script (new): `experiments/sankaku-2026-12-11/loshu-apex/part1_enum.py`

## 1) 4×4 lattice: doubled triangle areas (geometric), “area spectrum” baseline

Grid points are the 16 cell positions of a 4×4 lattice: `(x,y) ∈ {0..3}×{0..3}` (x = column index, y = row index).  
For any triple of distinct points, **doubled area** `D = |x1(y2-y3)+x2(y3-y1)+x3(y1-y2)| ∈ ℤ≥0` (0 iff collinear).

Enumeration over all **C(16,3)=560** triples (exact):

- `D values present: {0,1,2,3,4,5,6,7,8,9}` (so nonzero are exactly **1..9**).
- Histogram (counts over 560 triples):
  - D=0: 44, D=1: 124, D=2: 144, D=3: 92, D=4: 64, D=5: 20, D=6: 48, D=7: 8, D=8: 4, D=9: 12 (sum 560).

This matches the note in-context: on a 4×4 lattice the doubled triangle areas are exactly the integers **1..9** (plus 0 for collinear triples) — the same *alphabet set* as Lo Shu’s 1..9. (This is a geometric/alphabet coincidence to be reported, not assumed as structure beyond enumeration.)

## 2) Part 1 — Enumerate all 576 Latin squares of order 4; “area spectrum” grouping

### 2.1 Count (verified)
- Enumerated all Latin squares of order 4 by backtracking (row-by-row assignments that are permutations per row and all-different per column). 
- **Total count = 576** (matches the well-known value for n=4). Reduced form check (first row `[0,1,2,3]`, first column `[0,1,2,3]^T` in 0-based encoding) gives **4** reduced Latin squares, consistent with 4 × 4! × 3! = 4 × 24 × 6 = 576.

### 2.2 “Area spectrum” (as computed here)
**Definition used (explicit, honest):** for each Latin square we computed the histogram of **doubled areas D** over **all 560 cell-position triples** (the same triples as §1). Since D depends only on the **fixed 4×4 point positions**, this histogram is **identical for every Latin square**.

- Distinct spectra: **1**
- Grouping: **all 576 Latin squares share the same spectrum** (one group of size 576).
- Spectrum (same as §1): `{0:44, 1:124, 2:144, 3:92, 4:64, 5:20, 6:48, 7:8, 8:4, 9:12}` over {0..9}.

**Interpretation (technical):** if “area spectrum” is meant as the geometric doubled-area distribution over positional triples, it is a **position invariant**, not a Latin-square invariant; therefore it does **not** distinguish any of the 576 assignments. If a different meaning was intended (e.g. some Sankaku constraint that jointly uses symbol values in a specific puzzle rule not specified here), that meaning is **not derivable from the stated task text** — this report states the literal/geometric computation performed.

**Casual (บ้านง่ายๆ):** ลองนับสี่เหลี่ยมจัตุรัสละติน 4×4 ทั้งหมดได้ 576 แบบ พอเอา “พื้นที่สามเหลี่ยมคูณสอง” ของทุกเซต 3 จุดบนตาราง 4×4 มานับเป็นสเปกตรัม จะเห็นว่าเป็นตัวเลขชุดเดียวกันทุกแบบ (เพราะขึ้นกับตำแหน่งตาราง ไม่ได้ขึ้นกับการใส่เลข 1..4 ในละตินสแควร์) ดังนั้นแยก 576 แบบไม่ได้เลยด้วยสเปกตรัมแบบนี้ (อยู่กลุ่มเดียวทั้งหมด)

## 3) Part 2 — Apex of the tower (from `tower144_bottom.csv`) and sign counts

### 3.1 Apex (Top 4×4, coarse level-1 of the tower)
From `experiments/magic-puzzle/tower_poc.py` (seed 20736), the **Top 4×4** coarse symbols (each row/col once, values shown as 1..4 in that print) is:
```
1 2 3 4
3 4 1 2
4 1 2 3
2 3 4 1
```
This is the 4×4 Latin square `A` used below (verified Latin). It corresponds to the level-1 footprint sampling described in `tower_poc.py` (`g[R*f][C*f]//f+1`, `f=36`), consistent with `tower144_bottom.csv`.

### 3.2 “Sankaku signs (3 cells + doubled area)” — how many pin the apex uniquely among 576?
**Honest, interpretation-aware answer:**

- Under the **geometric** reading (a Sankaku sign = a triple of **cell positions** together with its **doubled triangle area** `D`, a property of those fixed lattice points), this sign is **independent of the Latin-square symbol assignment** `A` (and of any other Latin square on the same 4×4 grid). Therefore such signs provide **no information** to distinguish among the 576 Latin squares.  
  **Consequence:** **0 effective geometric Sankaku signs** can pin the apex (or any particular Latin square); the ambiguity among 576 remains (in fact the signs are uninformative). You cannot achieve uniqueness by adding more geometric area signs alone.

- If a **different** puzzle-rule meaning was intended (not specified in the task text) — e.g. a Sankaku clue that constrains symbol values by some non-geometric rule tied to “area” in that puzzle — that cannot be derived from the files read; no such rule was implemented/verified here.

**Greedy minimum (by the stated geometric definition):** not applicable to produce uniqueness; the constraint set from geometric (position, D) triples is empty/inert w.r.t. Latin-square assignment choice. Reported as **cannot be pinned by geometric Sankaku (3 cells + doubled area) signs** (0 informative signs).

### 3.3 Futoshiki sign count for the same apex (for comparison)
From `experiments/magic-puzzle/tower_futoshiki.py` output (run shown in this session context):
- For the **Top 4×4** shown, Futoshiki uses **4 inequality signs** (`<`, `>`, `v`, `^`) with **all digits blank**, giving **solutions = 1** (unique). The example answer matches `A` above.
- Summary from that script (order 4): min signs needed range **4–6** over 576 Latin squares; **226** of 576 are **not** identifiable by inequality signs alone (in that Futoshiki-only sense stated by the script).

So for this specific apex: **Futoshiki needs 4 signs** to be unique (by that tool’s result).

### 3.4 Side-by-side (this apex)
- **Geometric Sankaku (3 cells + doubled area), interpreted as position+area triples:** **not informative** for pinning which of the 576 Latin squares is `A` (0 useful signs). Uniqueness **not achievable** from such signs alone.
- **Futoshiki inequality signs (adjacency <,>,v,^ on the 4×4):** **4 signs** suffice to make `A` unique (per `tower_futoshiki.py`).

**Casual (บ้านง่ายๆ):** ถ้า “เครื่องหมาย Sankaku” ที่หมายถึง “เลือก 3 ช่อง + บอกพื้นที่สามเหลี่ยมคูณสองแบบเรขาคณิต” แล้ว เครื่องหมายนี่ไม่ได้บอกว่าเลข 1..4 ในละตินสแควร์ต้องเรียงยังไง (เพราะพื้นที่ขึ้นกับตำแหน่งที่ fix อยู่แล้ว) จึงช่วยล็อกให้เหลือแค่แบบ A ไม่ได้เลย เทียบกับ Futoshiki ที่ใช้เครื่องหมาย <,> ระหว่างช่องข้างกัน แค่ **4 เครื่องหมาย** ก็ทำให้เฉลย A ได้แบบเดียว (จากผลรันทาวเวอร์ฟูโตชิกิ)

## 4) Part 3 — Can the 9 area values on a 4×4 be laid onto a Lo Shu square (8 variants of 3×3 magic square contain 1..9 once each)?

### 4.1 What the enumeration shows (facts)
- Geometric doubled areas present on the 4×4 point lattice (all 560 triples) are **{0,1,2,3,4,5,6,7,8,9}**; the **nonzero** set is **{1..9}** (size 9).
- A Lo Shu 3×3 magic square is a 3×3 arrangement of **{1..9} exactly once** with magic constant 15 (8 variants total). So the **symbol set {1..9} matches in cardinality/content** to the nonzero doubled-area alphabet on 4×4.

**No other structural mapping is asserted here.** In particular:
- The 4×4 lattice gives many triples with different D frequencies (e.g. D=2 appears 144 times in 560) and also gives D=0 (collinear triples); the Lo Shu is a 3×3 number-placement magic square — these are different objects/rules.
- `core/geo_fractal_addr.h` documents Lo Shu-related line-sum fingerprints as a **local** 3×3 tool (e.g. `fractal_line_sum_3x3`, `fractal_n15_count`) in that codebase context; this report does **not** claim a universal address mapping from 4×4 doubled areas to Lo Shu cells beyond the shared alphabet {1..9}.

### 4.2 “Natural relabelling where area d sits at a Lo Shu position?” (only what enumeration shows)
- **Alphabet match (observed):** nonzero doubled areas on 4×4 are exactly **1..9** — same set as Lo Shu entries. This is a **coincidence of the value set** under this geometry + enumeration.
- **No enumeration in this task produced a canonical geometric placement** of “area value d” onto a particular Lo Shu 3×3 cell that is forced by the 4×4 doubled-area structure alone. Any attempt to draw lines like “put d at Lo Shu position P(d)” would be an **additional chosen convention**, not shown by the 560-triple histogram or by the Latin-square enumeration above.
- **Honest verdict:** the connection is, at most, an **alphabet coincidence** ({1..9}). There is **no evidence here** of a unique/natural bijective “layout” of doubled-area values onto Lo Shu’s 3×3 magic positions from the data computed; claiming more would be numerology. (If you want, a follow-up could test all 8 Lo Shu variants against some explicitly defined rule — none was defined/tested here.)

**Casual (บ้านง่ายๆ):** ตัวเลขพื้นที่สามเหลี่ยมคูณสองที่เจอบนตาราง 4×4 (ที่ไม่ใช่ศูนย์) คือ 1–9 พอดีเหมือนเลขใน Lo Shu เลย “พอ ๆ กันชุดตัวเลข” แต่จะเอาเลขแต่ละค่าไปวางตรงตำแหน่ง Lo Shu ยังไงให้ “เป็นธรรมชาติ” จากการนับตรงนี้ยังไม่มีหลักฐานบังคับ — ถ้าจะบอกว่าตรงกันแบบมีโครงสร้างลึกกว่านั้น ตอนนี้ยังเป็นแค่บังเอิญของชุดตัวเลขเท่านั้น

## 5) Honest verdict (summary)

- **Part 1:** 4×4 Latin squares = **576** (verified). The geometric doubled-area histogram over all 560 position triples is **{0:44,1:124,2:144,3:92,4:64,5:20,6:48,7:8,8:4,9:12}** for every square → **1 spectrum group of size 576** (no discriminative power).
- **Part 2 (apex `[[1,2,3,4],[3,4,1,2],[4,1,2,3],[2,3,4,1]]`):** geometric **Sankaku (3 cells + doubled area)** signs are **uninformative** about which Latin square it is → **cannot pin uniquely** (0 effective signs). **Futoshiki** inequality signs pin it with **4 signs** (per `tower_futoshiki.py`).
- **Part 3:** only an **alphabet match** {1..9} is shown; **no natural Lo Shu placement** of area values is demonstrated by this enumeration (no numerological claim).

## Appendix: files produced by this task

- `experiments/sankaku-2026-12-11/loshu-apex/part1_enum.py` (enumeration + spectrum grouping)
- This document: `docs/SANKAKU-LOSHU-APEX-2026-12-11.md`
