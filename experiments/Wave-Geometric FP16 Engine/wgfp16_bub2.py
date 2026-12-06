#!/usr/bin/env python3
"""WGFP16 PoC v0.9 - bottom-up binary, corrected rules. numpy only.
Rows of fixed-width nibbles. Row 0 (leaves): 0000 = absent, one-hot = selected (1 of 4).
Upper row nibble = DERIVED: bit i = (child i != 0).  Rules (no fixed position):
  active internal node: popcount in POP_INTERNAL (default 1..3)  -> never 1111, never 0000 when active
  root must be active (structure not empty).
Subdivision 1/4 -> 1/16 -> ... = adding rows; index math is shifts only (parent = idx>>2, bit = idx&3)."""
import math
from math import comb
import numpy as np

# ---------- CONFIG ----------
FAN = 4
POP_INTERNAL = (1, 2, 3)
DEPTH = 6                            # rows above the leaf row; leaf row has 4^DEPTH nibbles
D_FAULT, TRIALS = 3, 1500
rng = np.random.default_rng(0)
PC = np.array([bin(i).count("1") for i in range(16)])


def gen(depth, pops=POP_INTERNAL):
    leaves = np.zeros(FAN ** depth, np.int64)
    def build(row, idx):
        if row == 0:
            leaves[idx] = 1 << rng.integers(0, 4); return
        k = int(rng.choice(pops))
        for c in rng.choice(FAN, k, replace=False):
            build(row - 1, (idx << 2) | int(c))
    build(depth, 0)
    return leaves

def derive(leaves):                  # bottom-up activation, shifts only
    rows, cur = [leaves], leaves
    while len(cur) > 1:
        i = np.arange(len(cur)); par = np.zeros(len(cur) >> 2, np.int64)
        np.bitwise_or.at(par, i >> 2, (cur != 0).astype(np.int64) << (i & 3))
        rows.append(par); cur = par
    return rows

def valid(rows, pops=POP_INTERNAL):
    leaf_ok = np.all(np.isin(rows[0], (0, 1, 2, 4, 8)))
    up_ok = all(np.all((PC[r] == 0) | np.isin(PC[r], pops)) for r in rows[1:])
    return bool(leaf_ok and up_ok and rows[-1][0] != 0)

def A(h, pops):                      # number of valid ACTIVE subtrees of height h (big ints)
    a = 4
    for _ in range(h): a = sum(comb(FAN, k) * a ** k for k in pops)
    return a

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}"); return bool(cond)


def main():
    ok = True
    print("T1 rules + derivation")
    for pops in ((1, 2, 3), (2, 3)):
        g = all(valid(derive(gen(4, pops)), pops) for _ in range(300))
        ok &= P(f"300 random trees valid, pops={pops}", g)
    base = derive(gen(3)); bad = [r.copy() for r in base]
    bad[1][np.nonzero(bad[1])[0][0]] = 0b1111; ok &= P("detects a node with 4 active children", not valid(bad))
    bad = [r.copy() for r in base]; bad[0][np.nonzero(bad[0])[0][0]] = 0b0011; ok &= P("detects leaf not one-hot", not valid(bad))
    ok &= P("detects empty structure", not valid(derive(np.zeros(64, np.int64))))

    print("T2 capacity: bits representable by the leaf row (fixed width) vs unconstrained (5 states/slot)")
    print(f"   {'depth':>5} {'slots':>6} {'stored b':>9} {'free 5^n':>9} " + "".join(f"{str(p):>12}" for p in ((1, 2, 3), (2, 3), (3,))) + "   <- retained % of free")
    for d in range(1, 7):
        n = FAN ** d; free = n * math.log2(5)
        cells = [math.log2(A(d, p)) for p in ((1, 2, 3), (2, 3), (3,))]
        print(f"   {d:5d} {n:6d} {4*n:9d} {free:9.0f} " + "".join(f"{c:7.0f}b {c/free*100:3.0f}%" for c in cells))
    print("   (3,) = exactly 3 of 4 with FREE position of the empty child (your 'not fixed' variant)")

    print("T3 fault detection (fixed-width, D=3). derived-only = store leaf row; materialized = store all rows")
    def trial(mode, fault):
        lv = derive(gen(D_FAULT)); stored = [r.copy() for r in (lv if mode == "materialized" else lv[:1])]
        while True:
            r = int(rng.integers(len(stored))); i = int(rng.integers(len(stored[r])))
            old = stored[r][i]
            new = {"bitflip": old ^ (1 << int(rng.integers(4))), "stuck0": 0, "stuck1": 15}[fault]
            if new != old: stored[r][i] = new; break
        if mode == "derived-only": return not valid(derive(stored[0]))
        return (not valid(stored)) or any(not np.array_equal(a, b) for a, b in zip(derive(stored[0]), stored))
    print(f"   {'fault':10}" + "".join(f"{m:>16}" for m in ("derived-only", "materialized")))
    for fault in ("bitflip", "stuck0", "stuck1"):
        print(f"   {fault:10}" + "".join(f"{np.mean([trial(m, fault) for _ in range(TRIALS)])*100:15.1f}%" for m in ("derived-only", "materialized")))
    z = [np.zeros(64, np.int64)]; o = [np.full(64, 15)]
    ok &= P("whole region erased to 0000 or 1111 is always detected", (not valid(derive(z[0]))) and (not valid(derive(o[0]))))

    print(f"T4 skip-reads at depth {DEPTH} (scan of all {FAN**DEPTH} fixed-width slots vs reading only active nibbles)")
    for name, pops in (("single path (pop 1)", (1,)), ("random 1..3", (1, 2, 3)), ("max density (pop 3)", (3,))):
        rows = derive(gen(DEPTH, pops)); reads = sum(int(np.count_nonzero(r)) for r in rows)
        print(f"   {name:22} reads {reads:5d} -> saved {(1-reads/FAN**DEPTH)*100:5.1f}%")
    print("   worst case is bounded by the no-1111 rule: <= (3^(d+1)-1)/2 reads, always below 4^d slots")
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__":
    main()
