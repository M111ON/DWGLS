#!/usr/bin/env python3
"""144^2 round, merged with the Claude thread.

1. Exact: every doubled area 1..20449 is achievable on 144^2 (constructive).
2. Monte Carlo for the anonymous clue with the split-sample fix (choose the
   best clue on half the sample, score it on the other half) so the reported
   bits are not selected on their own noise, 144^2 vs 12^4 (equal 20736 pts).

Usage: python sankaku_144.py
"""
import itertools

import numpy as np

SEED = 20736
K = 5
N_SAMPLES = 400_000
N_HIDDEN = 40
TRI = list(itertools.combinations(range(K), 3))


def gram(P, i, j, k):
    u = P[:, j] - P[:, i]
    v = P[:, k] - P[:, i]
    uu = (u * u).sum(-1)
    vv = (v * v).sum(-1)
    uv = (u * v).sum(-1)
    return uu * vv - uv * uv


def tri_areas(P):
    return np.stack([gram(P, *t) for t in TRI], axis=1)


def achievable_144():
    """d = 143k - r = det [[143, r], [1, k]] with 0 <= r <= 142 covers 1..143^2."""
    bad = []
    for d in range(1, 143 * 143 + 1):
        k = (d + 142) // 143
        r = 143 * k - d
        if not (0 <= r <= 142 and k <= 143 and 143 * k - r == d):
            bad.append(d)
    return len(bad)


def mc(n, d, rng):
    Q = rng.integers(0, n, size=(N_SAMPLES, K, d)).astype(np.int64)
    SQ = tri_areas(Q)
    H = rng.integers(0, n, size=(N_HIDDEN, K, d)).astype(np.int64)
    SH = tri_areas(H)
    half = N_SAMPLES // 2
    best_b, typ_b = [], []
    for row in SH:
        svals = sorted(set(row.tolist()) - {0})
        fA = np.array([(SQ[:half] == s).any(axis=1).mean() for s in svals])
        fB = np.array([(SQ[half:] == s).any(axis=1).mean() for s in svals])
        ok = fA > 0
        if not ok.any():
            continue
        i = np.argmax(-np.log2(np.maximum(fA, 1 / half)))
        fb = max(fB[i], 1 / half)
        best_b.append(-np.log2(fb))
        typ_b.append(-np.log2(np.maximum(fB[ok], 1 / half)).mean())
    return np.mean(best_b), np.std(best_b), np.mean(typ_b), np.std(typ_b)


def main():
    print(f"144^2 exact: values with no construction = {achievable_144()} of 20449 "
          f"(so all doubled areas 1..20449 are achievable)")
    rng = np.random.default_rng(SEED)
    print("board    pts   best-clue bits (held-out)   typical-clue bits (held-out)")
    for n, d in ((144, 2), (12, 4)):
        b, bs, t, ts = mc(n, d, rng)
        print(f"{n}^{d:<2d} {n ** d:>8d}   {b:5.1f} +/- {bs:4.1f}             {t:5.1f} +/- {ts:4.1f}")


if __name__ == "__main__":
    main()
