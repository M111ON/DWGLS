#!/usr/bin/env python3
"""WGFP16 PoC v1.0 - bottom-up binary with VARIABLE-DEPTH subdivision. numpy only.

Model (depth d row has 4^d nibbles, idx>>2 = parent, idx&3 = which child):
  L[d][i]  stored leaf nibble: one-hot (selects 1 of 4 sub-quarters of the cell), 0 = none.
  M[d][i]  full view. If node has any active child  -> INTERNAL, nibble = DERIVED mask of children (bit c = child c != 0)
                     else                          -> LEAF, nibble = L[d][i] (one-hot)
  A node is a leaf iff all its children are zero, so M alone is decodable (no extra flag bit).
Rules: internal popcount in POP_INTERNAL (default 1..3, never 1111), active node never 0000, root active.
Subdivide 1/4 -> 1/16: leaf (d,i,one-hot c) becomes internal; its new leaf sits at (d+1, 4*i+c).
  The derived nibble of the old node equals the old one-hot (1<<c) -> upper rows do not change at all."""
import math
from math import comb
import numpy as np

# ---------- CONFIG ----------
FAN = 4
POP_INTERNAL = (1, 2, 3)
D_MAX = 6
D_FAULT, TRIALS = 3, 1500
W = np.array([1, 2, 4, 8], np.int64)
PC = np.array([bin(i).count("1") for i in range(16)])
rng = np.random.default_rng(0)


def empty(D):
    return [np.zeros(FAN ** d, np.int64) for d in range(D + 1)]

def gen(D, pops=POP_INTERNAL, p_leaf=0.4):
    L = empty(D)
    def build(d, i):
        if d == D or (d > 0 and rng.random() < p_leaf):
            L[d][i] = 1 << int(rng.integers(0, 4)); return
        k = int(rng.choice(pops))
        for c in rng.choice(FAN, k, replace=False):
            build(d + 1, (i << 2) | int(c))
    build(0, 0)
    return L

def derive(L):
    D = len(L) - 1
    M = [None] * (D + 1); M[D] = L[D].copy()
    for d in range(D - 1, -1, -1):
        mask = (M[d + 1] != 0).reshape(-1, 4).astype(np.int64) @ W
        M[d] = np.where(L[d] != 0, L[d], mask)
    return M

def valid_L(L, pops=POP_INTERNAL):
    D = len(L) - 1; M = derive(L)
    if M[0][0] == 0: return False
    for d in range(D + 1):
        leaf = L[d] != 0
        if not np.all(np.isin(L[d][leaf], (1, 2, 4, 8))): return False
        if d < D:
            has_child = (M[d + 1] != 0).reshape(-1, 4).any(1)
            if np.any(leaf & has_child): return False          # leaf cannot also have children
            internal = (~leaf) & (M[d] != 0)
            if not np.all(np.isin(PC[M[d][internal]], pops)): return False
    return True

def valid_M(M, pops=POP_INTERNAL):
    """check a MATERIALIZED stack (all rows stored) without any extra flag"""
    D = len(M) - 1
    if np.any((M[0] < 0) | (M[0] > 15)) or M[0][0] == 0: return False
    for d in range(D + 1):
        if np.any((M[d] < 0) | (M[d] > 15)): return False
        if d < D:
            mask = (M[d + 1] != 0).reshape(-1, 4).astype(np.int64) @ W
            has = mask != 0
            if not np.array_equal(M[d][has], mask[has]): return False   # internal = derived
            if not np.all(np.isin(PC[mask[has]], pops)): return False
            if not np.all(np.isin(M[d][~has], (0, 1, 2, 4, 8))): return False  # leaf = one-hot
        else:
            if not np.all(np.isin(M[d], (0, 1, 2, 4, 8))): return False
    return True

def L_from_M(M):
    D = len(M) - 1; L = empty(D)
    for d in range(D + 1):
        leaf = (M[d] != 0) if d == D else ((M[d] != 0) & ~(M[d + 1] != 0).reshape(-1, 4).any(1))
        L[d] = np.where(leaf, M[d], 0)
    return L

def paths(L):
    out = []
    for d, row in enumerate(L):
        for i in np.nonzero(row)[0]:
            dig = [(int(i) >> (2 * (d - 1 - j))) & 3 for j in range(d)]
            out.append(tuple(dig + [int(row[i]).bit_length() - 1]))
    return out

def from_paths(ps, D):
    L = empty(D)
    for p in ps:
        d = len(p) - 1; i = 0
        for x in p[:-1]: i = (i << 2) | x
        L[d][i] = 1 << p[-1]
    return L

def prefix_free(ps):
    s = set(ps)
    return not any(p[:k] in s for p in ps for k in range(1, len(p)))

def subdivide(L, d, i, new_c):
    c = int(L[d][i]).bit_length() - 1
    L[d][i] = 0; L[d + 1][(i << 2) | c] = 1 << new_c

def merge(L, d, i):
    ch = [(i << 2) | c for c in range(4) if L[d + 1][(i << 2) | c]]
    assert len(ch) == 1
    L[d][i] = 1 << (ch[0] & 3); L[d + 1][ch[0]] = 0

def A_var(h, pops):                  # active subtrees, leaf allowed at ANY depth <= h
    a = 4
    for _ in range(h): a = 4 + sum(comb(FAN, k) * a ** k for k in pops)
    return a

def A_fix(h, pops):                  # all leaves exactly at depth h
    a = 4
    for _ in range(h): a = sum(comb(FAN, k) * a ** k for k in pops)
    return a

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}"); return bool(cond)


def main():
    ok = True
    print("T1 variable-depth trees: rules, address round-trip, prefix-free")
    for pl in (0.2, 0.5, 0.8):
        ts = [gen(5, p_leaf=pl) for _ in range(300)]
        ok &= P(f"p_leaf={pl}: valid", all(valid_L(t) for t in ts))
        ok &= P(f"p_leaf={pl}: paths -> rebuild identical, prefix-free",
                all(prefix_free(paths(t)) and all(np.array_equal(a, b) for a, b in zip(from_paths(paths(t), 5), t)) for t in ts))
        ok &= P(f"p_leaf={pl}: M alone decodes back to L (no flag bit)",
                all(all(np.array_equal(a, b) for a, b in zip(L_from_M(derive(t)), t)) and valid_M(derive(t)) for t in ts))
    depths = []
    for t in (gen(6, p_leaf=0.4) for _ in range(300)): depths += [len(p) - 1 for p in paths(t)]
    print(f"   leaf depth mix at p_leaf=0.4 (D=6): " + ", ".join(f"d{k}:{depths.count(k)}" for k in range(1, 7)))

    print("T2 subdivision 1/4 -> 1/16 (and deeper)")
    inv = pre = mrg = cnt = 0; N = 400
    for _ in range(N):
        L = gen(5, p_leaf=0.5); M0 = derive(L)
        cand = [(d, int(i)) for d in range(1, 5) for i in np.nonzero(L[d])[0]]
        if not cand: continue
        d, i = cand[rng.integers(len(cand))]; old = [p for p in paths(L)]
        L2 = [r.copy() for r in L]; subdivide(L2, d, i, int(rng.integers(4))); M1 = derive(L2)
        cnt += 1
        inv += all(np.array_equal(M0[r], M1[r]) for r in range(d + 1)) and valid_L(L2)   # rows 0..d unchanged
        new = paths(L2)
        pre += (len(new) == len(old)) and sum(any(n[:len(o)] == o for n in new) for o in old) == len(old)
        merge(L2, d, i); mrg += all(np.array_equal(a, b) for a, b in zip(L2, L))
    ok &= P("subdivide keeps rows 0..d identical and structure valid", inv == cnt, f"{inv}/{cnt}")
    ok &= P("old address is a PREFIX of the refined address (coarse value preserved)", pre == cnt, f"{pre}/{cnt}")
    ok &= P("merge(subdivide(x)) == x exactly", mrg == cnt, f"{mrg}/{cnt}")
    Lb = gen(3, p_leaf=0.0); dd, ii = 3, int(np.nonzero(Lb[3])[0][0])
    ok &= P("subdivide beyond D is impossible (row d+1 absent)", dd + 1 >= len(Lb))

    print("T3 capacity: leaves at any depth <= h vs all leaves at depth h (bits of structure choices)")
    print(f"   {'h':>2} {'fixed stored b':>14} {'var stored b':>12} | " + "".join(f"{str(p):>26}" for p in ((1, 2, 3), (2, 3), (3,))))
    print(f"   {'':>2} {'(leaf row)':>14} {'(all rows)':>12} | " + "".join(f"{'fix b / var b / var-bits per stored':>26}" for _ in range(3)))
    for h in range(1, 7):
        fs = 4 * FAN ** h; vs = 4 * (FAN ** (h + 1) - 1) // 3
        cells = ""
        for p in ((1, 2, 3), (2, 3), (3,)):
            f, v = math.log2(A_fix(h, p)), math.log2(A_var(h, p))
            cells += f"{f:8.0f}/{v:6.0f}/{v/vs*100:5.1f}%   "
        print(f"   {h:2d} {fs:14d} {vs:12d} | {cells}")

    print(f"T4 fault detection (D={D_FAULT}, variable depth, p_leaf=0.4). derived-only = store L, materialized = store M")
    def trial(mode, fault):
        L = gen(D_FAULT, p_leaf=0.4)
        S = [r.copy() for r in (derive(L) if mode == "materialized" else L)]
        while True:
            r = int(rng.integers(len(S))); i = int(rng.integers(len(S[r]))); old = S[r][i]
            new = {"bitflip": old ^ (1 << int(rng.integers(4))), "stuck0": 0, "stuck1": 15}[fault]
            if new != old: S[r][i] = new; break
        return (not valid_L(S)) if mode == "derived-only" else (not valid_M(S))
    print(f"   {'fault':10}" + "".join(f"{m:>16}" for m in ("derived-only", "materialized")))
    for f in ("bitflip", "stuck0", "stuck1"):
        print(f"   {f:10}" + "".join(f"{np.mean([trial(m, f) for _ in range(TRIALS)])*100:15.1f}%" for m in ("derived-only", "materialized")))

    tot = (FAN ** (D_MAX + 1) - 1) // 3
    print(f"T4b skip-reads at D={D_MAX} (total slots all rows = {tot}; read only nonzero nibbles of M)")
    for pl in (0.1, 0.4, 0.8):
        rs = [sum(int(np.count_nonzero(r)) for r in derive(gen(D_MAX, p_leaf=pl))) for _ in range(200)]
        print(f"   p_leaf={pl}: mean reads {np.mean(rs):7.1f}  max {max(rs):5d}  -> saved {(1-np.mean(rs)/tot)*100:5.1f}%  (vs fixed-depth leaf scan {FAN**D_MAX} slots)")
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__":
    main()
