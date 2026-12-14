#!/usr/bin/env python3
"""Exact arithmetic in Q(sqrt2, sqrt3) vs float vs hash.

A value is (a, b, c, d) meaning a + b*sqrt2 + c*sqrt3 + d*sqrt6, with rational
a, b, c, d. The field is closed under + - * / so a rotation by 15 degrees
(cos 15 = (sqrt6+sqrt2)/4) never leaves it, and repeated rotation cannot drift.

The experiment rotates the cube's central hexagon section (6 edge midpoints,
radius sqrt2) about z by 15 degrees N times:
  - exact: the invariant |p|^2 and every pairwise dot product stay identical,
            and 24 steps return to the start exactly
  - float: the same invariants drift
  - hash:  the key is stable but the geometry is gone (no way back)

Run: python exact_q23_test.py
"""
import time
from fractions import Fraction as Fr

import numpy as np

# ---------------------------------------------------------------- the field
ZERO = (Fr(0), Fr(0), Fr(0), Fr(0))
ONE = (Fr(1), Fr(0), Fr(0), Fr(0))


def q(a=0, b=0, c=0, d=0):
    return (Fr(a), Fr(b), Fr(c), Fr(d))


def add(x, y):
    return tuple(p + q_ for p, q_ in zip(x, y))


def sub(x, y):
    return tuple(p - q_ for p, q_ in zip(x, y))


def neg(x):
    return tuple(-p for p in x)


def mul(x, y):
    a, b, c, d = x
    e, f, g, h = y
    return (a * e + 2 * b * f + 3 * c * g + 6 * d * h,
            a * f + b * e + 3 * c * h + 3 * d * g,
            a * g + c * e + 2 * b * h + 2 * d * f,
            a * h + d * e + b * g + c * f)


def conj2(x):           # sqrt2 -> -sqrt2
    a, b, c, d = x
    return (a, -b, c, -d)


def conj3(x):           # sqrt3 -> -sqrt3
    a, b, c, d = x
    return (a, b, -c, -d)


def conj6(x):           # sqrt6 -> -sqrt6  (both signs flipped)
    a, b, c, d = x
    return (a, -b, -c, d)


def norm(x):
    """product of the 4 conjugates: a rational (the d-part vanishes)"""
    n = mul(mul(mul(x, conj2(x)), conj3(x)), conj6(x))
    assert n[1] == 0 and n[2] == 0 and n[3] == 0, n
    return n[0]


def inv(x):
    n = norm(x)
    if n == 0:
        raise ZeroDivisionError
    return tuple(p / n for p in mul(mul(conj2(x), conj3(x)), conj6(x)))


def dot(a, b):
    return add(add(mul(a[0], b[0]), mul(a[1], b[1])), mul(a[2], b[2]))


def len2(p):
    return dot(p, p)


def to_float(x):
    a, b, c, d = (float(p) for p in x)
    return a + b * np.sqrt(2) + c * np.sqrt(3) + d * np.sqrt(6)


# ------------------------------------------------------- the object to rotate
def hexagon_section():
    """the 6 edge midpoints with x+y+z = 0: a regular hexagon of radius sqrt2."""
    pts = []
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            for k in (-1, 0, 1):
                if abs(i) + abs(j) + abs(k) == 2 and i + j + k == 0:
                    pts.append((q(i), q(j), q(k)))
    return sorted(pts)[:6] if len(pts) > 6 else pts


def rot_z_15():
    c = q(0, Fr(1, 4), 0, Fr(1, 4))       # cos15 = (sqrt6+sqrt2)/4
    s = q(0, Fr(-1, 4), 0, Fr(1, 4))      # sin15 = (sqrt6-sqrt2)/4
    return ((c, neg(s), q(0)), (s, c, q(0)), (q(0), q(0), q(1)))


def apply(M, p):
    return tuple(add(add(mul(M[r][0], p[0]), mul(M[r][1], p[1])),
                     mul(M[r][2], p[2])) for r in range(3))


def matmul(A, B):
    return tuple(tuple(add(add(mul(A[r][0], B[0][c]), mul(A[r][1], B[1][c])),
                         mul(A[r][2], B[2][c])) for c in range(3)) for r in range(3))


# ------------------------------------------------------------------- hashing
def fnv1a(data: bytes) -> int:
    h = 0xcbf29ce484222325
    for byte in data:
        h ^= byte
        h = (h * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    return h


def main():
    P = hexagon_section()
    M = rot_z_15()
    print(f"hexagon section: {len(P)} points")
    print(f"  |p|^2 exact = {len2(P[0])[0]} for every point: "
          f"{all(len2(p) == len2(P[0]) for p in P)}  (sqrt2^2 = 2)")

    # closure: 24 x 15 deg = 360 deg, exactly the identity
    I = ((ONE, ZERO, ZERO), (ZERO, ONE, ZERO), (ZERO, ZERO, ONE))
    Mk = I
    for _ in range(24):
        Mk = matmul(Mk, M)
    print(f"  15 deg x 24 == identity exactly: {Mk == I}")

    # drift, exact
    t0 = time.perf_counter()
    p = P[0]
    for _ in range(2400):
        p = apply(M, p)
    t_exact = time.perf_counter() - t0
    print(f"\nexact after 2400 rotations: |p|^2 = {len2(p)[0]}  "
          f"(unchanged: {len2(p) == len2(P[0])})")

    # drift, float
    Mf = np.array([[to_float(M[r][c]) for c in range(3)] for r in range(3)])
    pf = np.array([to_float(x) for x in P[0]])
    t0 = time.perf_counter()
    for _ in range(2400):
        pf = Mf @ pf
    t_float = time.perf_counter() - t0
    print(f"float after 2400 rotations: |p|^2 = {pf @ pf:.17f}  "
          f"(error {abs(pf @ pf - 2.0):.2e})")
    for n in (24, 240, 2400):
        v = np.array([to_float(x) for x in P[0]])
        for _ in range(n):
            v = Mf @ v
        print(f"   {n:>4} steps: |p|^2 = {v @ v:.17f}  err {abs(v @ v - 2):.2e}")

    # hash behaviour
    h0 = fnv1a(np.array([to_float(x) for x in P[0]], dtype=np.float64).tobytes())
    h1 = fnv1a(np.array([to_float(x) for x in apply(M, P[0])], dtype=np.float64).tobytes())
    print(f"\nhash of the float coords: {h0:016x} -> {h1:016x} after one rotation "
          f"(no continuity; the geometry is gone)")
    print(f"exact canonical tuple is itself the key and is reversible: "
          f"{tuple(str(v) for v in apply(M, P[0])[0])}")

    print(f"\ntiming per rotation: exact {1e6*t_exact/2400:.1f} us | "
          f"float {1e6*t_float/2400:.2f} us | ratio {t_exact/t_float:.0f}x")


if __name__ == "__main__":
    main()
