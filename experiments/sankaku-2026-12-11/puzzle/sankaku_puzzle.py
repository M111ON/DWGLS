#!/usr/bin/env python3
"""Sankaku exploration, round 2 - the field is multi-dimensional.

Part 1: area statistics on n^d lattices, d = 2, 3, 4.
        S = squared doubled area = Gram determinant |u|^2|v|^2 - (u.v)^2
        (integer for every lattice triangle; in 2D S = (2A)^2).
Part 2: puzzle generator + solver with shared points.
        Hidden set H of k points; a clue is (triangle from H, its S).
        How many clues pin H uniquely among all k-subsets of the board?
"""
import itertools
import random
from collections import Counter

SEED = 20736


def points(n, d):
    return list(itertools.product(range(n), repeat=d))


def area_sq(a, b, c):
    u = [b[i] - a[i] for i in range(len(a))]
    v = [c[i] - a[i] for i in range(len(a))]
    uu = sum(x * x for x in u)
    vv = sum(x * x for x in v)
    uv = sum(x * y for x, y in zip(u, v))
    return uu * vv - uv * uv


def stats(n, d):
    P = points(n, d)
    cnt = Counter(area_sq(a, b, c) for a, b, c in itertools.combinations(P, 3))
    tot, deg = sum(cnt.values()), cnt.get(0, 0)
    nz = {k: v for k, v in cnt.items() if k}
    top = max(nz, key=nz.get)
    print(f"{n}^{d} ({len(P):3d} pts): triples={tot:7d} collinear={deg:5d} "
          f"distinct S>0={len(nz):4d} max bucket={nz[top]:6d} (S={top})")
    return P


def solve(P, k, clues):
    sols = []
    for Q in itertools.combinations(P, k):
        qs = set(Q)
        if all(set(t) <= qs and area_sq(*t) == s for t, s in clues):
            sols.append(Q)
    return sols


def make_puzzle(P, k, rng):
    H = tuple(rng.sample(P, k))
    triples = list(itertools.combinations(H, 3))
    rng.shuffle(triples)
    clues, used = [], set()
    sols = solve(P, k, clues)
    before_last = len(sols)
    while len(sols) > 1:
        best = None
        for t in triples:
            if t in used:
                continue
            s = area_sq(*t)
            cand = solve(P, k, clues + [(t, s)])
            if best is None or len(cand) < best[0]:
                best = (len(cand), t, s)
                if len(cand) == 1:
                    break
        if best is None or best[0] >= len(sols):
            break
        before_last = len(sols)
        clues.append((best[1], best[2]))
        used.add(best[1])
        sols = solve(P, k, clues)
    return len(clues), len(sols), before_last


def main():
    rng = random.Random(SEED)
    print("== Part 1: area alphabet vs dimension ==")
    boards = {}
    for n, d in ((4, 2), (5, 2), (3, 3), (4, 3), (3, 4)):
        boards[(n, d)] = stats(n, d)

    print("\n== Part 2: puzzle - clues needed to pin a hidden k-point set ==")
    print("board      k | runs | clues used (avg) | unique | solutions left at clues-1")
    for (n, d), k, runs in (((4, 2), 5, 5), ((4, 2), 6, 3), ((5, 2), 5, 3),
                           ((3, 3), 4, 5), ((3, 3), 5, 3)):
        P = boards[(n, d)]
        res = [make_puzzle(P, k, rng) for _ in range(runs)]
        avg = sum(r[0] for r in res) / len(res)
        uniq = sum(1 for r in res if r[1] == 1)
        left = sum(r[2] for r in res) / len(res)
        print(f"{n}^{d:<2d}       {k} | {runs:4d} | {avg:5.1f}            | {uniq}/{runs}   | {left:.1f} avg")


if __name__ == "__main__":
    main()
