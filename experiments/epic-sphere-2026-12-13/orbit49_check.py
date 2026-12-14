#!/usr/bin/env python3
"""Why 49: one cube-symmetric orbit plus the centre.

The owner's construction reads 7 + 7*6 = 49 = 7^2, covering 7 axes (14
directions). The clean reason 49 appears with full cube symmetry:

  |rotation group of the cube|  = 24   -> the truncated octahedron's 24 vertices
  |full symmetry group|        = 48   -> one generic orbit is 48 points
  48 + 1 centre                = 49 = 7^2

This builds the orbit of (1,2,3) under all sign changes and permutations,
checks it, and identifies the convex hull. Also times four ways to build it, to
show the microsecond figure is Python overhead, not the geometry.

Run: python orbit49_check.py
"""
import itertools
import time
from collections import Counter

import numpy as np
from scipy.spatial import ConvexHull

PERM = np.array(list(itertools.permutations((0, 1, 2))))
SIGN = np.array(list(itertools.product((-1, 1), repeat=3)))
BASE = np.array([1.0, 2.0, 3.0])


def build_enum():
    """tuple/set enumeration (the first version)."""
    return np.array(sorted({tuple(s[i] * p[i] for i in range(3))
                            for s in itertools.product((-1, 1), repeat=3)
                            for p in itertools.permutations((1, 2, 3))}), float)


def build_vec():
    """vectorized: 8 signs x 6 permutations, no set, no tuples."""
    return (BASE[PERM][None, :, :] * SIGN[:, None, :]).reshape(-1, 3)


def rot24():
    """the 24 rotation matrices of the cube (signed permutations, det = +1)."""
    out = []
    for p in itertools.permutations((0, 1, 2)):
        for s in itertools.product((-1, 1), repeat=3):
            M = np.zeros((3, 3))
            for i in range(3):
                M[i, p[i]] = s[i]
            if np.linalg.det(M) > 0:
                out.append(M)
    return np.array(out)


def build_group():
    """angle/group form: 24 rotations of one vector, then the mirror = 48."""
    R = R24
    v = BASE / np.linalg.norm(BASE)
    a = np.einsum("nij,j->ni", R, v)
    return np.vstack([a, -a])


R24 = rot24()


def bench():
    funcs = [("enum (tuple/set)", build_enum), ("vectorized", build_vec),
             ("group action (24 rot x2)", build_group)]
    tab = build_vec()
    print(f"  {'build':>26} {'us/set':>9}  points")
    for name, f in funcs:
        f()
        t0 = time.perf_counter()
        for _ in range(2000):
            P = f()
        dt = (time.perf_counter() - t0) / 2000 * 1e6
        print(f"  {name:>26} {dt:>9.2f}  {len(P)}")
    t0 = time.perf_counter()
    for _ in range(2000):
        Q = tab.copy()
    print(f"  {'table copy':>26} {(time.perf_counter() - t0) / 2000 * 1e6:>9.2f}  {len(Q)}")
    print("  in C the same is ~48 stores (tens of ns): the us figure is the interpreter")


def main():
    S = {tuple(s[i] * p[i] for i in range(3))
         for s in itertools.product((-1, 1), repeat=3)
         for p in itertools.permutations((1, 2, 3))}
    P = np.array(sorted(S), float)

    print(f"orbit of (1,2,3) under O_h: {len(P)} points  (+ centre = {len(P) + 1} = 7^2)")
    print(f"  radius: {np.unique(np.round(np.linalg.norm(P, axis=1), 9))}")
    print(f"  antipodal pairs: {sum(1 for p in P if tuple(-p) in S) // 2}")
    d = sorted({round(float(np.linalg.norm(P[i] - P[j])), 6)
                for i in range(len(P)) for j in range(i)})
    print(f"  distinct distances: {len(d)} (min {d[0]:.6f}, max {d[-1]:.6f})")

    h = ConvexHull(P)
    planes = Counter()
    for tri in h.simplices:
        a, b, c = P[tri]
        n = np.cross(b - a, c - a)
        n /= np.linalg.norm(n)
        if n[np.argmax(np.abs(n))] < 0:
            n = -n
        planes[(tuple(np.round(n, 6)), round(float(n @ a), 6))] += 1
    per = Counter(planes.values())
    print(f"  hull: {len(h.vertices)} vertices, {len(planes)} faces "
          f"({per[2]} squares, {per[4]} hexagons, {per[6]} octagons), "
          f"{sum(planes.values())} triangles, {3 * len(h.simplices) // 2} edges")
    print("  -> truncated cuboctahedron (Archimedean, 48 vertices = |O_h|)")
    print()
    print("  7 axes from a cube corner = 3 edges + 3 face diagonals + 1 body diagonal")
    print("  all 13 axes = 3 face + 6 edge-diagonal + 4 body")
    print("  42 + 7 = 49 is arithmetic: (48 - 6) + 6 + 1. The 42-point hexagon-cube")
    print("  is NOT the orbit minus 6 points (different radius, different set).")
    print(f"  prime basis: 49 = 7^2, 42 = 2*3*7 -> neither is 2,3-smooth")
    print()
    print("  speed of the same 48 points:")
    bench()


if __name__ == "__main__":
    main()
