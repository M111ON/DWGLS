#!/usr/bin/env python3
"""Exact S-multiplicity on small boards: how much does LABELLING a clue buy?

A labelled clue names the 3 points; an unlabelled one only names the area. After
one clue, unlabelled survivors = m_s * (sets containing that triple) where m_s is
the number of triples with area s, so the labelled advantage per clue is log2 m.
Enumerating every triple gives m exactly (no sampling).
"""
import itertools
import numpy as np

BOARDS = [(6, 2), (6, 3), (8, 2), (8, 3)]
CHUNK = 2_000_000


def exact(n, d):
    P = np.array(list(itertools.product(range(n), repeat=d)), dtype=np.int64)
    N = len(P)
    counts = []
    for i in range(N - 2):
        u = P[i + 1:] - P[i]
        v = P[i + 1:] - P[i]
        # pairs (j,k), j<k over the tail
        idx = np.array(list(itertools.combinations(range(len(u)), 2)), dtype=np.int64)
        for c in range(0, len(idx), CHUNK):
            ii = idx[c:c + CHUNK]
            a, b = u[ii[:, 0]], v[ii[:, 1]]
            S = (a * a).sum(-1) * (b * b).sum(-1) - (a * b).sum(-1) ** 2
            counts.append(S[S > 0])
    S = np.concatenate(counts)
    v, c = np.unique(S, return_counts=True)
    p = c / len(S)
    H = float(-(p * np.log2(p)).sum())
    em = float(((c / len(S)) * c).sum())        # E[multiplicity of a random triple's area]
    sq = sum(1 for s in v if int(s) ** 0.5 == int(int(s) ** 0.5))
    return len(S), len(v), H, em, sq / len(v)


if __name__ == "__main__":
    for n, d in BOARDS:
        nt, nd, H, em, sq = exact(n, d)
        print(f"{n:>2}^{d} ({n**d:>4} pts, {nt:>10} triples)  distinct S={nd:>7}  "
              f"H(S)={H:5.2f}  E[mult]={em:6.2f}  labelled gain={np.log2(em):4.2f} bits  "
              f"square frac={sq:5.1%}")
