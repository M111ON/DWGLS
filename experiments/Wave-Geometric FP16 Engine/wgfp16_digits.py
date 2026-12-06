#!/usr/bin/env python3
"""WGFP16 PoC v1.2 - does 16^4 = 4^8 = 2^16 rebuild every FP16 from a few small tables? numpy only.
Views of the same 16 bits:
  HEX  : 4 digits base 16, 4 tables x 16 entries (64 entries total), assemble = OR of table[pos][digit]
  QUAD : 8 digits base 4 = a depth-8 BUB path (2 bits per level), assemble by shifts only
  BYTE : HI|LO, 2 tables x 256 (reference)
Checked on the raw bit pattern AND through float16 (-0, Inf, every NaN payload)."""
import numpy as np

ALL = np.arange(1 << 16, dtype=np.uint32)          # every 16-bit pattern


def hex_tables():
    return [np.array([d << (4 * p) for d in range(16)], np.uint32) for p in range(4)]   # 4 x 16

def hex_split(x):
    return [(x >> (4 * p)) & 15 for p in range(4)]

def hex_assemble(digs, tabs):
    out = np.zeros_like(digs[0])
    for p in range(4): out |= tabs[p][digs[p]]
    return out

def quad_split(x):                                   # level 0 = most significant (root side)
    return [(x >> (14 - 2 * l)) & 3 for l in range(8)]

def quad_assemble(digs):
    out = np.zeros_like(digs[0])
    for l in range(8): out |= digs[l] << (14 - 2 * l)
    return out

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}"); return bool(cond)


def main():
    ok = True
    f16 = ALL.astype(np.uint16).view(np.float16)
    n_nan = int(np.isnan(f16).sum()); n_inf = int(np.isinf(f16).sum())
    print(f"T0 domain: 65,536 patterns, {n_nan} NaN payloads, {n_inf} Inf, -0 = 0x{0x8000:04X}")

    print("T1 HEX: 4 tables x 16 entries")
    tabs = hex_tables(); digs = hex_split(ALL); back = hex_assemble(digs, tabs)
    ok &= P("rebuild equals original for all 65,536", np.array_equal(back, ALL))
    key = digs[0] | digs[1] << 4 | digs[2] << 8 | digs[3] << 12
    ok &= P("digit 4-tuples are unique (bijection, no gaps)", len(np.unique(key)) == 65536)
    ok &= P("table storage", sum(len(t) for t in tabs) == 64, "64 entries total")
    r = back.astype(np.uint16).view(np.float16)
    ok &= P("float16 bit-exact incl. -0 / Inf / NaN payload", np.array_equal(r.view(np.uint16), f16.view(np.uint16)))

    print("T2 QUAD: 8 digits base 4 (= BUB path depth 8, shifts only)")
    q = quad_split(ALL); qb = quad_assemble(q)
    ok &= P("rebuild equals original for all 65,536", np.array_equal(qb, ALL))
    qk = np.zeros_like(ALL)
    for l in range(8): qk = qk * 4 + q[l]
    ok &= P("paths unique and cover 0..65535", len(np.unique(qk)) == 65536 and qk.min() == 0 and qk.max() == 65535)
    ok &= P("prefix = coarse value: top-k digits give the 4^k-th cell of the range",
            all(np.array_equal(ALL >> (16 - 2 * k), np.unique(sum(q[l] << (2 * (k - 1 - l)) for l in range(k))).repeat(1 << (16 - 2 * k))) for k in (1, 2, 4)))

    print("T3 cross-check: HEX digit p equals QUAD digits (7-2p, 6-2p) paired")
    ok &= P("hex nibble = 2 consecutive quad digits", all(np.array_equal(digs[3 - p], q[2 * p] << 2 | q[2 * p + 1]) for p in range(4)))

    print("T4 storage cost of each view for one value (bits)")
    print(f"   raw 16 | HEX path 4x4=16 | QUAD path 8x2=16 | QUAD stored as one-hot nibbles 8x4=32 ({32/16:.0f}x)")
    ok &= P("one-hot form is exactly 2x the path form", 8 * 4 == 2 * 16)

    print("T5 does the base change compress? entropy of simulated FP16 weights (N(0, 0.02), 200k values)")
    w = np.random.default_rng(0).normal(0, 0.02, 200000).astype(np.float16).view(np.uint16).astype(np.uint32)
    def H(a):
        c = np.bincount(a.astype(np.int64)); p = c[c > 0] / c.sum(); return float(-(p * np.log2(p)).sum())
    joint = H(w); hexH = sum(H(d) for d in hex_split(w)); qH = sum(H(d) for d in quad_split(w))
    print(f"   joint {joint:.3f} b | sum of 4 hex digits {hexH:.3f} b | sum of 8 quad digits {qH:.3f} b (>= joint; gap = structure lost by splitting)")
    ok &= P("splitting never beats joint entropy", hexH >= joint - 1e-9 and qH >= joint - 1e-9)

    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__":
    main()
