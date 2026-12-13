#!/usr/bin/env python3
"""Flat torus 144 x 144: the default address, and where its seam is a lie.

The decision was: keep the count 20736, drop the sphere, use a flat torus. This
checks the numbers and then tests the one thing a torus cannot avoid: the seam
is glued, so a local query near an edge reaches the opposite side. For real
directions the azimuth wrap is genuine (longitude is periodic on S^2) but the
z wrap is not (the pole does not touch its antipode).

Run: python epic_sphere_torus.py
"""
import math
import numpy as np

TAU = 2.0 * math.pi
N = 144
N_CELL = N * N


def torus_encode(v, n=N, z_wrap=True):
    """directions -> cell on the flat torus (z x azimuth)."""
    z = np.clip(v[:, 2], -1.0, 1.0)
    az = np.arctan2(v[:, 1], v[:, 0]) % TAU
    i = np.clip(((z + 1.0) * 0.5 * n).astype(int), 0, n - 1)
    j = (az / TAU * n).astype(int) % n
    if not z_wrap:
        i = np.clip(i, 0, n - 1)
    return i, j


def morton(i, j):
    i = np.asarray(i, dtype=np.int64)
    j = np.asarray(j, dtype=np.int64)
    out = np.zeros_like(i)
    for b in range(16):
        out |= ((i >> b) & 1) << (2 * b)
        out |= ((j >> b) & 1) << (2 * b + 1)
    return out


def ang(u, v):
    return np.degrees(np.arccos(np.clip(np.sum(u * v, -1), -1.0, 1.0)))


def main():
    print("=" * 78)
    print("1. flat torus 144x144: exact cell geometry (area fixed at 4pi)")
    print("=" * 78)
    side = 2.0 * math.sqrt(math.pi)
    cell = side / N
    cov = math.degrees(cell * math.sqrt(2) / 2)
    pack = math.degrees(cell / 2)
    print(f"  side {side:.6f} · cell {cell:.6f} · cells {N_CELL}")
    print(f"  covering {cov:.4f} deg (half diagonal) · packing {pack:.4f} deg "
          f"(half side) · ratio {cov / pack:.4f} = sqrt(2)")
    print("  every cell is identical: area exact, no pole, no distortion")

    print()
    print("=" * 78)
    print("2. locality on 200k real directions")
    print("=" * 78)
    from epic_sphere_ico import real_directions, mean_step
    v = real_directions()
    i, j = torus_encode(v)
    row = i * N + j
    mor = morton(i, j)
    rng = np.random.default_rng(1)
    print(f"  {'order':>16} {'mean_step_deg':>14}")
    print(f"  {'shuffled':>16} {mean_step(v, rng.permutation(len(v))):>14.3f}")
    print(f"  {'row-major':>16} {mean_step(v, np.argsort(row, kind='stable')):>14.3f}")
    print(f"  {'Morton':>16} {mean_step(v, np.argsort(mor, kind='stable')):>14.3f}")

    print()
    print("=" * 78)
    print("3. is the seam true? mean angle between points in adjacent cells")
    print("=" * 78)
    grid = {}
    for ii, jj, k in zip(i, j, range(len(v))):
        grid.setdefault((ii, jj), []).append(k)

    def pair(a, b, take=40):
        A, B = grid.get(a, [])[:take], grid.get(b, [])[:take]
        if not A or not B:
            return None
        return ang(v[A][:, None, :], v[B][None, :, :]).mean()

    for name, axis in (("i (z)", 0), ("j (azimuth)", 1)):
        inner, seam = [], []
        for c in range(N):
            nxt = (c + 1) % N
            for other in range(N):
                a = (c, other) if axis == 0 else (other, c)
                b = (nxt, other) if axis == 0 else (other, nxt)
                d = pair(a, b)
                if d is None:
                    continue
                (seam if c == N - 1 else inner).append(d)
        print(f"  {name:>12}: interior {np.mean(inner):>7.2f} deg · "
              f"seam {np.mean(seam):>7.2f} deg")
    print("  azimuth seam is genuine (longitude wraps on S^2);")
    print("  z seam is not (the pole does not touch its antipode)")


if __name__ == "__main__":
    main()
