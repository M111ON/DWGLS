# Most-perfect magic squares (construct + verify) — 2026-12-12

## Scope
- Repo: `I:\DWGLS-native-fs` (Windows, pwsh, Python + numpy not required)
- New files only (no existing files modified):
  - `experiments/magic-square-2026-12-12/construct/make_most_perfect.py`
  - `experiments/magic-square-2026-12-12/construct/most_perfect_n144.csv` (**not created** in this run because n=144 verification failed)
- Doc: this file.

## Definitions (as used by the verifier)
For order `n` (n divisible by 4), let
- `M = n * (n^2 + 1) / 2` (magic constant)
- `T2 = 2 * (n^2 + 1)` (required sum of every 2×2 block on the torus)

Most-perfect checks performed (independent verifier in `make_most_perfect.py`, separate from constructors):
1. Values are exactly `1..n^2` once each.
2. All `n` rows sum to `M`.
3. All `n` columns sum to `M`.
4. All `n` broken diagonals in each of the 2 slope families sum to `M`:
   - slope −1: diagonals `grid[(d-k) mod n][k]`, `d=0..n-1`
   - slope +1: diagonals `grid[(d+k) mod n][k]`, `d=0..n-1`
5. All `n*n` torus 2×2 blocks sum to `T2` (check every top-left `(r,c)`, `r,c in 0..n-1`, with wrap).
6. Antipodal pairs `(r,c)` with `(n-1-r, n-1-c)`: report whether all pairs sum to `n^2+1` (checked and reported; **not** assumed). This is reported as `antipodal_all_equal_to_n2plus1` plus a sample of distinct sums.

The verifier computes `M` and `T2` from `n` at runtime (not hard-coded except via formula).

## Commands (exact)
From repo root (`I:\DWGLS-native-fs`), in PowerShell (`pwsh`):

```powershell
cd I:\DWGLS-native-fs
python experiments/magic-square-2026-12-12/construct/make_most_perfect.py
```

Script location:
- `experiments/magic-square-2026-12-12/construct/make_most_perfect.py`

## Verifier receipts (from the run)

### n = 4
- Constructor: `construct_most_perfect_example_n4` (known example)
- Expected targets (for reference in output): `M = 34`, `2x2 torus sum target = 34`
- Verifier (computed): `M = 34`, `two_by_two_target = 34`
- Results:
  - `values_ok=True`, `rows_ok=True`, `cols_ok=True`, `bdiag_slope-1_ok=True`, `bdiag_slope+1_ok=True`, `blocks2x2_ok=True`
  - `Verifier ok: True`
  - Counts: `{"rows_checked":4,"rows_bad":0,"cols_checked":4,"cols_bad":0,"bdiag_slope_minus1_checked":4,"bdiag_slope_minus1_bad":0,"bdiag_slope_plus1_checked":4,"bdiag_slope_plus1_bad":0,"torus_2x2_blocks_checked":16,"torus_2x2_blocks_bad":0,"antipodal_pairs_checked":8,"antipodal_pairs_bad":8}`
  - Antipodal (`n^2+1 = 17`): `antipodal_all_equal_to_n2plus1=False` (distinct sums sample `[7, 11, 23, 27]`). **Conclusion:** for this most-perfect 4×4 example, antipodal pairs do **not** all sum to `n^2+1`; this property does **not** follow here and must be reported/checked (it is not imposed/satisfied by this example).

### n = 12
- Constructor attempted: `construct_attempt_v1`
- Expected targets (reference): `M = 12*(12^2+1)/2 = 12*(145)/2 = 870`, `2x2 torus sum target = 2*(145) = 290`
- Verifier (computed): `M=870`, `two_by_two_target=290`
- Results: `Verifier ok: False`
  - `values_ok=False` (not a permutation of 1..144; `missing_count=116`), `rows_ok=False` (12/12 bad), `cols_ok=False` (12/12 bad), both broken-diagonal families bad (12+12), all `144` torus 2×2 blocks bad.
  - Counts (key): `rows_checked=12,rows_bad=12; cols_checked=12,cols_bad=12; bdiag_slope_minus1_checked=12,bdiag_slope_minus1_bad=12; bdiag_slope_plus1_checked=12,bdiag_slope_plus1_bad=12; torus_2x2_blocks_checked=144,torus_2x2_blocks_bad=144; antipodal_pairs_checked=72,antipodal_pairs_bad=72`
  - Antipodal: `antipodal_all_equal_to_n2plus1=False` (distinct sums sample `[41, 113]`, target would be `145`).
- **Status:** construction attempt **failed verification** (reported plainly). No verified most-perfect 12×12 produced by this attempt.

### n = 36
- Constructor attempted: `construct_attempt_v1`
- Expected targets (reference): `M = 36*(36^2+1)/2 = 36*(1297)/2 = 23346`, `2x2 torus sum target = 2*(1297) = 2594`
- Verifier (computed): `M=23346`, `two_by_two_target=2594`
- Results: `Verifier ok: False`
  - `values_ok=False` (`missing_count=1264`), all row/col/broken-diagonal/2×2 torus checks bad as recorded.
  - Key counts: `rows_checked=36,rows_bad=36; cols_checked=36,cols_bad=36; bdiag_*_bad=36; torus_2x2_blocks_checked=1296,torus_2x2_blocks_bad=1296; antipodal_pairs_checked=648,antipodal_pairs_bad=648`
  - Antipodal: `antipodal_all_equal_to_n2plus1=False` (distinct sums sample `[113, 761]`, target `1297`).
- **Status:** **failed verification**. No verified most-perfect 36×36 produced by this attempt.

### n = 144
- Constructor attempted: `construct_attempt_v1`
- **Reported by verifier (outputs only, not asserted in code):**
  - `M (from verifier) = 144 * (144^2 + 1) / 2 = 144 * (20737) / 2 = 1,493,064`
  - `two_by_two_target (from verifier) = 2 * (144^2 + 1) = 41,474`
- Results: `Verifier ok: False`
  - `values_ok=False` (`missing_count=20704`), all structural checks bad: `rows_bad=144/144`, `cols_bad=144/144`, both broken-diagonal families `144/144`, `torus_2x2_blocks_bad=20736/20736`.
  - Counts: `antipodal_pairs_checked=10368, antipodal_pairs_bad=10368`, `antipodal_all_equal_to_n2plus1=False` (distinct sums sample `[437, 10805]`, target `20737`).
- **CSV:** `experiments/magic-square-2026-12-12/construct/most_perfect_n144.csv` was **not** saved because verification failed.

## Summary (plain)
- **n=4:** PASS (known example) with independent verifier receipts above. Antipodal-sum-to-`n^2+1` does **not** hold for that example (reported).
- **n=12, n=36, n=144:** attempted with `construct_attempt_v1`; **all failed verification** (not permutations of `1..n^2` and all checked sums/blocks failed). No successful construction is claimed for these sizes in this run.

## Notes on methodology (honesty)
- Constructors and verifier are implemented in the same file but as separate functions; the verifier recomputes targets from `n` and does not read “expected M/T2” from the constructor.  
- Per repo rules mindset: do not claim success without verifier passing. This document records failures plainly.


## Continuation notes (requested follow-up)

### Distinction (explicit): "most-perfect complement" vs point reflection (antipodal)
- **Most-perfect (standard definition, order n divisible by 4)** includes pandiagonal + every 2x2 torus block sum T2 = 2(n^2+1). A standard consequence is the **half-shift (row/column complement) property**: M[r][c] + M[(r + n/2) % n][c] = n^2+1 and M[r][c] + M[r][(c + n/2) % n] = n^2+1. So in the usual sense, **most-perfect implies those row/column half-shift complements**.
- **Point reflection (antipodal)** is (r,c) <-> (n-1-r, n-1-c), sum M[r][c]+M[n-1-r][n-1-c]=n^2+1 - a different central symmetry (associative-like pairing across the center point).
- **Evidence (this run):** verified n=4 most-perfect example gave antipodal sums {7,11,23,27} != 17 (all bad). Thus **point reflection does not hold** for that example and is **not implied** by most-perfect.
- **Can point reflection ever hold in a most-perfect square?** It can be an extra constraint in principle, but the n=4 example is a concrete counterexample to "most-perfect => point reflection". Finding whether any most-perfect square satisfies point reflection is possible by search/construction with that extra constraint; this run found none and the known example fails it.

### Construction attempts for n=12,36,144 (this continuation)
- Tried reversible-square/2x2-expansion planning conceptually; implemented/attempted only the earlier simple formula attempt (`construct_attempt_v1`) which failed verifier for n=12,36,144 (not permutations of 1..n^2, all checked sums/blocks failed). No verified square produced for these sizes.
- **Rule:** do not claim success without verifier passing. Next step if continued: implement a correct reversible square of order m=n/2 and a correct 2x2 most-perfect expansion, verify at n=12 first, then n=36, then n=144; save 144 CSV only after pass.
