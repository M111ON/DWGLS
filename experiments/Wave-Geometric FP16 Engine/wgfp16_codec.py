#!/usr/bin/env python3
"""WGFP16 codec PoC v1 - HI byte through a GATED field (context = path), LO byte raw. numpy only.

HI byte = 4 digits x 2 bits. Node = path prefix. Each node has a gate = top-K digits by past counts
(decoder replays the same counts, so gate needs NO side table).
Symbol per digit: in gate -> gate index (cost -log2 p) | not in gate -> ESC + raw digit among the rest.
Modes:  A = materialized mask (4 b/node) + fixed-length index log2(popcount)   [static baseline]
        B = adaptive gate, K = 1..4                                           [K=4 == full adaptive]
"""
import math
import numpy as np

# ---------------- CONFIG ----------------
N = 300_000
SEED = 0
SIGMA = 0.02
PRUNE = 0.90
DIGITS = 4            # HI byte = 4 digits x 2 bits
RADIX = 4
SHIFT0 = 6            # first digit shift inside HI byte
K_LIST = (1, 2, 3, 4) # max gate size
PRIOR = 0.5           # KT prior
LO_BITS = 8           # LO byte stored raw
MASK_BITS = 4         # materialized nibble per node (mode A)


def make_data(prune, rng):
    x = rng.normal(0, SIGMA, N).astype(np.float16)
    if prune: x[rng.random(N) < prune] = 0
    return x.view(np.uint16).tolist()

def digit(hi, l): return (hi >> (SHIFT0 - 2 * l)) & 3

def h_emp(arr):
    c = np.bincount(arr, minlength=256).astype(float); p = c[c > 0] / c.sum()
    return float(-(p * np.log2(p)).sum())


class Field:
    def __init__(self, K): self.K = K; self.cnt = {}
    def _c(self, node): return self.cnt.setdefault(node, [PRIOR] * RADIX)
    def gate(self, node):
        c = self._c(node)
        return sorted(sorted(range(RADIX), key=lambda d: (-c[d], d))[:self.K])
    def cost(self, node, d, g):
        c = self._c(node); T = sum(c)
        if d in g: return -math.log2(c[d] / T)
        esc = sum(c[x] for x in range(RADIX) if x not in g)
        return -math.log2(esc / T) + math.log2(RADIX - len(g))
    def sym(self, d, g):
        if d in g: return (0, g.index(d))
        return (1, [x for x in range(RADIX) if x not in g].index(d))
    def unsym(self, s, g):
        return g[s[1]] if s[0] == 0 else [x for x in range(RADIX) if x not in g][s[1]]
    def update(self, node, d): self._c(node)[d] += 1


def encode_B(vals, K):
    f = Field(K); bits = 0.0; syms = []
    for v in vals:
        hi = v >> 8; pre = 1
        for l in range(DIGITS):
            d = digit(hi, l); node = (l, pre); g = f.gate(node)
            bits += f.cost(node, d, g); syms.append(f.sym(d, g))
            f.update(node, d); pre = pre * RADIX + d
    return bits, syms

def decode_B(syms, K, n):
    f = Field(K); out = []; i = 0
    for _ in range(n):
        hi = 0; pre = 1
        for l in range(DIGITS):
            node = (l, pre); g = f.gate(node); d = f.unsym(syms[i], g); i += 1
            f.update(node, d); pre = pre * RADIX + d; hi = (hi << 2) | d
        out.append(hi)
    return out

def cost_A(vals):
    seen, visits = {}, {}
    for v in vals:
        hi = v >> 8; pre = 1
        for l in range(DIGITS):
            d = digit(hi, l); node = (l, pre)
            seen.setdefault(node, set()).add(d); visits[node] = visits.get(node, 0) + 1
            pre = pre * RADIX + d
    return sum(MASK_BITS + visits[n] * math.log2(len(s)) for n, s in seen.items()), len(seen)


def run(name, vals):
    n = len(vals); his = np.array([v >> 8 for v in vals]); h_hi = h_emp(his)
    print(f"\n== {name}  (N={n}) ==")
    print(f"   bound: H(HI) = {h_hi:.3f} b   raw HI = 8 b   LO raw = {LO_BITS} b   raw total = 16 b")
    a, nn = cost_A(vals)
    print(f"   A  mask+fixed idx : HI {a/n:6.3f} b/val  ({nn} nodes, mask cost {MASK_BITS*nn/n:.3f} b/val)  total {a/n+LO_BITS:6.3f}")
    ok = True
    for K in K_LIST:
        bits, syms = encode_B(vals, K); back = decode_B(syms, K, n); exact = back == his.tolist(); ok &= exact
        print(f"   B  K={K} adaptive   : HI {bits/n:6.3f} b/val  (gap to bound {bits/n-h_hi:+.3f})  total {bits/n+LO_BITS:6.3f}  roundtrip {'PASS' if exact else 'FAIL'}")
    return ok


def main():
    rng = np.random.default_rng(SEED); ok = True
    ok &= run("dense N(0,%.2f)" % SIGMA, make_data(0, rng))
    ok &= run("pruned %d%%" % int(PRUNE * 100), make_data(PRUNE, rng))
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__":
    main()
