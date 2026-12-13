#!/usr/bin/env python3
"""Icosphere vs lat-long: keep only what survives a measurement.

The other session proposed (a) a unified triangle-mesh engine, (b) icosphere
instead of lat-long, (c) untwist/holonomy tracking with a fixed pi/3 correction
at the 12 valence-5 vertices. (a) and (b) are geometry we can measure; (c) makes
two claims that contradict each other (fixed defect vs area-dependent holonomy),
so we measure the holonomy directly.

Sections:
  1. arithmetic  - can an icosphere ever hit 20736?
  2. geometry    - covering radius / packing radius vs lat-long
  3. locality    - real tensor directions sorted by icosphere address
  4. holonomy    - parallel transport around a triangle vs enclosed area

Run: python epic_sphere_ico.py
"""
import math
import numpy as np

TAU = 2.0 * math.pi
N_CELL = 20736                      # 2^8 * 3^4, the locked coordinate


# ---------------------------------------------------------------- geometry ---
def icosphere(level):
    """Geodesic icosphere, level n: 20*4^n faces, 10*4^n+2 vertices."""
    t = (1.0 + math.sqrt(5.0)) / 2.0
    raw = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0),
           (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
           (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    verts = [np.array(v, float) / np.linalg.norm(v) for v in raw]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
             (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
             (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
             (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    for _ in range(level):
        cache, new = {}, []

        def mid(a, b):
            key = (a, b) if a < b else (b, a)
            if key not in cache:
                m = verts[a] + verts[b]
                verts.append(m / np.linalg.norm(m))
                cache[key] = len(verts) - 1
            return cache[key]

        for (a, b, c) in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            # children of face f are 4f..4f+3 in the next level (Morton order)
            new += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = new
    return np.array(verts), np.array(faces)


def ang(u, v):
    return np.degrees(np.arccos(np.clip(np.sum(u * v, axis=-1), -1.0, 1.0)))


def ico_stats(level):
    V, F = icosphere(level)
    T = V[F]                                            # (f, 3, 3)
    c = T.sum(1)
    c /= np.linalg.norm(c, axis=1, keepdims=True)
    cov = ang(c[:, None, :], T).max()                    # covering radius
    M = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        m = T[:, a] + T[:, b]
        M.append(m / np.linalg.norm(m, axis=1, keepdims=True))
    M = np.stack(M, 1)
    pack = ang(c[:, None, :], M).min()                   # packing radius
    return len(F), cov, pack, c


def dirs(z, d):
    z, d = np.broadcast_arrays(np.asarray(z, float), np.asarray(d, float))
    r = np.sqrt(np.clip(1.0 - z * z, 0.0, None))
    return np.stack([r * np.cos(d), r * np.sin(d), z], axis=-1)


def latlong_stats(nlat, nlon):
    ze = 1.0 - 2.0 * np.arange(nlat + 1) / nlat
    de = -math.pi + TAU * np.arange(nlon + 1) / nlon
    zc = 0.5 * (ze[:-1] + ze[1:])
    dc = 0.5 * (de[:-1] + de[1:])
    centre = dirs(zc[:, None], dc[None, :])
    cov = 0.0
    for zi in (ze[:-1], ze[1:]):
        for dj in (de[:-1], de[1:]):
            cov = max(cov, ang(centre, dirs(zi[:, None], dj[None, :])).max())
    pack = math.inf
    for zz, dd in ((zc[:, None], de[:-1][None, :]), (zc[:, None], de[1:][None, :]),
                   (ze[:-1][:, None], dc[None, :]), (ze[1:][:, None], dc[None, :])):
        pack = min(pack, ang(centre, dirs(zz, dd)).min())
    return nlat * nlon, cov, pack


# --------------------------------------------------------------- real data ---
def real_directions(sample=200_000):
    from gguf import GGUFReader
    from epic_sphere_tensor import tensor_array
    reader = GGUFReader(r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf")
    big = max(reader.tensors, key=lambda t: int(np.prod(t.shape)))
    f = tensor_array(big).ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    rng = np.random.default_rng(5)
    f = f[rng.choice(len(f), sample, replace=False)]
    nrm = np.linalg.norm(f, axis=1)
    return f[nrm > 1e-12] / nrm[nrm > 1e-12, None]


def descent(v, cents, level):
    """unit vectors -> face id at `level`, by greedy child descent (Morton)."""
    cur = np.argmax(v @ cents[0].T, axis=1)
    idx = np.arange(len(v))
    for l in range(1, level + 1):
        cand = cur[:, None] * 4 + np.arange(4)[None, :]
        dots = np.sum(v[:, None, :] * cents[l][cand], axis=-1)
        cur = cand[idx, np.argmax(dots, axis=1)]
    return cur


def mean_step(v, order):
    s = v[order]
    return ang(s[:-1], s[1:]).mean()


# ----------------------------------------------------------------- holonomy ---
def transport(p, q, t):
    """parallel transport tangent t at p to q along the great circle."""
    axis = np.cross(p, q)
    n = np.linalg.norm(axis)
    if n < 1e-12:
        return t
    axis /= n
    th = math.acos(np.clip(p @ q, -1.0, 1.0))
    return (t * math.cos(th) + np.cross(axis, t) * math.sin(th)
            + axis * (axis @ t) * (1.0 - math.cos(th)))


def sphe_angle(a, b, c):
    """interior angle at a of the spherical triangle (a, b, c)."""
    ta = b - (b @ a) * a
    tb = c - (c @ a) * a
    ta /= np.linalg.norm(ta)
    tb /= np.linalg.norm(tb)
    return math.acos(np.clip(ta @ tb, -1.0, 1.0))


def holonomy(a, b, c):
    t = b - (b @ a) * a
    t /= np.linalg.norm(t)
    t = transport(a, b, t)
    t = transport(b, c, t)
    t = transport(c, a, t)
    t -= (t @ a) * a
    ref = b - (b @ a) * a
    ref /= np.linalg.norm(ref)
    return math.degrees(math.atan2(np.cross(ref, t) @ a, ref @ t))


def triangle_area(a, b, c):
    return sphe_angle(a, b, c) + sphe_angle(b, c, a) + sphe_angle(c, a, b) - math.pi


def fib_sphere(n):
    """Vogel/Fibonacci sphere: equal-area in z, azimuth by the golden angle."""
    k = np.arange(n, dtype=float)
    z = (2.0 * k + 1.0) / n - 1.0
    th = TAU * k / ((1.0 + math.sqrt(5.0)) / 2.0)
    r = np.sqrt(np.clip(1.0 - z * z, 0.0, None))
    return np.stack([r * np.cos(th), r * np.sin(th), z], axis=-1)


def covering_radius(points, samples=300_000, seed=3, chunk=500):
    """max over random directions of the distance to the nearest point (sampled)."""
    rng = np.random.default_rng(seed)
    q = rng.normal(size=(samples, 3))
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    worst = 0.0
    for i in range(0, samples, chunk):
        block = q[i:i + chunk]
        best = (block @ points.T).max(axis=1)          # cos to nearest point
        worst = max(worst, float(np.degrees(np.arccos(np.clip(best.min(), -1, 1)))))
    return worst


def packing_radius(points, chunk=500):
    """min over points of the distance to the nearest other point (exact)."""
    n = len(points)
    best = math.inf
    for i in range(0, n, chunk):
        idx = np.arange(i, min(i + chunk, n))
        d = points[idx] @ points.T
        d[np.arange(len(idx)), idx] = -2.0
        near = np.degrees(np.arccos(np.clip(d.max(axis=1), -1.0, 1.0)))
        best = min(best, float(near.min()))
    return best


def main():
    print("=" * 78)
    print("1. arithmetic: icosphere counts vs the locked 20736 = 2^8 * 3^4")
    print("=" * 78)
    g = N_CELL
    for lev in range(0, 7):
        f = 20 * 4 ** lev
        v = 10 * 4 ** lev + 2
        print(f"  level {lev}: faces {f:>7} = 5*2^{2 * lev + 2:<2}  "
              f"vertices {v:>7}  gcd(faces,20736) = {math.gcd(f, g):>5}")
    print("  20*4^n always carries exactly one factor 5, so it never divides 20736.")
    print("  20k^2 = 20736 -> k^2 = 1036.8 (not an integer).")
    for k in (31, 32, 33):
        print(f"    k={k}: 20k^2 = {20 * k * k:>6}  ({20 * k * k - N_CELL:+6} cells, "
              f"{100 * (20 * k * k - N_CELL) / N_CELL:+.2f}%)")
    print("  20480 = 2^12 * 5  vs  20736 = 2^8 * 3^4")

    # ------------------------------------------------------------ 2 geometry
    print()
    print("=" * 78)
    print("2. geometry: covering radius (worst case) vs packing radius (best case)")
    print("=" * 78)
    print(f"  {'chart':>14} {'cells':>7} {'cov_deg':>8} {'pack_deg':>9} {'cov/pack':>9}")
    rows = []
    for lev in (4, 5, 6):
        n, cov, pack, _ = ico_stats(lev)
        rows.append((f"ico L{lev}", n, cov, pack))
    for nlat, nlon in ((144, 144), (128, 160), (72, 72)):
        n, cov, pack = latlong_stats(nlat, nlon)
        rows.append((f"latlong {nlat}x{nlon}", n, cov, pack))
    for name, n, cov, pack in rows:
        print(f"  {name:>14} {n:>7} {cov:>8.4f} {pack:>9.4f} {cov / pack:>9.3f}")
    print("  lat-long 144x144 covering radius reproduces the measured 6.756 deg max err.")

    # ------------------------------------------------------------ 3 locality
    print()
    print("=" * 78)
    print("3. locality: 200k real directions sorted by address")
    print("=" * 78)
    v = real_directions()
    cents = []
    for lev in range(6):
        _, _, _, c = ico_stats(lev)
        cents.append(c)
    fid = descent(v, cents, 5)
    rng = np.random.default_rng(1)
    shuf = rng.permutation(len(v))
    from epic_sphere_addr import encode_pair
    ll = encode_pair(v, n_lat=144, n_lon=144)
    print(f"  {len(v)} directions, icosphere level 5 hit {len(np.unique(fid))}/20480 faces")
    print(f"  {'order':>22} {'mean_step_deg':>14}")
    print(f"  {'shuffled (baseline)':>22} {mean_step(v, shuf):>14.3f}")
    print(f"  {'icosphere face (Morton)':>22} {mean_step(v, np.argsort(fid, kind='stable')):>14.3f}")
    print(f"  {'lat-long 144x144 row':>22} {mean_step(v, np.argsort(ll, kind='stable')):>14.3f}")

    # ------------------------------------------------------------ 4 holonomy
    print()
    print("=" * 78)
    print("4. holonomy: parallel transport around a triangle vs enclosed area")
    print("=" * 78)
    rng = np.random.default_rng(7)
    print(f"  {'span_deg':>9} {'holonomy_deg':>13} {'area_deg2':>11} {'area/4pi':>9}")
    for span in (0.05, 0.2, 0.5, 1.0, 1.6):
        a = np.array([1.0, 0.0, 0.0])
        u = np.array([0.0, 1.0, 0.0])
        w = np.array([0.0, 0.0, 1.0])
        th = span
        b = math.cos(th) * a + math.sin(th) * u
        th2 = span * 0.8
        c = math.cos(th2) * a + math.sin(th2) * (math.cos(1.0) * u + math.sin(1.0) * w)
        h = holonomy(a, b, c)
        ar = triangle_area(a, b, c)
        print(f"  {span:>9} {h:>13.6f} {math.degrees(ar):>11.6f} {ar / (4 * math.pi):>9.2e}")
    print("  holonomy tracks the enclosed solid angle, not a fixed pi/3 at 12 vertices.")

    # ------------------------------------------- 5 golden ratio as placement
    print()
    print("=" * 78)
    print("5. phi as PLACEMENT, not as COUNT: golden-angle sphere, exactly 20736 points")
    print("=" * 78)
    fp = fib_sphere(N_CELL)
    cov = covering_radius(fp)
    pack = packing_radius(fp) / 2.0        # nearest-neighbour distance -> radius
    step = ang(fp[:-1], fp[1:]).mean()
    zorder = np.argsort(fp[:, 2])
    step_z = ang(fp[zorder][:-1], fp[zorder][1:]).mean()
    print(f"  points {len(fp)} (exactly 20736, prime basis of the count untouched)")
    print(f"  covering radius {cov:.4f} deg (sampled) · packing {pack:.4f} deg · "
          f"ratio {cov / pack:.3f}")
    print(f"  mean step in index order {step:.4f} deg · sorted by z {step_z:.4f} deg")
    print("  compare: ico L5 covering 1.3676 / ratio 2.558 / step 1.072, "
          "latlong 144x144 covering 6.7563 / ratio 45.9 / step 0.996")


if __name__ == "__main__":
    main()
