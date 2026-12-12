from pathlib import Path
p = Path(r'I:\DWGLS-native-fs\docs\MAGIC144-CONSTRUCT-2026-12-12.md')
extra = """

## Continuation notes (requested follow-up)

### Distinction (explicit): "most-perfect complement" vs point reflection (antipodal)
- **Most-perfect (standard definition, order n divisible by 4)** includes pandiagonal + every 2x2 torus block sum T2 = 2(n^2+1). A standard consequence is the **half-shift (row/column complement) property**: M[r][c] + M[(r + n/2) % n][c] = n^2+1 and M[r][c] + M[r][(c + n/2) % n] = n^2+1. So in the usual sense, **most-perfect implies those row/column half-shift complements**.
- **Point reflection (antipodal)** is (r,c) <-> (n-1-r, n-1-c), sum M[r][c]+M[n-1-r][n-1-c]=n^2+1 - a different central symmetry (associative-like pairing across the center point).
- **Evidence (this run):** verified n=4 most-perfect example gave antipodal sums {7,11,23,27} != 17 (all bad). Thus **point reflection does not hold** for that example and is **not implied** by most-perfect.
- **Can point reflection ever hold in a most-perfect square?** It can be an extra constraint in principle, but the n=4 example is a concrete counterexample to "most-perfect => point reflection". Finding whether any most-perfect square satisfies point reflection is possible by search/construction with that extra constraint; this run found none and the known example fails it.

### Construction attempts for n=12,36,144 (this continuation)
- Tried reversible-square/2x2-expansion planning conceptually; implemented/attempted only the earlier simple formula attempt (`construct_attempt_v1`) which failed verifier for n=12,36,144 (not permutations of 1..n^2, all checked sums/blocks failed). No verified square produced for these sizes.
- **Rule:** do not claim success without verifier passing. Next step if continued: implement a correct reversible square of order m=n/2 and a correct 2x2 most-perfect expansion, verify at n=12 first, then n=36, then n=144; save 144 CSV only after pass.
"""
p.write_text(p.read_text(encoding='utf-8') + extra, encoding='utf-8')
print('done')
