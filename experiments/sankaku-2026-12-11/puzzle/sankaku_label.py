#!/usr/bin/env python3
"""Two corrections to the anchor round.

A) In 2D the area-preserving group is the whole unimodular affine group
   (GL(2,Z) with det +/-1, so shears included), not just perm x sign.
   Measure the orbit count under both.
B) Labeled clues: "triangle P1 P2 P3 has area S" - labels and incidence are
   shown, coordinates are hidden. Count surviving ordered assignments.

Usage: python sankaku_label.py
"""
import itertools

import numpy as np

SEED = 20736
rng = np.random.default_rng(SEED)


def board(n, d):
    P = list(itertools.product(range(n), repeat=d))
    return P, np.array(P)


def gram(arr, i, j, k):
    u = arr[j] - arr[i]
    v = arr[k] - arr[i]
    return int(u @ u) * int(v @ v) - int(u @ v) ** 2


def hyp_group(d):
    for perm in itertools.permutations(range(d)):
        for sg in itertools.product((1, -1), repeat=d):
            yield perm, np.array(sg)


def canon_hyp(pts, d):
    best = None
    for perm, sg in hyp_group(d):
        t = pts[:, perm] * sg
        t = t - t.min(0)
        key = tuple(sorted(map(tuple, t.tolist())))
        if best is None or key < best:
            best = key
    return best


def uni2d(n):
    Ms = []
    for a in range(-n, n + 1):
        for b in range(-n, n + 1):
            for c in range(-n, n + 1):
                for d in range(-n, n + 1):
                    if abs(a * d - b * c) == 1:
                        Ms.append(np.array([[a, b], [c, d]]))
    return Ms


def canon_full2d(pts, Ms):
    best = None
    for M in Ms:
        t = pts @ M.T
        t = t - t.min(0)
        key = tuple(sorted(map(tuple, t.tolist())))
        if best is None or key < best:
            best = key
    return best


def partA(n=4, k=5, trials=2):
    P, arr = board(n, 2)
    subs = list(itertools.combinations(range(len(P)), k))
    sets = [frozenset(gram(arr, *t) for t in itertools.combinations(q, 3)) - {0} for q in subs]
    Ms = uni2d(n)
    print(f"A) 2D orbit count: board {n}^2 k={k}, {len(Ms)} unimodular matrices")
    for _ in range(trials):
        h = int(rng.integers(0, len(subs)))
        alive = [i for i, s in enumerate(sets) if sets[h] <= s]
        raw = len(alive)
        hyp = len({canon_hyp(arr[list(subs[i])], 2) for i in alive})
        full = len({canon_full2d(arr[list(subs[i])], Ms) for i in alive})
        print(f"   survivors={raw:6d}  orbits(hyp 8)={hyp:5d}  orbits(full GL2Z)={full:5d}")


def partB(n, d, k, trials=4):
    P, arr = board(n, d)
    idx = list(range(len(P)))
    print(f"B) labeled clues: board {n}^{d} k={k}")
    raw_sum = orb_sum = 0
    for _ in range(trials):
        H = tuple(rng.choice(len(P), size=k, replace=False))
        clues = [((a, b, c), gram(arr, H[a], H[b], H[c]))
                 for a, b, c in itertools.combinations(range(k), 3)]
        by_max = {}
        for t, s in clues:
            by_max.setdefault(max(t), []).append((t, s))
        pos = [-1] * k
        used = set()
        sols = []

        def rec(lab):
            if lab == k:
                sols.append(tuple(pos))
                return
            for p in idx:
                if p in used:
                    continue
                pos[lab] = p
                used.add(p)
                ok = all(gram(arr, pos[a], pos[b], pos[c]) == s
                         for (a, b, c), s in by_max.get(lab, ()))
                if ok:
                    rec(lab + 1)
                used.discard(p)
                pos[lab] = -1

        rec(0)
        raw_sum += len(sols)
        if d == 2:
            Ms = uni2d(n)

            def key(sol):
                t = arr[list(sol)]
                best = None
                for M in Ms:
                    u = t @ M.T
                    u = u - u.min(0)
                    kk = tuple(map(tuple, u.tolist()))
                    if best is None or kk < best:
                        best = kk
                return best
        else:
            def key(sol):
                best = None
                for perm, sg in hyp_group(d):
                    u = arr[list(sol)][:, perm] * sg
                    u = u - u.min(0)
                    kk = tuple(map(tuple, u.tolist()))
                    if best is None or kk < best:
                        best = kk
                return best
        orb_sum += len({key(s) for s in sols})
    print(f"   avg survivors={raw_sum / trials:.1f}   avg distinct shapes={orb_sum / trials:.1f}")


if __name__ == "__main__":
    partA()
    partB(4, 2, 5)
    partB(3, 3, 4)
