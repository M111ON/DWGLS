#!/usr/bin/env python3
"""Unit tests for the epic-sphere address map.

Every test must be able to FAIL: for each mutation we assert that at least one
test goes red. Run: python epic_sphere_test.py
"""
import math
import numpy as np

from epic_sphere_addr import N, N_CELL, TAU, encode, decode, gear_angles

IDX = np.arange(N_CELL)
RNG = np.random.default_rng(20261213)
FAILED = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        FAILED.append(name)


# ---------------------------------------------------------------- T1
def roundtrip_ok(**kw):
    p = decode(IDX)
    return bool(np.all(encode(p, **kw) == IDX))


def t1_roundtrip():
    check("T1 roundtrip all cells", roundtrip_ok())


# ---------------------------------------------------------------- T2
def t2_bijection():
    p = decode(IDX)
    uniq = len(np.unique(np.round(p, 12), axis=0))
    check("T2 decode is injective", uniq == N_CELL, f"{uniq}/{N_CELL}")


# ---------------------------------------------------------------- T3
def cell_radius_bound():
    """max angular distance from a point of a cell to its centre = cap cases."""
    worst = 0.0
    for idx in [0, N // 2, N_CELL // 2, N_CELL - 1]:          # pole rows + equator
        c = decode(idx)
        # sample the cell corners (z edge, delta edge)
        zi, di = idx // N, idx % N
        for dz in (0.0, 1.0):
            for dd in (0.0, 1.0):
                z = 1 - 2 * (zi + dz) / N
                d = (di + dd) / N * TAU - math.pi
                r = math.sqrt(max(0.0, 1 - z * z))
                q = np.array([r * math.cos(d), r * math.sin(d), z])
                worst = max(worst, math.acos(float(np.clip(c @ q, -1, 1))))
    return worst


def t3_error_bound():
    p = RNG.normal(size=(200000, 3))
    p /= np.linalg.norm(p, axis=1, keepdims=True)
    err = np.arccos(np.clip(np.sum(p * decode(encode(p)), axis=1), -1, 1))
    bound = cell_radius_bound() * 1.05
    check("T3 max addr error", err.max() <= bound,
          f"max={err.max():.4f} rad, bound={bound:.4f}")


# ---------------------------------------------------------------- T4
def t4_poles():
    top, bottom = encode(np.array([0.0, 0.0, 1.0])), encode(np.array([0.0, 0.0, -1.0]))
    ok = top // N == 0 and bottom // N == N - 1
    check("T4 poles land in end rows", ok, f"top={top}, bottom={bottom}")


# ---------------------------------------------------------------- T5
def chi2_per_df(**kw):
    p = RNG.normal(size=(1_000_000, 3))
    p /= np.linalg.norm(p, axis=1, keepdims=True)
    counts = np.bincount(encode(p, **kw), minlength=N_CELL).astype(float)
    exp = counts.mean()
    return float(((counts - exp) ** 2 / exp).sum() / (N_CELL - 1))


def t5_uniform():
    chi = chi2_per_df()
    check("T5 uniform in -> uniform out", chi < 2.0, f"chi2/df={chi:.3f}")


# ---------------------------------------------------------------- T6
def t6_discriminates():
    """the angle-uniform alternative must look clearly non-uniform."""
    p = RNG.normal(size=(1_000_000, 3))
    p /= np.linalg.norm(p, axis=1, keepdims=True)
    counts = np.bincount(encode(p, use_asin=True), minlength=N_CELL).astype(float)
    ratio = counts.max() / max(counts[counts > 0].min(), 1)
    check("T6 angle-uniform is rejected", ratio > 5.0, f"max/min={ratio:.1f}")


# ---------------------------------------------------------------- T7
def t7_gear_angles():
    p = decode(IDX)
    a, d = gear_angles(p)
    back = np.stack([np.sin(2 * a) * np.cos(d), np.sin(2 * a) * np.sin(d),
                     np.cos(2 * a)], axis=-1)
    err = np.abs(back - p).max()
    check("T7 gear(alpha,delta) rebuilds p", err < 1e-12, f"err={err:.2e}")


# ---------------------------------------------------------------- mutations
MUTATIONS = {
    "flip_z": dict(flip_z=True),
    "swap_axes": dict(swap=True),
    "n=143": dict(n=N - 1),
    "use_asin": dict(use_asin=True),
}


def t8_mutations():
    for name, kw in MUTATIONS.items():
        caught = []
        if not roundtrip_ok(**kw):
            caught.append("T1")
        if chi2_per_df(**kw) > 2.0:
            caught.append("T5")
        check(f"T8 mutation '{name}' caught", bool(caught), f"by {caught}")


def t9_corner_decode():
    """decode(center=False) puts edge cells outside the sphere -> must be caught."""
    p = decode(IDX, center=False)
    bad = int(np.sum(encode(p) != IDX))
    check("T9 off-centre decode is caught", bad > 0, f"{bad} cells mismatch")


if __name__ == "__main__":
    print(f"epic-sphere address map tests  N={N} cells={N_CELL}")
    for fn in (t1_roundtrip, t2_bijection, t3_error_bound, t4_poles,
               t5_uniform, t6_discriminates, t7_gear_angles, t8_mutations,
               t9_corner_decode):
        fn()
    print()
    print(f"{len(FAILED)} failed" if FAILED else "all tests passed")
    raise SystemExit(1 if FAILED else 0)
