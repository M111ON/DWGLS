#!/usr/bin/env python3
"""Goldberg / RDH page tool: the 1/12 page around one pentagon.

A Goldberg polyhedron GP(T) has 12 pentagons + (10T-10) hexagons, V = 20T,
E = 30T, F = 10T+2, where T = m^2+mn+n^2. This builds the class-I family
(T = m^2, an ordinary 1->m^2 geodesic subdivision of the icosahedron) and takes
its dual, then walks the page: one pentagon plus the hexagon rings around it.

Why 72: every pentagon has exactly 5 neighbours, and for T > 1 those are
hexagons, so 12 * (1 + 5) = 72 pentagon+ring incidences, independent of T.

Run: python goldberg_tool.py
"""
import math
import time

import numpy as np


def icosahedron():
    t = (1 + math.sqrt(5)) / 2
    V = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0],
                  [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
                  [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], float)
    V /= np.linalg.norm(V, axis=1, keepdims=True)
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
         (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
         (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
         (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    return V, F


def geodesic(m):
    """class-I geodesic sphere: V = 10m^2+2, F = 20m^2 (vectorized dedupe)."""
    V0, F0 = icosahedron()
    cand = []
    for (a, b, c) in F0:
        A, B, C = V0[a], V0[b], V0[c]
        for i in range(m + 1):
            for j in range(m + 1 - i):
                p = (i * A + j * B + (m - i - j) * C) / m
                cand.append(p / np.linalg.norm(p))
    P = np.array(cand)
    _, first, inv = np.unique(np.round(P, 9), axis=0,
                             return_index=True, return_inverse=True)
    verts = P[first]
    faces, off = [], 0
    for (a, b, c) in F0:
        g = {}
        for i in range(m + 1):
            for j in range(m + 1 - i):
                g[(i, j)] = inv[off]
                off += 1
        for i in range(m):
            for j in range(m - i):
                faces.append((g[(i, j)], g[(i + 1, j)], g[(i, j + 1)]))
                if i + j < m - 1:
                    faces.append((g[(i + 1, j)], g[(i + 1, j + 1)], g[(i, j + 1)]))
    return verts, np.array(faces)


def structure(V, F):
    """edges, vertex adjacency and valence."""
    edges = set()
    for (a, b, c) in F:
        for x, y in ((a, b), (b, c), (c, a)):
            edges.add((min(x, y), max(x, y)))
    adj = [set() for _ in range(len(V))]
    for x, y in edges:
        adj[x].add(y)
        adj[y].add(x)
    return edges, adj


def rings(adj, start, depth):
    """BFS ring sizes from one vertex on the sphere graph."""
    seen = {start}
    out = []
    frontier = [start]
    for _ in range(depth):
        nxt = set()
        for u in frontier:
            nxt |= adj[u] - seen
        seen |= nxt
        frontier = sorted(nxt)
        out.append(len(frontier))
    return out


def main():
    print("Goldberg class-I family (T = m^2)")
    print(f"  {'m':>2} {'T':>4} {'geo V':>7} {'geo F':>7} {'gold V':>7} {'gold F':>7} "
          f"{'E':>6} {'pent':>5} {'chi':>4}  vertex rings around a pentagon")
    for m in (1, 2, 3, 4, 5, 6, 8):
        t0 = time.perf_counter()
        V, F = geodesic(m)
        edges, adj = structure(V, F)
        T = m * m
        pent = [i for i in range(len(V)) if len(adj[i]) == 5]
        rg = rings(adj, pent[0], 3)
        dt = (time.perf_counter() - t0) * 1e6
        Vg, Fg, E = len(F), len(V), len(edges)
        print(f"  {m:>2} {T:>4} {len(V):>7} {len(F):>7} {Vg:>7} {Fg:>7} "
              f"{E:>6} {len(pent):>5} {Vg - E + Fg:>4}  {rg}  ({dt:.0f} us)")
    print()
    print("  72 = 12 pentagons x (itself + 5 neighbours) = 12 x 6, for every T > 1")
    print("  ideal ring sizes around a pentagon: 5, 10, 15, ... (= 5k)")
    print("  T = 4 gives the 42-vertex / 80-face geodesic (the hexagon-cube counts)")
    print(f"  T = 16 gives V = {10 * 16 + 2} (the 162 the project uses)")


if __name__ == "__main__":
    main()
