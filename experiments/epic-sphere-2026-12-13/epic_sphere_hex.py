#!/usr/bin/env python3
"""Hexagonal (triangular) lattice on the flat torus: 20736 points, ratio 2/sqrt3.

The square torus 144x144 has covering/packing = sqrt2 = 1.414. A triangular
lattice has 2/sqrt3 = 1.155. This probe builds it on the same 20736-point torus
(area 4pi) and checks: does the count close exactly, what is the address, and
what do covering/packing/locality measure.

Lattice: points at i*e1 + j*e2, |e1| = |e2| = a, angle 60 deg.
Torus:   periods 144*e1 and 144*e2, so exactly 144*144 = 20736 points.
Address: nearest lattice point (Voronoi), index = (i mod 144)*144 + (j mod 144).

Run: python epic_sphere_hex.py
"""
import math
import numpy as np

N = 144
N_CELL = N * N
TAU = 2.0 * math.pi
AREA = 4.0 * math.pi

# same point density as the square torus: one cell of area AREA / N_CELL each
A_CELL = AREA / N_CELL
a = math.sqrt(2.0 * A_CELL / math.sqrt(3.0))       # triangular lattice spacing
e1 = a * np.array([1.0, 0.0])
e2 = a * np.array([0.5, math.sqrt(3.0) / 2.0])
M = np.stack([e1, e2], axis=1)                       # columns e1, e2
U = N * e1                                          # torus periods
V = N * e2
assert abs(np.linalg.det(np.stack([U, V]))) - AREA < 1e-9


def to_phys(ab):
    return np.asarray(ab, float) @ M.T


def hex_round(al, be):
    """nearest triangular-lattice point to axial (al, be), cube-coord rounding."""
    x, z = al, be
    y = -x - z
    rx, ry, rz = np.round(x), np.round(y), np.round(z)
    dx, dy, dz = np.abs(rx - x), np.abs(ry - y), np.abs(rz - z)
    fix_x = (dx > dy) & (dx > dz)
    fix_y = (~fix_x) & (dy > dz)
    fix_z = ~(fix_x | fix_y)
    rx = np.where(fix_x, -ry - rz, rx)
    ry = np.where(fix_y, -rx - rz, ry)
    rz = np.where(fix_z, -rx - ry, rz)
    return rx.astype(np.int64), rz.astype(np.int64)


def encode_ab(al, be):
    """axial coords -> torus address (nearest lattice point, Voronoi)."""
    i, j = hex_round(al, be)
    return (i % N) * N + (j % N)


def encode_floor(al, be):
    """address of the rhombus cell that contains the point (product grid)."""
    return (np.floor(al).astype(np.int64) % N) * N + (np.floor(be).astype(np.int64) % N)


def decode(idx):
    i = np.asarray(idx) // N
    j = np.asarray(idx) % N
    return np.stack([i, j], axis=-1)


def dist_phys(dab):
    """distance in the plane for an axial difference."""
    return np.linalg.norm(np.asarray(dab, float) @ M.T, axis=-1)


def dirs_to_ab(v):
    """S^2 directions -> torus axial coords (area-preserving z x azimuth map)."""
    z = np.clip(np.asarray(v)[:, 2], -1.0, 1.0)
    az = np.arctan2(v[:, 1], v[:, 0]) % TAU
    return np.stack([(z + 1.0) * 0.5 * N, az / TAU * N], axis=1)


def ang(u, v):
    return np.degrees(np.arccos(np.clip(np.sum(u * v, -1), -1.0, 1.0)))


def ab_to_dirs(ab):
    """inverse of dirs_to_ab: torus axial coords -> unit directions."""
    s = np.asarray(ab, float)[:, 0] / N
    t = np.asarray(ab, float)[:, 1] / N
    z = np.clip(2.0 * s - 1.0, -1.0, 1.0)
    az = t * TAU
    r = np.sqrt(np.clip(1.0 - z * z, 0.0, None))
    return np.stack([r * np.cos(az), r * np.sin(az), z], axis=1)


def main():
    c = math.sqrt(A_CELL)                    # square torus cell side
    print("=" * 78)
    print("1. arithmetic: the count closes exactly")
    print("=" * 78)
    print(f"  20736 = {N}^2 = 2^8 * 3^4, prime basis {{2,3}}: 2,3-smooth")
    print(f"  hex spacing a = {a:.6f} rad = {math.degrees(a):.4f} deg "
          f"(density fixed: cell area {A_CELL:.6e})")
    print(f"  torus periods |144 e1| = |144 e2| = {np.linalg.norm(U):.4f} rad, "
          f"angle 60 deg")
    print("  a hex lattice on a torus exists for ANY N: the periods are a")
    print("  sublattice of the lattice, i.e. a 2x2 integer matrix with det N")
    print("  (here diag(144,144), det 20736). Smoothness is not needed for")
    print("  existence - it only matters for the 144 = 12^2 refinement.")
    print("  covering = a/sqrt3 needs the shortest period > 2a/sqrt3 (here")
    print(f"  {np.linalg.norm(U):.3f} >> {2 * a / math.sqrt(3):.3f}): a short period")
    print("  would identify points closer than the lattice spacing and break")
    print("  the packing radius too.")

    print()
    print("=" * 78)
    print("2. address: nearest lattice point (Voronoi), then index mod 144")
    print("=" * 78)
    idx = np.arange(N_CELL)
    ab = decode(idx).astype(float)
    back = encode_ab(ab[:, 0], ab[:, 1])
    print(f"  decode -> encode roundtrip: {(back == idx).sum()}/{N_CELL}")
    pts = to_phys(ab)
    print(f"  distinct points: {np.unique(np.round(pts, 9), axis=0).shape[0]}")
    # 6 neighbours at exactly a
    nb = np.array([[1, 0], [-1, 0], [0, 1], [0, -1], [1, -1], [-1, 1]])
    dn = dist_phys(nb.astype(float))
    print(f"  neighbour distances: {dn.min():.6f} .. {dn.max():.6f} "
          f"(= a {a:.6f}), count {len(nb)}")

    print()
    print("=" * 78)
    print("3. covering / packing: analytic and measured (1M random points)")
    print("=" * 78)
    rng = np.random.default_rng(3)
    q = rng.random((1_000_000, 2)) * N       # axial coords uniform on the torus
    near = dist_phys(q - np.stack(hex_round(q[:, 0], q[:, 1]), axis=1))
    floor_c = np.stack([np.floor(q[:, 0]) + 0.5, np.floor(q[:, 1]) + 0.5], axis=1)
    floor_d = dist_phys(q - floor_c)
    cov_hex = a / math.sqrt(3.0)
    pack_hex = a / 2.0
    cov_sq = c * math.sqrt(2.0) / 2.0
    pack_sq = c / 2.0
    print(f"  {'chart':>22} {'covering':>9} {'packing':>9} {'ratio':>7} "
          f"{'measured max':>13}")
    print(f"  {'square 144x144':>22} {math.degrees(cov_sq):>9.4f} "
          f"{math.degrees(pack_sq):>9.4f} {cov_sq / pack_sq:>7.4f} "
          f"{math.degrees(c * math.sqrt(2) / 2):>13.4f}")
    print(f"  {'hex nearest (Voronoi)':>22} {math.degrees(cov_hex):>9.4f} "
          f"{math.degrees(pack_hex):>9.4f} {cov_hex / pack_hex:>7.4f} "
          f"{math.degrees(near.max()):>13.4f}")
    print(f"  {'hex rhombus cell (floor)':>22} "
          f"{math.degrees(a * math.sqrt(3) / 2):>9.4f} "
          f"{math.degrees(pack_hex):>9.4f} "
          f"{math.sqrt(3):>7.4f} {math.degrees(floor_d.max()):>13.4f}")
    print("  every chart has the same point density, so covering is the only")
    print("  measure that separates them. The rhombus cell is NOT the Voronoi")
    print("  cell: floor binning is worse than the square torus, nearest")
    print("  rounding is better. Hex needs nearest-point decode.")

    print()
    print("=" * 78)
    print("4. real directions: encode error and locality")
    print("=" * 78)
    from epic_sphere_ico import real_directions, mean_step
    v = real_directions()
    abv = dirs_to_ab(v)
    nev = encode_ab(abv[:, 0], abv[:, 1])
    fev = encode_floor(abv[:, 0], abv[:, 1])

    def err_to(ab_cell):
        return ang(v, ab_to_dirs(ab_cell))

    i_n, j_n = nev // N, nev % N
    # the torus index is an equivalence class: decode to the nearest
    # representative (the z seam is not genuine on S^2, so this matters)
    best = np.full(len(v), 180.0)
    for k in (-1, 0, 1):
        for m in (-1, 0, 1):
            cand = np.stack([i_n + k * N, j_n + m * N], 1).astype(float)
            best = np.minimum(best, err_to(cand))
    err_n = best
    crossed = (i_n == 0) | (i_n == N - 1)
    err_f = err_to(np.stack([np.floor(abv[:, 0]) + 0.5,
                             np.floor(abv[:, 1]) + 0.5], 1))
    i_s = np.floor(abv[:, 0])
    j_s = np.floor(abv[:, 1])
    err_s = err_to(np.stack([i_s + 0.5, j_s + 0.5], 1))
    print(f"  {'encode':>22} {'mean err deg':>12} {'max err deg':>12} "
          f"{'cells hit':>10}")
    print(f"  {'hex nearest (seam-aware)':>22} {err_n.mean():>12.4f} "
          f"{err_n.max():>12.4f} {np.unique(nev).size:>10}")
    print(f"  {'hex floor (cell centre)':>22} {err_f.mean():>12.4f} "
          f"{err_f.max():>12.4f} {np.unique(fev).size:>10}")
    print(f"  {'square floor (cell centre)':>22} {err_s.mean():>12.4f} "
          f"{err_s.max():>12.4f} {np.unique(i_s * N + j_s).size:>10}")
    print(f"  nearest encode crosses the z seam for {100 * crossed.mean():.2f}% "
          f"of directions")
    print(f"  (naive decode, no seam): mean "
          f"{ang(v, ab_to_dirs(np.stack([i_n, j_n], 1))).mean():.4f} deg, max "
          f"{ang(v, ab_to_dirs(np.stack([i_n, j_n], 1))).max():.4f} deg")
    row_n = np.argsort(i_n * N + j_n, kind="stable")
    row_f = np.argsort(fev, kind="stable")
    mor_n = np.argsort(_morton(i_n, j_n), kind="stable")

    def big_steps(order, lim=90.0):
        s = v[order]
        return int((ang(s[:-1], s[1:]) > lim).sum())

    print(f"  locality (mean step deg, steps > 90 deg): row-major nearest "
          f"{mean_step(v, row_n):.3f}/{big_steps(row_n)} · row-major floor "
          f"{mean_step(v, row_f):.3f}/{big_steps(row_f)} · Morton nearest "
          f"{mean_step(v, mor_n):.3f}/{big_steps(mor_n)}")
    print("  the z seam is still a lie for real directions (see "
          "epic_sphere_torus.py):")
    print("  the torus is a valid chart only if the consumer treats the seam as")
    print("  periodic or stays away from it. Hex nearest makes that structural:")
    print("  alpha = 0 and alpha = N are one address but opposite poles.")


def _morton(i, j):
    i = np.asarray(i, dtype=np.int64)
    j = np.asarray(j, dtype=np.int64)
    out = np.zeros_like(i)
    for b in range(16):
        out |= ((i >> b) & 1) << (2 * b)
        out |= ((j >> b) & 1) << (2 * b + 1)
    return out


if __name__ == "__main__":
    main()
