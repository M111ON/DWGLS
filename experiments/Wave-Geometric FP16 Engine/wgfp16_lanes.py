#!/usr/bin/env python3
"""WGFP16 2-lane gate PoC: per layer 2 lanes. A in {0,1,2}, B in {3,1,2}; same slot never shared. numpy only."""
import numpy as np, itertools

# ---- CONFIG ----
DEPTH = 8                 # 16 bit = 8 digits x 2 bit
A_SLOTS, B_SLOTS = (0, 1, 2), (3, 1, 2)   # B1=slot3 (head), B2,B3 = shared slots 1,2
SHARED = {1, 2}
PATH = '/mnt/user-data/uploads/ann_index_jsonl.f16'
NV, DIM = 54373, 384
NPAIR = 2_000_000
rng = np.random.default_rng(0)

def digits(v): return np.stack([(v >> (14 - 2 * l)) & 3 for l in range(DEPTH)], 1)
def P(n, c, e=""): print(f"  [{'PASS' if c else 'FAIL'}] {n} {e}"); return bool(c)

def stats(name, x, y):
    dx, dy = digits(x), digits(y); eq = dx == dy
    valid = ~eq.any(1); sh = (~eq) & np.isin(dx, list(SHARED)) & np.isin(dy, list(SHARED))
    lo = ~eq[:, 4:].any(1)
    print(f"  {name:<18} valid(all 8) {valid.mean()*100:6.2f}% | valid(L5-8 only) {lo.mean()*100:6.2f}% | merged layers/pair {eq.sum(1).mean():.2f} | free swap bits/valid pair {sh[valid].sum(1).mean() if valid.any() else 0:.2f}")
    print(f"  {'':<18} P(same digit) per layer: " + " ".join(f"{p*100:4.0f}%" for p in eq.mean(0)))

def main():
    ok = True
    print("T1 rule: states per node")
    st = [(a, b) for a in A_SLOTS for b in B_SLOTS if a != b]; masks = {frozenset(s) for s in st}
    ok &= P("7 lane states, 6 distinct masks", len(st) == 7 and len(masks) == 6, f"states={st}")
    print("T2 every pair of distinct digits has a valid lane assignment; free choice only for {1,2}")
    cnt = {}
    for dx, dy in itertools.product(range(4), repeat=2):
        if dx == dy: continue
        n = int(dx in A_SLOTS and dy in B_SLOTS) + int(dy in A_SLOTS and dx in B_SLOTS); cnt[(dx, dy)] = n
    ok &= P("all 12 ordered distinct digit pairs get >=1 assignment", all(v >= 1 for v in cnt.values()))
    ok &= P("2 assignments (free swap) only for digit set {1,2}", {k for k, v in cnt.items() if v == 2} == {(1, 2), (2, 1)})
    print("T3 strict rule (no merged layer) on UNIFORM random pairs")
    x = rng.integers(0, 65536, NPAIR); y = rng.integers(0, 65536, NPAIR); stats("uniform random", x, y)
    ok &= P("valid fraction ~ (3/4)^8 = 10.0%", abs((~(digits(x) == digits(y)).any(1)).mean() - 0.75 ** 8) < 0.003)
    print("T4 REAL vectors: pair = consecutive values in the same vector")
    b = open(PATH, 'rb').read(); v = np.frombuffer(b, dtype='<u2', offset=len(b) - NV * DIM * 2).reshape(NV, DIM)
    i = rng.integers(0, NV, NPAIR); j = rng.integers(0, DIM - 1, NPAIR); stats("consecutive dims", v[i, j].astype(np.int64), v[i, j + 1].astype(np.int64))
    k = rng.integers(0, NV, NPAIR); stats("random vec pairs", v[i, j].astype(np.int64), v[k, j].astype(np.int64))
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__": main()
