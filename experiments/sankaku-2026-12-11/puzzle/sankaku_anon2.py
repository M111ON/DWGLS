#!/usr/bin/env python3
"""Fair-size, bias-corrected bits/clue. Clue s is CHOSEN on sample A, bits MEASURED on independent sample B
(removes max-selection bias). Typical clue = random triple of H. 95% CI by bootstrap over hidden sets H."""
import itertools
import numpy as np

SEED = 20736
N = 500_000
N_HIDDEN = 60
K = 5
BOARDS = [(144, 2), (12, 4), (27, 3)]   # 144^2=12^4=20736 ; 27^3=19683 (approx, flagged)
TRI = list(itertools.combinations(range(K), 3))


def areas(P):
    out = []
    for i, j, k in TRI:
        u, v = P[:, j]-P[:, i], P[:, k]-P[:, i]
        out.append((u*u).sum(-1)*(v*v).sum(-1) - ((u*v).sum(-1))**2)
    return np.stack(out, 1)


def frac(SQ, s):
    return (SQ == s).any(axis=1).mean()


def run(n, d, rng):
    A = areas(rng.integers(0, n, (N, K, d)).astype(np.int64))
    B = areas(rng.integers(0, n, (N, K, d)).astype(np.int64))
    best, typ = [], []
    for H in rng.integers(0, n, (N_HIDDEN, K, d)).astype(np.int64):
        row = [s for s in areas(H[None])[0].tolist() if s > 0]
        if not row:
            continue
        s_best = min(set(row), key=lambda s: frac(A, s))      # choose on A
        best.append(-np.log2(max(frac(B, s_best), 1.0/N)))   # measure on B
        typ.append(-np.log2(max(frac(B, row[int(rng.integers(len(row)))]), 1.0/N)))
    def ci(x):
        x = np.array(x)
        bs = [rng.choice(x, len(x)).mean() for _ in range(2000)]
        return x.mean(), np.percentile(bs, 2.5), np.percentile(bs, 97.5)
    return ci(best), ci(typ)


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    print(f"k={K}, N={N} per sample, {N_HIDDEN} hidden sets; floor = {np.log2(N):.1f} bits")
    for n, d in BOARDS:
        b, t = run(n, d, rng)
        print(f"{n:>3}^{d} ({n**d:>6} pts)  best {b[0]:5.2f} [{b[1]:5.2f},{b[2]:5.2f}]   typical {t[0]:5.2f} [{t[1]:5.2f},{t[2]:5.2f}]")
