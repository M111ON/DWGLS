#!/usr/bin/env python3
"""Check the point set drawn by hexagon_cube.html.

Rebuilds the same construction (inner cube, outer cube, 3 axis hexagons,
4 pivot hexagons rotated by AL) and reports:
  - how many distinct points there are and at which radius
  - whether the 42/80/120 mesh count is the icosphere L1 count
  - the prime factors (does it stay in {2,3}?)

The HTML only draws the skeleton (edges and hexagon outlines): it has no face
list, so 80 faces is a claim about the intended surface, not something the page
computes. This script checks the points and the counts, not the surface.

Run: python hexagon_cube_check.py
"""
import math
from collections import Counter

import numpy as np

R = math.sqrt(3.0) / 2.0                 # circumradius of a unit cube
AL = math.acos(math.sqrt(2.0 / 3.0))     # pivot rotation at t = 1

Q = {"C": [0, 0, 0], "D": [1, 0, 0], "A": [1, 1, 0], "B": [0, 1, 0],
     "G": [0, 0, 1], "H": [1, 0, 1], "E": [1, 1, 1], "F": [0, 1, 1]}
PV = [["C", [1, 1, 0], "E"], ["D", [-1, 1, 0], "F"],
      ["A", [-1, -1, 0], "G"], ["B", [1, -1, 0], "H"]]


def nm(a):
    a = np.asarray(a, float)
    return a / np.linalg.norm(a)


def rot(v, k, t):
    v, k = np.asarray(v, float), np.asarray(k, float)
    c, s = math.cos(t), math.sin(t)
    return v * c + np.cross(k, v) * s + k * np.dot(k, v) * (1 - c)


def pivot_hex(p, t):
    P0 = np.array(Q[p[0]], float)
    u = nm(p[1])
    w = np.array([-u[1], u[0], 0.0])
    k = nm(np.cross(u, [0, 0, 1]))
    out = []
    for j in range(6):
        a = math.pi / 3 * j + math.pi
        c, s = math.cos(a), math.sin(a)
        v = np.array([R * u[d] + R * (c * u[d] + s * w[d]) for d in range(3)])
        out.append(rot(v, k, t * AL) + P0)
    return out


def main():
    pts = []
    for v in Q.values():
        pts.append(("cube", np.array(v, float)))
    for x in (-1, 1):
        for y in (-1, 1):
            for z in (-1, 1):
                pts.append(("outer", np.array([.5 + x * R, .5 + y * R, .5 + z * R])))
    for a in range(3):
        for j in range(6):
            v = [.5, .5, .5]
            v[a] += R * math.cos(math.pi / 3 * j)
            v[(a + 1) % 3] += R * math.sin(math.pi / 3 * j)
            pts.append(("axis", np.array(v)))
    for p in PV:
        for v in pivot_hex(p, 1.0):
            pts.append(("pivot", v))

    seen = []
    for grp, v in pts:
        if not any(np.linalg.norm(v - s[1]) < 1e-9 for s in seen):
            seen.append((grp, v))

    c = np.array([.5, .5, .5])
    rad = np.array([np.linalg.norm(v - c) for _, v in seen])
    groups = Counter(g for g, _ in seen)
    radii = Counter(np.round(rad, 6))

    print(f"drawn {len(pts)} points -> {len(seen)} distinct")
    print(f"  by family: {dict(groups)}")
    print(f"  by radius: {dict(radii)}   (R = {R:.6f}, outer cube = {R * math.sqrt(3):.6f})")
    n42 = int(np.sum(np.abs(rad - R) < 1e-9))
    print(f"  on the R sphere: {n42}")
    print()
    print(f"icosphere L1 counts: V {10 * 4 + 2}  F {20 * 4}  E {30 * 4}  "
          f"(chi = {(10 * 4 + 2) - 30 * 4 + 20 * 4})")
    print(f"this mesh counts:    V {n42}  F 80  E 120  (chi = {n42 - 120 + 80})")
    print()
    for n in (n42, 80, 120):
        f = []
        m = n
        for p in (2, 3):
            while m % p == 0:
                f.append(p)
                m //= p
        print(f"  {n:>3} = {'*'.join(map(str, f))}{'*' + str(m) if m > 1 else ''}"
              f"   {'2,3-smooth' if m == 1 else 'NOT 2,3-smooth'}")


if __name__ == "__main__":
    main()
