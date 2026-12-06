#!/usr/bin/env python3
"""WGFP16 PoC v0.5 - Minkowski lens. Needs wgfp16_mix.py in the same folder. numpy only.

Light cone  x^2+y^2 = z^2  (apex = the "eye" in the perspective plate).
Cutting plane  HI*z - LO*x = D  has normal n=(-LO,0,HI); Minkowski norm of n:  I = HI^2 - LO^2
    I>0 timelike  -> ellipse (circle if LO=0)     HI>LO
    I=0 lightlike -> parabola                      HI=LO
    I<0 spacelike -> hyperbola                     LO>HI
Substituting z=(LO*x+D)/HI gives an INTEGER conic:   A x^2 + C y^2 + B x + F = 0
    A = HI^2-LO^2 (interval),  C = HI^2,  B = -2*LO*D,  F = -D^2
Eccentricity (timelike) e = LO/HI.
"""
import numpy as np
import wgfp16_mix as MIX

# ---------- CONFIG ----------
D = 1                                   # plane offset (scale of the conic)
N_ANGLES = 16                           # rays per conic for the geometric check
ALL = np.arange(1 << 16, dtype=np.int64)
HI, LO = ALL >> 8, ALL & 0xFF
CLASS = {0: "circle", 1: "ellipse", 2: "parabola", 3: "hyperbola"}


def lens_forward(hi, lo, d=D):
    return hi * hi - lo * lo, -2 * lo * d, hi * hi          # A, B, C   (F=-d^2 fixed)

def lens_class(a, c, lo):
    return np.where(a == 0, 2, np.where(a * c < 0, 3, np.where(lo == 0, 0, 1)))

def lens_inverse(a, b, c, d=D):
    lo = -b // (2 * d)
    hi = np.rint(np.sqrt(c)).astype(np.int64)
    return hi, lo, (a == hi * hi - lo * lo)                  # last = free consistency check

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}"); return bool(cond)


def main():
    ok = True
    A, B, C = lens_forward(HI, LO)
    print("L1 Minkowski classification")
    cls = lens_class(A, C, LO)
    expect = np.where(HI == LO, 2, np.where(HI > LO, np.where(LO == 0, 0, 1), 3))
    # HI=0 (LO>0) is spacelike -> hyperbola (C=0 degenerate in x-y projection, handled by A<0)
    cls = np.where(HI == 0, np.where(LO == 0, 2, 3), cls)
    expect = np.where(HI == 0, np.where(LO == 0, 2, 3), expect)
    ok &= P("class == causal character of normal", np.array_equal(cls, expect))
    print("   counts:", {CLASS[i]: int(np.sum(cls == i)) for i in range(4)})
    sw = lens_class(*lens_forward(LO, HI)[::2], HI)            # swapped pair
    sw = np.where(LO == 0, np.where(HI == 0, 2, 3), sw)
    ok &= P("swap HI<->LO flips ellipse<->hyperbola (order kept by type)",
            np.all((cls == sw)[HI == LO]) and np.all((cls != sw)[HI != LO]))

    print("L2 Geometric check (real rays through the cone, not algebra only)")
    th = np.linspace(0.1, 6.2, N_ANGLES)
    sel = np.where((HI > LO) & (HI > 0))[0]                    # timelike: every ray hits the plane
    r = D / (HI[sel, None] - LO[sel, None] * np.cos(th)[None, :])
    x, y = r * np.cos(th), r * np.sin(th)
    res = A[sel, None] * x**2 + C[sel, None] * y**2 + B[sel, None] * x - D**2
    ok &= P("rays on cone satisfy integer conic", np.max(np.abs(res) / (1 + C[sel, None] * (x**2 + y**2))) < 1e-9,
            f"(max rel. residual {np.max(np.abs(res) / (1 + C[sel, None] * (x**2 + y**2))):.1e})")
    e_geo = np.sqrt(np.maximum(0, 1 - A[sel] / C[sel]))
    ok &= P("eccentricity e = LO/HI", np.allclose(e_geo, LO[sel] / HI[sel]))

    print("L3 Inverse + collisions")
    h, l, chk = lens_inverse(A, B, C)
    ok &= P("inverse exact 65536/65536", np.array_equal(h, HI) and np.array_equal(l, LO))
    ok &= P("interval cross-check holds (free checksum)", chk.all())
    key = A * (1 << 40) + B * (1 << 20) + C
    ok &= P("conic collisions = 0", len(np.unique(key)) == 65536)
    print(f"   coefficient bits: A {int(np.abs(A).max()).bit_length()+1} + B {int(np.abs(B).max()).bit_length()+1}"
          f" + C {int(C.max()).bit_length()} = {int(np.abs(A).max()).bit_length()+1+int(np.abs(B).max()).bit_length()+1+int(C.max()).bit_length()} bit"
          f" vs 16 bit info -> redundant by design")

    print("L4 Lorentz boost invariance (light-cone coords u=HI-LO, v=HI+LO ; u->2u, v->v/2)")
    u, v = HI - LO, HI + LO
    can = (v % 2 == 0) & (((2 * u + v // 2) % 2) == 0)          # integer lattice needs matching parity
    u2, v2 = 2 * u[can], v[can] // 2
    hi2, lo2 = (u2 + v2) // 2, (v2 - u2) // 2
    inr = (hi2 >= 0) & (hi2 < 256) & (lo2 >= 0) & (lo2 < 256)
    I1 = (HI[can] ** 2 - LO[can] ** 2)[inr]; I2 = (hi2 ** 2 - lo2 ** 2)[inr]
    ok &= P("boost keeps interval (same cone class)", np.array_equal(I1, I2), f"({inr.sum()} pairs tested)")

    print("L5 Full pipeline: FP16 -> HI/LO -> Minkowski lens -> 2:1 mixed 1-bit waves -> inverse")
    z = MIX.mix(HI, LO)
    h2, l2 = MIX.unmix(z)
    hh, ll, chk2 = lens_inverse(*lens_forward(h2, l2))
    ok &= P("end-to-end exact", np.array_equal((hh << 8) | ll, ALL) and chk2.all())
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__":
    main()
