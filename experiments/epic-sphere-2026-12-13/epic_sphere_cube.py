#!/usr/bin/env python3
"""Cube-sphere and HEALPix check: do they reach 20736, and how good is the cell?

The proposal: drop the icosahedron (its 5 comes from 5-fold symmetry) for a
cube-sphere (6 faces, no pole) or HEALPix (12*Nside^2, exact equal area).

Measured:
  1. arithmetic - which counts are reachable
  2. seam parity - can a face be 48x72 and still match its neighbour?
  3. geometry   - equiangular cube-sphere covering / packing vs the references
  4. locality   - Morton inside a face on real tensor directions

Run: python epic_sphere_cube.py
"""
import math
import numpy as np

TAU = 2.0 * math.pi
N_CELL = 20736


def cube_dir(face, u, v):
    """equiangular cube -> sphere: u, v in [-1, 1], arrays broadcast."""
    u, v = np.broadcast_arrays(np.asarray(u, float), np.asarray(v, float))
    ue = np.tan(u * math.pi / 4.0)
    ve = np.tan(v * math.pi / 4.0)
    if face == 0:
        p = (np.ones_like(ue), ue, ve)
    elif face == 1:
        p = (-np.ones_like(ue), ue, ve)
    elif face == 2:
        p = (ue, np.ones_like(ue), ve)
    elif face == 3:
        p = (ue, -np.ones_like(ue), ve)
    elif face == 4:
        p = (ue, ve, np.ones_like(ue))
    else:
        p = (ue, ve, -np.ones_like(ue))
    q = np.stack(p, axis=-1)
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def ang(u, v):
    return np.degrees(np.arccos(np.clip(np.sum(u * v, axis=-1), -1.0, 1.0)))


def cube_stats(k, nv=None):
    """covering / packing radius over all 6 faces, k x nv cells per face."""
    nv = k if nv is None else nv
    uc = -1.0 + (np.arange(k) + 0.5) * 2.0 / k
    vc = -1.0 + (np.arange(nv) + 0.5) * 2.0 / nv
    ue = -1.0 + np.arange(k + 1) * 2.0 / k
    ve = -1.0 + np.arange(nv + 1) * 2.0 / nv
    cov, pack = 0.0, math.inf
    for f in range(6):
        c = cube_dir(f, uc[:, None], vc[None, :])
        for uu in (ue[:-1], ue[1:]):
            for vv in (ve[:-1], ve[1:]):
                cov = max(cov, ang(c, cube_dir(f, uu[:, None], vv[None, :])).max())
        for uu, vv in ((uc[:, None], ve[:-1][None, :]), (uc[:, None], ve[1:][None, :]),
                       (ue[:-1][:, None], vc[None, :]), (ue[1:][:, None], vc[None, :])):
            pack = min(pack, ang(c, cube_dir(f, uu, vv)).min())
    return 6 * k * nv, cov, pack


def morton(i, j):
    """2D -> 1D bit interleave, vectorized for small ints."""
    i = np.asarray(i, dtype=np.int64)
    j = np.asarray(j, dtype=np.int64)
    out = np.zeros_like(i)
    for b in range(16):
        out |= ((i >> b) & 1) << (2 * b)
        out |= ((j >> b) & 1) << (2 * b + 1)
    return out


def cube_encode(p, k):
    """unit vectors -> face * k^2 + morton(i, j)."""
    n = len(p)
    idx = np.arange(n)
    ab = np.abs(p)
    d = np.argmax(ab, axis=1)                    # dominant axis
    dd = ab[idx, d]
    face = 2 * d + (p[idx, d] < 0)
    o1 = np.where(d == 0, 1, 0)
    o2 = np.where(d == 2, 1, 2)
    u = p[idx, o1] / dd
    v = p[idx, o2] / dd
    ue = np.clip(np.arctan(u) * 4.0 / math.pi, -1.0, 1.0)
    ve = np.clip(np.arctan(v) * 4.0 / math.pi, -1.0, 1.0)
    i = np.clip(((ue + 1.0) * 0.5 * k).astype(int), 0, k - 1)
    j = np.clip(((ve + 1.0) * 0.5 * k).astype(int), 0, k - 1)
    span = 1 << (2 * int(math.ceil(math.log2(k))))   # morton range, not k^2
    return face * span + morton(i, j)


def cube_area_ratio(k, nv=None):
    """area max/min over all cells of the equiangular cube-sphere."""
    from epic_sphere_324 import tri_areas
    nv = k if nv is None else nv
    ue = -1.0 + np.arange(k + 1) * 2.0 / k
    ve = -1.0 + np.arange(nv + 1) * 2.0 / nv
    U0, V0 = np.meshgrid(ue[:-1], ve[:-1], indexing="ij")
    U1, V1 = np.meshgrid(ue[1:], ve[1:], indexing="ij")
    Ur, V0r = np.meshgrid(ue[1:], ve[:-1], indexing="ij")
    U0r, Vr = np.meshgrid(ue[:-1], ve[1:], indexing="ij")
    A = []
    for f in range(6):
        c0 = cube_dir(f, U0, V0)
        c1 = cube_dir(f, Ur, V0r)
        c2 = cube_dir(f, U1, V1)
        c3 = cube_dir(f, U0r, Vr)
        A.append(tri_areas(np.stack([c0, c1, c2], -2).reshape(-1, 3, 3))
                 + tri_areas(np.stack([c0, c2, c3], -2).reshape(-1, 3, 3)))
    A = np.concatenate(A)
    return A.max() / A.min()


def main():
    print("=" * 78)
    print("1. arithmetic: 6k^2 and 12*Nside^2 vs 20736 = 2^8 * 3^4")
    print("=" * 78)
    print(f"  6k^2 = 20736 -> k^2 = {N_CELL // 6} = 2^7*3^3, sqrt = "
          f"{math.sqrt(N_CELL / 6):.4f} (not an integer)")
    for k in (48, 58, 59, 60, 64):
        print(f"    k={k:>3}: 6k^2 = {6 * k * k:>6} ({6 * k * k - N_CELL:+6})")
    print(f"  12*Nside^2 = 20736 -> Nside^2 = {N_CELL // 12}, Nside = "
          f"{math.sqrt(N_CELL / 12):.4f} (not an integer)")
    for ns in (32, 41, 48):
        print(f"    Nside={ns}: 12N^2 = {12 * ns * ns:>6} ({12 * ns * ns - N_CELL:+6})")

    print()
    print("=" * 78)
    print("2. seam parity: can one face be 48x72 and match its neighbours?")
    print("=" * 78)
    print("  At a cube vertex three faces meet. A p x q face contributes one")
    print("  edge of length p and one of q there, so summing over the three")
    print("  faces counts every incident edge twice:")
    print("    2(e1+e2+e3) = 3(p+q)  ->  e1+e2+e3 = 180 for p=48, q=72")
    print("  but each e is 48 or 72, so the sum can only be 144, 168, 192, 216.")
    print("  180 is impossible -> 48x72 on every face cannot be glued.")
    print("  A uniform grid is the only option, so the count is always 6k^2.")

    print()
    print("=" * 78)
    print("3. geometry: equiangular cube-sphere")
    print("=" * 78)
    print(f"  {'k':>4} {'cells':>7} {'covering':>9} {'packing':>8} {'ratio':>7}")
    for k in (32, 48, 58, 59, 64):
        n, cov, pack = cube_stats(k)
        print(f"  {k:>4} {n:>7} {cov:>9.4f} {pack:>8.4f} {cov / pack:>7.3f}")
    n, cov, pack = cube_stats(48, 72)
    print(f"  48x72 {n:>7} {cov:>9.4f} {pack:>8.4f} {cov / pack:>7.3f}  "
          f"(exact 20736, but not gluable)")
    print(f"  area max/min: k=59 {cube_area_ratio(59):.3f} · "
          f"48x72 {cube_area_ratio(48, 72):.3f} · "
          f"k=64 {cube_area_ratio(64):.3f}")
    print("  reference: ico L5 1.368 / 2.56 · latlong 144x144 6.756 / 45.9 · "
          "golden 1.005 / 1.63")

    print()
    print("=" * 78)
    print("4. locality: Morton inside a face, 200k real directions")
    print("=" * 78)
    from epic_sphere_ico import real_directions, mean_step
    v = real_directions()
    rng = np.random.default_rng(1)
    for k in (59, 64):
        a = cube_encode(v, k)
        print(f"  k={k}: {len(np.unique(a))}/{6 * k * k} cells hit · "
              f"mean step {mean_step(v, np.argsort(a, kind='stable')):.3f} deg "
              f"(shuffled {mean_step(v, rng.permutation(len(v))):.3f})")


if __name__ == "__main__":
    main()
