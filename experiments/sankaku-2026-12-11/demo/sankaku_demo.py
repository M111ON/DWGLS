#!/usr/bin/env python3
"""Sankaku demo - 2D concept only, text output.

A hidden set of k points on an n x n board. Each clue is a triangle drawn on
the board with its exact area. The solver keeps every k-point set that contains
each clue triangle and matches its area, and the demo shows how fast that
shrinks.

Usage: python sankaku_demo.py [--n 4] [--k 5] [--seed 7] [--reveal]
"""
import argparse
import itertools
import random


def area2(a, b, c):
    """Doubled area (integer) - the cross product."""
    return abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]))


def solve(P, k, clues):
    return [Q for Q in itertools.combinations(P, k)
            if all(set(t) <= set(Q) and area2(*t) == s for t, s in clues)]


def build(n, k, seed):
    rng = random.Random(seed)
    P = [(x, y) for y in range(n) for x in range(n)]
    H = tuple(rng.sample(P, k))
    tri = list(itertools.combinations(H, 3))
    rng.shuffle(tri)
    clues, used = [], set()
    sols = solve(P, k, clues)
    trace = [(0, len(sols))]
    while len(sols) > 1:
        best = None
        for t in tri:
            if t in used:
                continue
            s = area2(*t)
            cand = solve(P, k, clues + [(t, s)])
            if best is None or len(cand) < best[0]:
                best = (len(cand), t, s)
        if best is None or best[0] >= len(sols):
            break
        clues.append((best[1], best[2]))
        used.add(best[1])
        sols = solve(P, k, clues)
        trace.append((len(clues), len(sols)))
    return P, H, clues, trace, sols


def show(n, H, clues, reveal):
    marks = {}
    for i, (t, _) in enumerate(clues):
        for p in t:
            marks.setdefault(p, chr(ord("A") + i))
    for y in reversed(range(n)):
        row = []
        for x in range(n):
            p = (x, y)
            row.append(marks.get(p) or ("o" if reveal and p in H else "."))
        print(f"  {y}  " + " ".join(row))
    print("     " + " ".join(str(x) for x in range(n)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--reveal", action="store_true", help="show the hidden points at the end")
    a = ap.parse_args()

    P, H, clues, trace, sols = build(a.n, a.k, a.seed)
    print(f"Board {a.n}x{a.n}, hidden {a.k} points (seed {a.seed})\n")
    for i, (t, s) in enumerate(clues, 1):
        print(f"  Clue {chr(ord('A') + i - 1)}: triangle {t}  area = {s / 2:g}")
    print()
    show(a.n, H, clues, reveal=False)
    print("\nSolver trace (clues -> candidate k-point sets):")
    for c, left in trace:
        print(f"  {c} clue{'s' if c != 1 else ''}: {left:6d}")
    ok = len(sols) == 1 and set(sols[0]) == set(H)
    print(f"\nUnique solution found: {len(sols) == 1}; matches the hidden set: {ok}")
    if a.reveal:
        print()
        show(a.n, H, clues, reveal=True)


if __name__ == "__main__":
    main()
