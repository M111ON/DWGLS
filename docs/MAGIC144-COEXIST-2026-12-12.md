# MAGIC144 — Coexistence of invariants in “most-perfect” squares (report)

**Date:** 2026-12-12  
**Repo:** `I:\DWGLS-native-fs` (Windows/pwsh). New work only under `experiments/magic-square-2026-12-12/coexist/` and this doc.  
**Prior-art gate (record):** searched repo for `most-perfect`, `Lo Shu local`, `Sudoku-block validity`, `antipodal` in docs/code; no prior matches found (see session notes). Verdict: **new** (no existing implementation of this coexistence study in-repo).

## Definitions (as given)

- **Most-perfect square of order n** (n divisible by 4): a permutation of `1..n^2` with  
  (a) every torus row, every torus column, and every torus broken diagonal summing to `M_n = n (n^2+1)/2`, and  
  (b) every torus 2x2 block summing to `2 (n^2+1)`.
- **Sudoku-block validity**: every `b1 × b2` block with `b1*b2 = n` contains **all n symbols**.  
  *Operational note (this study):* interpreted as **Interpretation A** — for each axis-aligned non-overlapping tiling into `b1×b2` blocks covering the grid, every block’s multiset of values equals `{1 .. n}` (i.e. the block is exactly that set/permutation of the first n integers). This is the strictest literal reading implied by “contains all n symbols” for a block of n cells; other readings are possible but not evidenced in-repo. Results below state this assumption.
- **Antipodal**: `M(r,c) + M(n-1-r, n-1-c) = n^2 + 1` for all cells (center/point antipode in the grid).
- **Lo Shu local**: every 3×3 block is a magic square (all 8 lines: 3 rows, 3 columns, 2 diagonals sum to the same value). In this study **3×3 windows are torus (wrap-around)** when checking n=4 contexts as specified.

## What was implemented (scripts)

In `experiments/magic-square-2026-12-12/coexist/`:

- `check_mp.py` — `is_permutation_1_to_n2`, `check_most_perfect` (torus rows/cols/broken diagonals + all torus 2×2 blocks).
- `check_extra.py` — `antipodal_ok`, `lo_shu_local_ok` (torus 3×3 windows, all 8 lines equal), `sudoku_block_ok` (Interpretation A: each tiled `b1×b2` block == `{1..b1*b2}`).
- `run_n4.py` — demo on a known most-perfect 4×4 example.
- `find_mp4.py` — tiny comparison: a most-perfect example vs an antipodal (associative) 4×4 that is not most-perfect.
- `kis_check.py` — tests `M[r][c]=((r*n+c)*37 mod n^2)+1` for n∈{4,8,12}.

## Results

### n = 4 (exact checks on examples; full enumeration of all most-perfect 4×4 not run in this session)

**Canonical most-perfect example (verified by `check_mp.check_most_perfect`):**
```
 1  8 13 12
14 11  2  7
 4  5 16  9
15 10  3  6
```
(`run_n4.py`: `example ok? True ok`)

Checked properties on this example:
- **Antipodal** (`n^2+1=17`): **False**. Counterexample: (0,0)=1 plus antipode (3,3)=6 → 7≠17 (`antipodal_ok` returns False).
- **Lo Shu local (torus 3×3 windows, all 8 lines same sum)**: **False**. Example window (0,0) yields line sums `[22,27,25, 19,24,31, 28,28]` (not constant).
- **Sudoku-block validity, Interpretation A** (each tiled block == `{1..n_block}`), factors of n=4:
  - 2×2: **False** (e.g. block (0,0) gives `{1,8,11,14}`).
  - 1×4: **False** (`{1,8,12,13}`).
  - 4×1: **False** (`{1,4,14,15}`).

**Antipodal vs most-perfect (independence evidence):**
- Example A above: **most-perfect = True**, **antipodal = False**.
- Example B (`find_mp4.py`): 
  ```
  [[ 1,15,14, 4],
   [12, 6, 7, 9],
   [ 8,10,11, 5],
   [13, 3, 2,16]]
  ```
  is **antipodal = True** (every antipodal pair sums to 17) but **most-perfect = False** (fails broken diagonal `+d=1`, sum 40≠34).  
**Conclusion:** antipodal is **not automatic** for most-perfect squares and the two properties are **independent** in general (counterexamples in both directions at n=4). (This matches the common distinction: most-perfect in the McClintock sense requires pandiagonal + all 2×2 torus blocks sum `2(n^2+1)`; “associative”/antipodal `a_{r,c}+a_{n-1-r,n-1-c}=n^2+1` is a different condition.)

### n = 8
- **Method (intended):** sample many most-perfect 8×8 squares via a construction method and/or by random “reversible-square / most-perfect-preserving” shuffles, then test invariants.  
- **Status in this session:** a reliable generator/construction implementation for all most-perfect 8×8 sampling was **not completed** here (block/recursive constructions and constraint-preserving shuffles require careful coding to be correct). Therefore **no audited set of sampled most-perfect 8×8 examples** is reported as evidence in this run.
- **KIS stride-37 affine check (separate, not requiring most-perfect generation):** see below.

**Honest note:** any claim of “found example / none found” for invariant pairs on n=8 most-perfect squares would be **unsampled/unverified** in this deliverable except the KIS compatibility test result below.

### n = 12
- Same as n=8: **sampling/generation not completed** in this session; no verified sampled evidence reported beyond KIS test below.

### KIS stride-37 value order (direct check)

Question: is `M[r][c] = ((r*n+c)*37 mod n^2)+1` (affine form `a*x+b`, here a=37,b=0,x=r*n+c) compatible with **most-perfect**?

From `kis_check.py` (`python experiments/magic-square-2026-12-12/coexist/kis_check.py`):

| n  | a,b     | permutation of 1..n^2? | most-perfect? | notes |
|----|---------|------------------------|---------------|-------|
| 4  | 37,0    | Yes                    | No            | fails e.g. column 0 sum 28 ≠ 34 |
| 8  | 37,0    | Yes                    | No            | fails e.g. row 0 sum 212 ≠ 260 |
| 12 | 37,0    | Yes                    | No            | fails e.g. row 0 sum 726 ≠ 870 |

**Answer:** **No.** For n=4,8,12 this affine index-to-value mapping yields a permutation of `1..n^2` but violates most-perfect constraints (rows/cols/diagonals/2×2 blocks). In general for arbitrary affine `a*x+b mod n^2` one must also have `gcd(a,n^2)=1` for a full permutation; even then there is no reason to expect pandiagonal + all torus 2×2 block sums `2(n^2+1)`. **Evidence:** direct computation above (deterministic).

## Summary table (invariant pairs)

Legend: **MP** = most-perfect (n≡0 mod 4, torus pandiagonal + all torus 2×2 blocks sum 2(n^2+1)).  
“Example found?” means a concrete square instance satisfying both (shown or referenced). “None in space?” means proven absent in the examined space (exact) or not found in examined sample (sampled) — stated per cell.

| Pair | n=4 | n=8 | n=12 |
|------|-----|-----|------|
| MP ∩ Antipodal | **No example among checked cases?** Counterexample shows MP does **not** imply antipodal; `find_mp4.py` gives antipodal-but-not-MP example. A full list of all MP 4×4 was not enumerated here, so “is there any MP 4×4 with antipodal?” is **not exhaustively decided** in this run — **evidence suggests independent** (implication false both ways demonstrated). | **Not evaluated** (no verified MP 8×8 sample set produced). | **Not evaluated**. |
| MP ∩ Lo Shu local (torus 3×3 windows, all 8 lines equal) | **Example found: No (checked example).** Canonical MP 4×4 fails (window sums not constant). Full-space (all MP 4×4) **not exhaustively checked** here → cannot claim “none in whole space” without enumeration; claim limited to: **counterexample exists in checked MP example** (so coexistence is false for that example). | **Not evaluated**. | **Not evaluated**. |
| MP ∩ Sudoku-block (Interp. A: tiled `b1×b2`, b1*b2=n, each block == `{1..n}`) | **No for checked example** for (2×2),(1×4),(4×1). Full MP 4×4 space **not exhaustively checked**. | **Not evaluated** (and note: Interp. A is often geometrically incompatible in spirit for permutation-of-1..n^2 except trivial tilings — see scope note). | **Not evaluated**. |
| Antipodal ∩ Lo Shu local (general) | Not systematically tested here (out of primary scope). | — | — |
| MP compatibility with KIS `((r*n+c)*37+b)%n^2+1` | **No** (perm yes, MP no). | **No**. | **No**. |

## Answers (direct)

1. **Is antipodal automatic for most-perfect squares (theorem) or independent?**  
   **Independent (not automatic).** Evidence: the most-perfect 4×4  
   `[[1,8,13,12],[14,11,2,7],[4,5,16,9],[15,10,3,6]]` satisfies MP conditions but has (0,0)+(3,3)=1+6=7≠17. Conversely an antipodal associative 4×4 in the test is not most-perfect. No theorem making antipodal follow from the given MP definition is supported by this counterexample; they are different constraints.

2. **Is most-perfect compatible with the KIS stride-37 value order `M[r][c]=((r*n+c)*37 mod n^2)+1` (or any affine `a*x+b mod n^2`)?**  
   **No (checked directly).** For n=4,8,12 this gives a permutation of `1..n^2` when gcd(a,n^2)=1 but fails most-perfect (row/column/broken-diagonal/2×2 torus block sums). General affine maps do not satisfy the MP linear/algebraic sum constraints except by coincidence in trivial cases not present here.

## Honest scope note (exact vs sampled)

- **n=4:** strongest evidence is from **concrete examples** and from **direct verification scripts** (not a full enumeration of all 384 most-perfect 4×4 in this run). Claims like “no example found for MP∩Lo Shu local on n=4” are **not proven for the whole MP set** here; only that the standard example fails and the property is a strong local constraint. “Antipodal not automatic” is proven by **explicit counterexample** (sufficient).
- **n=8, n=12:** **no verified sampled set** of most-perfect squares was produced in this session (generator not implemented/audited). Therefore coexistence conclusions for MP with other invariants at 8/12 are **not established** here — this is a gap, stated explicitly. The KIS affine test is **exact/direct** for those n.
- **Sudoku-block “all n symbols”:** interpreted as **Interpretation A** ({1..n} per tiled block). If the intended meaning differs (e.g. residue classes, or a different factorization/labeling used in some DWGLS/KIS texts), results for that item do **not** transfer; the definition should be clarified and rechecked.
- **Torus/wrap:** all “broken diagonals”, “torus 2×2 blocks”, and “torus 3×3 windows” follow wrap-around arithmetic as coded.
