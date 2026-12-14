#!/usr/bin/env python3
"""Face list for the hexagon-cube: settles the 42/80/120 claim.

hexagon_cube.html only draws the skeleton, so "80 faces" was an assertion.
The 42 points all lie on one sphere, so they are in convex position and their
convex hull IS the closed triangulated surface: F = 2V - 4 = 80, E = 3V - 6 =
120, chi = 2. This builds it and measures whether the faces are equal.

Run: python hexagon_cube_mesh.py
"""
import math
from collections import Counter

import numpy as np
from scipy.spatial import ConvexHull

import hexagon_cube_check as H


def points42():
    pts = []
    for v in H.Q.values():
        pts.append(np.array(v, float))
    for a in range(3):
        for j in range(6):
            v = [.5, .5, .5]
            v[a] += H.R * math.cos(math.pi / 3 * j)
            v[(a + 1) % 3] += H.R * math.sin(math.pi / 3 * j)
            pts.append(np.array(v))
    for p in H.PV:
        for v in H.pivot_hex(p, 1.0):
            pts.append(v)
    c = np.array([.5, .5, .5])
    out = []
    for p in pts:
        if np.abs(np.linalg.norm(p - c) - H.R) < 1e-9 and \
           not any(np.linalg.norm(p - q) < 1e-9 for q in out):
            out.append(p)
    return np.array(out), c


def main():
    P, c = points42()
    S = P - c
    print(f"points on the R sphere: {len(P)}  (R = {H.R:.6f})")

    hull = ConvexHull(S)
    F = hull.simplices
    E = set()
    for (a, b, d) in F:
        for x, y in ((a, b), (b, d), (d, a)):
            E.add((min(x, y), max(x, y)))
    V = len(hull.vertices)
    print(f"hull: V {V}  E {len(E)}  F {len(F)}  chi {V - len(E) + len(F)}")
    print(f"  closed form: F = 2V-4 = {2*V-4}, E = 3V-6 = {3*V-6}  "
          f"-> match {len(F) == 2*V-4 and len(E) == 3*V-6}")

    val = Counter()
    for (a, b, d) in F:
        for x in (a, b, d):
            val[x] += 1
    print(f"  valence: {dict(Counter(val.values()))}  (sum {sum(val.values())} = 3F/2 * 2)")

    # geometry of the faces
    tri = S[F]
    area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    edge = np.concatenate([np.linalg.norm(tri[:, i] - tri[:, j], axis=1)
                          for i, j in ((0, 1), (1, 2), (2, 0))])
    print(f"  face area: min {area.min():.6f}  max {area.max():.6f}  ratio {area.max()/area.min():.3f}")
    print(f"  edge len:  min {edge.min():.6f}  max {edge.max():.6f}  ratio {edge.max()/edge.min():.3f}"
          f"  distinct {len(np.unique(np.round(edge, 9)))}")
    ideal = 4 * math.pi * H.R * H.R / len(F)
    print(f"  equal-area would be {ideal:.6f} per face; actual spread "
          f"{area.min()/ideal:.2f}x .. {area.max()/ideal:.2f}x")
    print()
    print("  conclusion: the 80-face surface exists (it is the hull), but the faces")
    print("  are NOT equal, so this is not a Platonic/Archimedean solid.")


if __name__ == "__main__":
    main()
