#!/usr/bin/env python3
"""WGFP16 PoC v1.3 - integer wavelet (4 -> 1 coarse + 3 detail) with a BUB significance tree. numpy only.

Per group of 4 samples (a,b,c,d), lifting (S-transform, exactly invertible in integers):
    d1=a-b  s1=b+(d1>>1)   d2=c-d  s2=d+(d2>>1)   d3=s1-s2  s=s2+(d3>>1)
  -> 1 coarse value s (1/4, goes up one level)  +  3 details d1,d2,d3 (3/4, stay at this level).
Tree: node (level k, idx i) owns the 3 details of group i at level k; children = 4 groups of level k-1.
  active(node) = any own detail != 0  OR  any child active      (bottom-up cascade, as in BUB)
Stored per ACTIVE node (DFS preorder): 3-bit detail mask, 4-bit child mask (k>1), then the non-zero details.
Inactive subtree = all details zero -> costs nothing; decoder rebuilds it from the coarse value alone."""
import numpy as np

# ---------- CONFIG ----------
L = 7                                   # N = 4^L samples
N = 4 ** L
ROOT_BITS = 32                          # cost charged for the single top coarse value
rng = np.random.default_rng(0)


def fwd_level(x):
    a, b, c, d = x.T
    d1 = a - b; s1 = b + (d1 >> 1); d2 = c - d; s2 = d + (d2 >> 1); d3 = s1 - s2; s = s2 + (d3 >> 1)
    return s, np.stack([d1, d2, d3], 1)

def inv_level(s, D):
    d1, d2, d3 = D.T
    s2 = s - (d3 >> 1); s1 = d3 + s2; b = s1 - (d1 >> 1); a = d1 + b; d = s2 - (d2 >> 1); c = d2 + d
    return np.stack([a, b, c, d], 1).reshape(-1)

def forward(x, levels):
    Ds, cur = [], x.astype(np.int64)
    for _ in range(levels):
        cur, D = fwd_level(cur.reshape(-1, 4)); Ds.append(D)
    return int(cur[0]), Ds                                  # Ds[0] = finest level (k=1)

def inverse(root, Ds):
    cur = np.array([root], np.int64)
    for k in range(len(Ds), 0, -1): cur = inv_level(cur, Ds[k - 1])
    return cur

def activity(Ds):
    act = []
    for k, D in enumerate(Ds):
        a = (D != 0).any(1)
        if k > 0: a = a | act[k - 1].reshape(-1, 4).any(1)
        act.append(a)
    return act

def encode(Ds, act):
    recs, vals = [], []
    def rec(k, i):
        D = Ds[k - 1][i]; dm = sum(1 << j for j in range(3) if D[j] != 0)
        cm = sum(1 << c for c in range(4) if act[k - 2][4 * i + c]) if k > 1 else 0
        recs.append((k, dm, cm)); vals.extend(int(D[j]) for j in range(3) if D[j] != 0)
        for c in range(4):
            if cm >> c & 1: rec(k - 1, 4 * i + c)
    if act[-1][0]: rec(len(Ds), 0)
    return recs, vals

def decode(root, recs, vals, levels):
    Ds = [np.zeros((4 ** (levels - k), 3), np.int64) for k in range(1, levels + 1)]
    r, v = iter(recs), iter(vals)
    def rec(k, i):
        _, dm, cm = next(r)
        for j in range(3):
            if dm >> j & 1: Ds[k - 1][i][j] = next(v)
        for c in range(4):
            if cm >> c & 1: rec(k - 1, 4 * i + c)
    if recs: rec(levels, 0)
    return inverse(root, Ds)

def gamma_bits(z):                                           # Elias-gamma length of integers z >= 1
    return 2 * np.floor(np.log2(z)).astype(np.int64) + 1

def zig(v):
    v = np.asarray(v, np.int64); return (v << 1) ^ (v >> 63)

def cost(root, Ds, act, recs, vals):
    raw = 16 * N
    allc = np.concatenate([D.reshape(-1) for D in Ds])
    plain = ROOT_BITS + int(gamma_bits(zig(allc) + 1).sum())            # no map: zeros cost 1 bit
    struct = sum(3 + (4 if k > 1 else 0) for k, _, _ in recs)
    bub = ROOT_BITS + struct + (int(gamma_bits(zig(np.array(vals)) ).sum()) if vals else 0)
    return raw, plain, bub, struct

def fp16_key(bits):                                          # order-preserving, bijective on 16-bit patterns
    bits = bits.astype(np.int64); return np.where(bits & 0x8000, bits ^ 0xFFFF, bits ^ 0x8000)

def signals():
    t = np.arange(N)
    s = {}
    s["smooth + noise"] = np.rint(3000 * np.sin(2 * np.pi * t / 900) + 1200 * np.sin(2 * np.pi * t / 230) + rng.normal(0, 3, N))
    s["smooth, no noise"] = np.rint(3000 * np.sin(2 * np.pi * t / 900) + 1200 * np.sin(2 * np.pi * t / 230))
    bp = np.sort(rng.choice(N, 12, replace=False)); lv = rng.integers(-30000, 30000, 13)
    s["piecewise constant (12 jumps)"] = lv[np.searchsorted(bp, t, side="right")]
    w = rng.normal(0, 0.02, N).astype(np.float16).view(np.uint16)
    s["i.i.d. FP16 weights (key)"] = fp16_key(w)
    s["uniform random 16-bit"] = rng.integers(0, 65536, N)
    return {k: np.asarray(v, np.int64) for k, v in s.items()}

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}"); return bool(cond)


def main():
    ok = True
    print("T1 lifting step is exactly invertible (random + extreme 4-tuples)")
    x = rng.integers(-40000, 40000, (200000, 4)); x[:4] = [[-32768, 32767, -32768, 32767], [0, 0, 0, 0], [65535, 0, 65535, 0], [-1, -1, -1, -1]]
    s, D = fwd_level(x); ok &= P("200,000 tuples round-trip", np.array_equal(inv_level(s, D).reshape(-1, 4), x))
    ok &= P("all 65,536 FP16 keys survive a 7-level round trip", np.array_equal(inverse(*forward(fp16_key(np.arange(1 << 16)), 8)), fp16_key(np.arange(1 << 16))))

    print(f"T2 BUB significance tree: encode -> decode exact (N = {N} samples, {L} levels)")
    rows = []
    for name, sig in signals().items():
        root, Ds = forward(sig, L); act = activity(Ds); recs, vals = encode(Ds, act)
        back = decode(root, recs, vals, L)
        ok &= P(f"{name}: exact", np.array_equal(back, sig))
        ok &= P(f"{name}: every active node's parent is active", all((act[k].reshape(-1, 4).any(1) <= act[k + 1]).all() for k in range(L - 1)))
        raw, plain, bub, struct = cost(root, Ds, act, recs, vals)
        nodes = sum(len(a) for a in act); nact = sum(int(a.sum()) for a in act)
        full = sum(1 for k, _, cm in recs if k > 1 and cm == 15)
        rows.append((name, nact / nodes, full / max(1, sum(1 for k, _, _ in recs if k > 1)), raw, plain, bub, struct))

    print("T3 size in bits (raw = 16 b/sample). plain = Elias-gamma on every detail, zeros included. BUB = map + non-zero details")
    print(f"   {'signal':32} {'active':>7} {'1111':>6} {'plain/raw':>10} {'BUB/raw':>9} {'map share':>10}")
    for name, fa, f15, raw, plain, bub, struct in rows:
        print(f"   {name:32} {fa*100:6.1f}% {f15*100:5.0f}% {plain/raw:10.3f} {bub/raw:9.3f} {struct/bub*100:9.1f}%")
    print("   active = share of tree nodes that are active; 1111 = share of internal active nodes whose 4 children are all active")
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__":
    main()
