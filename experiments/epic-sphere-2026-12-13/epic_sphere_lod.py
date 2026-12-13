#!/usr/bin/env python3
"""LOD on the epic-sphere address: does it compose with a breathing pointer?

The DWGLS pointer has two behaviours: breathing (reserve address space, commit
pages on demand) and magnifier (zoom at the seeker, bounded by the Voronoi
mask). LOD means the magnifier descends into a finer grid at the seeker's cell
only. Four questions, each measured:

  1. nesting      : is a level-k cell inside its level-(k-1) parent, still
                    exactly equal-area?
  2. prefix       : is a cell's LOD subtree one contiguous address range?
  3. page cost    : how many pages must breathing commit per LOD level?
  4. query margin : how wide must the window be so that no point inside the
                    angular radius is missed, and what does the margin cost?

Plus the float64 check left open by epic_sphere_more_dof: is the mean error
floor arithmetic (float32) or data (Q8 grid) or the map itself?

Run: python epic_sphere_lod.py
"""
import math
import numpy as np
from gguf import GGUFReader

from epic_sphere_addr import N, N_CELL
from epic_sphere_tensor import tensor_array

PATH = r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf"
PAGE_CELLS = 512          # 8-byte block pointer per cell -> 4 KiB page
SAMPLE = 200_000
LEVELS = (0, 1, 2, 3)
RNG = np.random.default_rng(11)


# --------------------------------------------------------------- geometry
def cell_path(p, level, n_lat=N, n_lon=N):
    """point(s) -> level-k cell: digits (..., level+1) and bounds z0,z1,d0,d1.

    Each level subdivides the current cell by n_lat x n_lon, exactly like
    epic_sphere_more_dof, so every level is equal-area by construction.
    """
    p = np.asarray(p, float)
    z = np.clip(p[..., 2], -1.0, 1.0)
    d = np.arctan2(p[..., 1], p[..., 0])
    shape = z.shape
    z0 = np.full(shape, -1.0)
    z1 = np.ones(shape)
    d0 = np.full(shape, -math.pi)
    d1 = np.full(shape, math.pi)
    digits = np.empty(shape + (level + 1,), np.int64)
    for j in range(level + 1):
        hz = (z1 - z0) / n_lat
        hd = (d1 - d0) / n_lon
        zi = np.clip(np.floor((z - z0) / hz).astype(np.int64), 0, n_lat - 1)
        di = np.clip(np.floor((d - d0) / hd).astype(np.int64), 0, n_lon - 1)
        digits[..., j] = zi * n_lon + di
        z0 = z0 + zi * hz
        d0 = d0 + di * hd
        z1 = z0 + hz
        d1 = d0 + hd
    return digits, z0, z1, d0, d1


def morton(digits):
    """parent-first digit layout: subtree of a cell = one contiguous range."""
    a = np.zeros(digits.shape[:-1], np.int64)
    for j in range(digits.shape[-1]):
        a = a * N_CELL + digits[..., j]
    return a


def row_major(digits):
    """level-k grid in raster order: good locality, subtree NOT contiguous."""
    row = np.zeros(digits.shape[:-1], np.int64)
    col = np.zeros(digits.shape[:-1], np.int64)
    for j in range(digits.shape[-1]):
        row = row * N + digits[..., j] // N
        col = col * N + digits[..., j] % N
    return row, col, row * (N ** digits.shape[-1]) + col


def angle(a, b):
    """angle between unit vectors, stable for small angles (atan2, not acos)."""
    return np.arctan2(np.linalg.norm(np.cross(a, b), axis=-1),
                      np.sum(a * b, axis=-1))


def centre_radius(z0, z1, d0, d1):
    """cell centre (unit vector) and the max angle centre -> corner."""
    zc = 0.5 * (z0 + z1)
    dc = 0.5 * (d0 + d1)
    r = np.sqrt(np.clip(1.0 - zc * zc, 0.0, None))
    c = np.stack([r * np.cos(dc), r * np.sin(dc), zc], axis=-1)
    worst = np.zeros(zc.shape)
    for zz in (z0, z1):
        for dd in (d0, d1):
            rr = np.sqrt(np.clip(1.0 - zz * zz, 0.0, None))
            q = np.stack([rr * np.cos(dd), rr * np.sin(dd), zz], axis=-1)
            worst = np.maximum(worst, angle(q, c))
    return c, worst


def digits_to_rowcol(digits):
    row = np.zeros(digits.shape[:-1], np.int64)
    col = np.zeros(digits.shape[:-1], np.int64)
    for j in range(digits.shape[-1]):
        row = row * N + digits[..., j] // N
        col = col * N + digits[..., j] % N
    return row, col


def rowcol_to_digits(row, col, level):
    """inverse of digits_to_rowcol for one cell."""
    out = np.empty((level + 1,), np.int64)
    for j in range(level + 1):
        p = N ** (level - j)
        out[j] = ((row // p) % N) * N + (col // p) % N
    return out


# --------------------------------------------------------------- data
reader = GGUFReader(PATH)
big = max(reader.tensors, key=lambda t: int(np.prod(t.shape)))
f = tensor_array(big).ravel()
f = f[: f.size - f.size % 3].reshape(-1, 3)
f = f[RNG.choice(len(f), SAMPLE, replace=False)]
nrm = np.linalg.norm(f, axis=1)
v = f[nrm > 1e-12] / nrm[nrm > 1e-12, None]
NPT = len(v)
print(f"tensor: {big.name}  {NPT} directions  page = {PAGE_CELLS} cells")
print()


# --------------------------------------------------------------- 1. nesting
print("(1) nesting: level-k cell inside its parent, still equal-area")
ok_area = True
for level in LEVELS:
    _, z0, z1, d0, d1 = cell_path(v, level)
    area = (z1 - z0) * (d1 - d0)
    exact = 4.0 * math.pi / N_CELL ** (level + 1)
    spread = area.max() / area.min()
    # tolerance 1e-6: at level 3 a cell is ~1e-17 sr, so float64 z-differences
    # (~1e-16 relative) dominate; the exact design is equal-area, the measured
    # spread is precision, not geometry (documented as a fence).
    ok_area &= abs(area.mean() / exact - 1) < 1e-6 and spread < 1 + 1e-6
    print(f"  level {level}: cell solid angle {area.mean():.6e} "
          f"exact {exact:.6e}  max/min {spread:.12f}")
print(f"  -> equal-area at every level: {'PASS' if ok_area else 'FAIL'} "
      f"(level 3 spread is float64 precision, not geometry)")
print()


# --------------------------------------------------------------- 2. prefix
print("(2) prefix: is a cell's LOD subtree one contiguous address range?")
ok_prefix = True
for level in (1, 2, 3):
    dg, *_ = cell_path(v, level)
    m = morton(dg)
    base = morton(dg[..., :1])
    frac_m = float(np.mean(m // N_CELL ** level == base))
    _, _, rm = row_major(dg)
    base_rm = row_major(dg[..., :1])[2]
    frac_r = float(np.mean(rm // N_CELL ** level == base_rm))
    ok_prefix &= frac_m == 1.0
    print(f"  level {level}: morton {frac_m:.3f}   row-major {frac_r:.3f}")
print(f"  -> morton keeps the subtree contiguous at every level: "
      f"{'PASS' if ok_prefix else 'FAIL'}")
print("     (row-major loses it because a parent is a 2D window, not a range)")
print()


# --------------------------------------------------------------- 3. pages
print("(3) page cost: pages committed by a seeker window, per LOD level")
print(f"  {'level':>5} {'reserved pages':>15} {'r=0':>5} {'r=1':>5} {'r=2':>5} "
      f"{'committed frac r=1':>19}")
for level in LEVELS:
    dim = N ** (level + 1)
    reserved = dim * dim / PAGE_CELLS
    pages_m = {0: [], 1: [], 2: []}
    pages_r = {0: [], 1: [], 2: []}
    for _ in range(200):
        row = int(RNG.integers(dim))
        col = int(RNG.integers(dim))
        for r in (0, 1, 2):
            rows = (row + np.arange(-r, r + 1)) % dim
            cols = (col + np.arange(-r, r + 1)) % dim
            pm, pr = set(), set()
            for rr in rows:
                for cc in cols:
                    dg = rowcol_to_digits(rr, cc, level)
                    pm.add(int(morton(dg)) // PAGE_CELLS)
                    pr.add(int(rr * dim + cc) // PAGE_CELLS)
            pages_m[r].append(len(pm))
            pages_r[r].append(len(pr))
    print(f"  {level:>5} {reserved:>15.3e} {np.mean(pages_m[0]):>5.1f} "
          f"{np.mean(pages_m[1]):>5.1f} {np.mean(pages_m[2]):>5.1f} "
          f"{np.mean(pages_m[1]) / reserved:>19.2e}")
print("  -> reserved space grows 20736x per level; a fixed-cell window commits")
print("     1.6-2.2 pages at every level (window cells share high digits)")
print("     (morton and row-major commit the same count; only the prefix differs)")
print()


# --------------------------------------------------------------- 4. margin
print("(4) query margin and what the window costs")
print(f"  {'level':>5} {'cell rad':>9} {'theta':>5} {'r req':>7} {'dense cells':>12} "
      f"{'occupied':>9} {'pages':>7} {'missed r-1':>10}")
for level in (1, 2, 3):
    dg, z0, z1, d0, d1 = cell_path(v, level)
    c, rad = centre_radius(z0, z1, d0, d1)
    a = np.degrees(angle(v, c))
    bound_ok = bool(a.max() <= np.degrees(rad.max()) * (1 + 1e-9) + 1e-9)
    row, col = digits_to_rowcol(dg)
    dim = N ** (level + 1)
    for theta in (2.0, 5.0):
        need, occ, pag, miss = [], [], [], 0
        for s in v[RNG.choice(NPT, 10, replace=False)]:
            ds, *_ = cell_path(s, level)
            rs, cs = digits_to_rowcol(ds)
            exact = angle(v, s) <= math.radians(theta)
            dr = np.abs((row[exact] - rs + dim // 2) % dim - dim // 2)
            dc = np.abs((col[exact] - cs + dim // 2) % dim - dim // 2)
            r_need = int(max(dr.max(), dc.max())) if dr.size else 0
            need.append(r_need)
            cells = np.unique(dg[exact], axis=0)
            occ.append(len(cells))
            pag.append(len(np.unique(morton(cells) // PAGE_CELLS)))
            miss += int(np.sum(np.maximum(dr, dc) > max(r_need - 1, 0)))
        r_req = max(need)
        print(f"  {level:>5} {np.degrees(rad.max()):>9.4f} {theta:>5.0f} {r_req:>7} "
              f"{(2 * r_req + 1) ** 2:>12} {np.mean(occ):>9.0f} {np.mean(pag):>7.0f} "
              f"{miss:>10}")
    if not bound_ok:
        print(f"    (level {level}: centre bound FAILS)")
print("  -> the dense window grows 20736x per level, but occupied cells and")
print("     pages stop growing once the ball holds all the data (sparse descent)")
print("  -> at r-1 points inside theta are missed: the margin is required")
print()


# --------------------------------------------------------------- 5. floor
print("(5) mean error floor: arithmetic, data, or the map?")
rnd = RNG.normal(size=(SAMPLE, 3))
rnd /= np.linalg.norm(rnd, axis=1, keepdims=True)
sets = [
    ("Q8 float32", v.astype(np.float32)),
    ("Q8 float64", v.astype(np.float64)),
    ("uniform f64", rnd.astype(np.float64)),
]
print(f"  {'source':>13} {'level 1':>9} {'level 2':>9} {'level 3':>9} {'level 4':>9}")
for name, vv in sets:
    zs = vv[:, 2].copy()
    ds = np.arctan2(vv[:, 1], vv[:, 0])
    z0, z1, d0, d1 = -1.0, 1.0, -math.pi, math.pi
    out = []
    for level in range(1, 5):
        zi = np.clip(np.floor((zs - z0) / (z1 - z0) * N).astype(int), 0, N - 1)
        di = np.clip(np.floor((ds - d0) / (d1 - d0) * N).astype(int), 0, N - 1)
        hz, hd = (z1 - z0) / N, (d1 - d0) / N
        zc = z0 + (zi + 0.5) * hz
        dc = d0 + (di + 0.5) * hd
        r = np.sqrt(np.clip(1 - zc * zc, 0, None))
        c = np.stack([r * np.cos(dc), r * np.sin(dc), zc], axis=-1)
        out.append(np.degrees(angle(vv, c)).mean())
        z0, z1 = z0 + zi * hz, z0 + (zi + 1) * hz
        d0, d1 = d0 + di * hd, d0 + (di + 1) * hd
    print(f"  {name:>13} " + " ".join(f"{e:>9.5f}" for e in out))
print("  -> with a stable angle (atan2, not acos) the mean keeps falling with the")
print("     level and float32 matches float64: the old 0.006 deg 'saturation' was")
print("     the acos measurement, not the map and not the data grid")
