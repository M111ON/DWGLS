#!/usr/bin/env python3
"""Why does 27^3 beat 144^2 at equal point count? Measure the S-spectrum itself.

S = squared parallelogram area = |u|^2|v|^2 - (u.v)^2 (Gram determinant).
Clue bits = -log2 P(a random k-set has ANY triple with area S), so the board that
wins is the one whose S distribution has rarer achievable values, i.e. the one
with the larger effective support 2^H(S). This probe prints, per board: the
support cap, distinct S seen in 2M triples, H(S), and the fraction of S values
that are perfect squares (in 2D S = cross^2 always, which caps the support).
"""
import math
import numpy as np

SEED = 20736
K = 5
TRI = [(i, j) for i in range(K) for j in range(i + 1, K)]  # pairs, third point added below
TRIPLES = [(i, j, k) for i in range(K) for j in range(i + 1, K) for k in range(j + 1, K)]
BOARDS = [(144, 2), (12, 4), (27, 3), (20, 4)]  # 20736, 20736, 19683, 160000 points
N_MARG = 2_000_000        # triples for the marginal spectrum
CHUNK = 100_000


def areas(P):
    """P: (B,K,d) -> (B, n_triples) Gram areas."""
    out = []
    for i, j, k in TRIPLES:
        u, v = P[:, j] - P[:, i], P[:, k] - P[:, i]
        out.append((u * u).sum(-1) * (v * v).sum(-1) - (u * v).sum(-1) ** 2)
    return np.stack(out, 1)


def marginal(n, d, rng):
    counts = {}
    for _ in range(N_MARG // CHUNK):
        P = rng.integers(0, n, (CHUNK, 3, d)).astype(np.int64)
        u, v = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
        S = (u * u).sum(-1) * (v * v).sum(-1) - (u * v).sum(-1) ** 2
        S = S[S > 0]
        v, c = np.unique(S, return_counts=True)
        for a, b in zip(v.tolist(), c.tolist()):
            counts[a] = counts.get(a, 0) + b
    tot = sum(counts.values())
    p = np.array(list(counts.values()), dtype=np.float64) / tot
    H = float(-(p * np.log2(p)).sum())
    sq = sum(1 for s in counts if math.isqrt(s) ** 2 == s)
    return tot, len(counts), H, float(p.min()), sq / len(counts)


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    print(f"K={K}, marginal N={N_MARG} triples")
    for n, d in BOARDS:
        tot, nd, H, pmin, psq = marginal(n, d, rng)
        rng_max = (d * (n - 1) ** 2) ** 2
        cap = n * n if d == 2 else rng_max   # 2D: S = cross^2, |cross| <= n^2
        print(f"{n:>3}^{d} ({n**d:>6} pts)  range/cap={cap:>12,}  distinct S>={nd:>6}  "
              f"H(S)={H:5.2f} (2^H={2**H:>8.0f})  square frac={psq:5.1%}")
