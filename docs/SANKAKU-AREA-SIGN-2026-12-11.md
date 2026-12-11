# Sankaku area-sign vs Futoshiki <,> sign (experiments/magic-puzzle context)

Date: 2026-12-11  
Workspace: `I:\DWGLS-native-fs` (Windows, pwsh)  
New artifacts (written by this task):  
- `experiments/sankaku-2026-12-11/area-sign/run_sankaku_area.py`  
- `experiments/sankaku-2026-12-11/area-sign/analyze.py`  
Doc: this file.

## 0) Context (from repo handoff)

From `experiments/magic-puzzle/HANDOFF_2026-12-11_loshu-tower.md` and `tower_futoshiki.py`:
- Tower/Futoshiki view: footprints become small Latin squares; adjacent-value inequality signs (`<`, `>`) are Futoshiki constraints. For order 4, 576 Latin squares exist; `tower_futoshiki.py` reports 226 of 576 cannot be separated by `<,>` signs alone (and gives min/max/avg hints for order 2/3/4). This task asks: is a **Sankaku sign** (triangle area) a better constraint than Futoshiki `<,>`?

## 1) Definitions (explicit assumptions)

### 1.1 Latin square L (order n)
- n×n grid, values in `{0..n-1}`, each value appears exactly once per row and once per column.
- Enumeration is exhaustive over all Latin squares of order n (no reduction by isotopism classes in this analysis except “all Latin squares of that order”).

### 1.2 Futoshiki sign (value constraint), as in `tower_futoshiki.py`
- For adjacent (4-neighbor) cells `p=(r,c)`, `q ∈ {(r,c+1),(r+1,c)}`, require `L[p] < L[q]`.
- A “sign” is choosing which adjacent pairs get a fixed inequality direction consistent with some target L (the same combinatorial model as `tower_futoshiki.py`: mask bits over adjacent pairs).

### 1.3 Sankaku sign (positional triangle-area), per task text
- For any 3 distinct **cell positions** `p1,p2,p3` in the n×n grid of cells, let
  - `A = |(p2-p1) × (p3-p1)|` be the **doubled area** of the geometric triangle formed by those three points (integer).
- A “Sankaku sign” is a clue/constraint of the form: “these 3 positions form a triangle of doubled area A” (fix A).
- Task notes (verified in this work):
  - n=3: `C(9,3)=84` triples, `8` collinear, non-collinear give `A ∈ {1..4}`.
  - n=4: `C(16,3)=560` triples, `44` collinear, non-collinear give `A ∈ {1..9}`.

**Critical (honest):** `A` depends only on cell positions, not on the values `L[p_i]`. Therefore **positional Sankaku signs do not constrain which Latin square L is valid**. Any L satisfies any positional triple-area clue placed on the same positions. This is stated in code output and reflected in results below.

(We do **not** invent an alternative “value-mapped Sankaku” as the task’s definition; we report the positional definition as given and its consequence.)

## 2) Exact commands (reproducible)

From repo root `I:\DWGLS-native-fs` (pwsh / cmd compatible via `python`):

```bash
python experiments/sankaku-2026-12-11/area-sign/analyze.py
```

Key implementation files:
- `experiments/sankaku-2026-12-11/area-sign/run_sankaku_area.py`
- `experiments/sankaku-2026-12-11/area-sign/analyze.py`

Dependencies: Python stdlib only (`itertools`, `collections`, `math`, `time`). No numpy required for this analysis.

## 3) Results

### 3.1 Latin square enumeration (verified)

From `analyze.py` run (2026-12-11):

| n | #Latin squares found | valid | expected note |
|---|---:|---|---|
| 2 | 2 | True | expected 2 (OK) |
| 3 | 12 | True | expected 12 (OK) |
| 4 | 576 | True | expected 576 total Latin squares of order 4 (`4!·3!·4 = 576`) (OK) |

Runtime (reported): n=2 ~0.000s, n=3 ~0.000s, n=4 ~0.018s (enumeration step in that run).

### 3.2 Sankaku positional catalog (all cell-position triples)

| n | cells | triples C(n²,3) | collinear | non-collinear (A≥1) | A range (A≥1) | A distribution (A → #triples) |
|---|---:|---:|---:|---:|---|---|
| 2 | 4 | 4 | 0 | 4 | 1..1 | `{1: 4}` |
| 3 | 9 | 84 | 8 | 76 | 1..4 | `{1: 32, 2: 32, 3: 4, 4: 8}` |
| 4 | 16 | 560 | 44 | 516 | 1..9 | `{1: 124, 2: 144, 3: 92, 4: 64, 5: 20, 6: 48, 7: 8, 8: 4, 9: 12}` |

Notes:
- These match the task notes: n=3 gives 84/8 and A∈{1..4}; n=4 gives 560/44 and A∈{1..9}.

### 3.3 Futoshiki (<,>) analysis (value constraints)

Model: adjacent 4-neighbor pairs; for each Latin square T compute signature over pairs (bit = `T[a]<T[b]`), find minimal masks distinguishing T from others, then minimum hitting set over pair-indices gives “min signs needed” for that T (same method as `tower_futoshiki.py`).

| n | #squares | adjacent pairs | min signs (best / worst / avg) | cannot be separated by any set of `<,>` signs |
|---|---:|---:|---|---:|
| 2 | 2 | 4 | 1 / 1 / 1.000 | 0 / 2 |
| 3 | 12 | 12 | 2 / 2 / 2.000 | 0 / 12 |
| 4 | 576 | 24 | 4 / 6 / 4.663 | 226 / 576 |

Interpretation (n=4): 226 of 576 Latin squares share the same adjacent-`<` sign pattern as some other square(s), so **no set of Futoshiki `<,>` signs can distinguish** those tied groups (consistent with the handoff note “226 of 576 cannot be separated by <,>` alone”).

Computed times (reported): n=4 took ~2.55s in this run.

### 3.4 Sankaku positional analysis (separation power on L)

For each n, candidate positional clues = non-collinear triples = number of `(positions, A≥1)` choices available: 4 (n=2), 76 (n=3), 516 (n=4).

Because `A` is purely geometric from positions:
- **Min Sankaku-only signs needed to uniquely pin any particular L:** not applicable / impossible by positional area alone (the clue carries no information about L values).
- **#L that cannot be separated at all by positional Sankaku signs:** all of them.
  - n=2: 2 / 2
  - n=3: 12 / 12
  - n=4: 576 / 576

So positional Sankaku provides **0% separation power** over the enumerated Latin-square families.

### 3.5 Mixed?

- Positional Sankaku adds no constraints on L, so “mixed (positional Sankaku + Futoshiki)” has the **same L-separation behavior as Futoshiki alone** for the purpose of pinning L (and positional clues are irrelevant). No improvement over Futoshiki from positional Sankaku.

## 4) Which area values are most informative? (availability)

“Informativeness” here means **how many positional triple clues exist per doubled area A** (candidate pool size). This is **not** value-constraint informativeness for L (positional gives none), but is reported honestly:

- n=2: A=1 has 4 triples (only class present).
- n=3: `(A -> #triples) = {(1,32), (2,32), (3,4), (4,8)}`. Most available: A=1 and A=2 (tie, 32 each).
- n=4: `(A -> #triples) = {(1,124),(2,144),(3,92),(4,64),(5,20),(6,48),(7,8),(8,4),(9,12)}`. Most available: **A=2 (144)**, then A=1 (124), then A=3 (92).

## 5) Does the answer change between order 2/3/4?

- **Futoshiki:** yes. Difficulty/separability changes: n=2 easy (best 1, no ties), n=3 needs >=2 signs on adjacent pairs in this model and still all separable among the 12, n=4 needs 4–6 on average with **226/576** not separable by `<,>` alone.
- **Sankaku (positional):** candidate counts grow (4 → 76 → 516), but **separation power on L is 0% in all cases tested**. Therefore the key conclusion is unchanged across n=2,3,4: positional triangle-area signs do not identify/pin a Latin square L.

## 6) Honest verdict

- **Futoshiki `<,>` (value inequalities on adjacent cells)** is a real constraint on L: it can reduce ambiguity and, for small n, sometimes pin L with few signs; at n=4 it still leaves **226/576** Latin squares indistinguishable by adjacent `<,>` patterns alone (so more/different constraints are needed in general).
- **Sankaku sign as defined textually here (positional doubled area of 3 cell positions)** is **not a constraint on L**. It is a property of chosen cell triples’ geometry. Using it as a “sign on a Latin square L” gives **no filtering/separation power** (0 out of all enumerated L separable beyond trivial). Calling it “better” than Futoshiki for pinning L is **false** under this definition.
- If the intended “Sankaku sign” is a **value-based** triangle-area constraint on triples of L-values (a different definition than the positional one stated), that was **not specified** precisely enough here to test; this report does **not** claim results for an unspecified value-based variant except to note the positional definition’s numbers and consequence.

**Bottom line:** For the definitions given, **Futoshiki `<,>` is the only one of the two that constrains L**; positional Sankaku adds nothing. Any claim that positional Sankaku is “better” for identifying a Latin square is not supported by these enumerations.

## 7) Re-run sanity checklist

- `python experiments/sankaku-2026-12-11/area-sign/analyze.py` completes and prints the tables above.
- Counts verified: n=2 -> 2, n=3 -> 12, n=4 -> 576 Latin squares; Sankaku positional triples/collinearity/area ranges match task notes.