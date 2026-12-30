"""Merge stress test, large forced groups (2026-12-21). Same setup as merge_test.py."""
import json, os
import numpy as np

B = r"D:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10\build"
D = 256
rng = np.random.default_rng(0)
norm = lambda X: X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)
meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
dim = meta["dim"]
docs = np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim)
qv = np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim)
rel = {}
for qi, r in enumerate(meta["rel"]):
    rr = {int(x) for x in r if 0 <= int(x) < docs.shape[0]} if r else set()
    if rr: rel[qi] = rr
qidx = sorted(rel)
Dn = norm(docs); Qn = norm(qv[qidx]); R = [rel[i] for i in qidx]
base = Qn @ Dn.T
top5 = np.argsort(-base, axis=1)[:, :5]
acc = [next((int(d) for d in top5[n] if d in R[n]), None) for n in range(len(qidx))]
has = np.array([a is not None for a in acc])
perm = rng.permutation(len(qidx)); half = len(perm) // 2
A = np.array([n for n in perm[:half] if has[n]]); Bq = perm[half:]
tot_doc = np.array([acc[n] for n in A])
D256 = norm(docs[:, :D]); Q256 = norm(qv[qidx][:, :D])
U = norm(docs[tot_doc][:, :D]).astype(np.float64)
N = len(A)
C0 = Q256[A] @ U.T
theta = float(np.percentile(C0[~np.eye(N, dtype=bool)], 99))
UU = U @ U.T
CAP, CC = 1 / 16, 0.5


def hit1(S, rows):
    t = np.argmax(S, axis=1); return float(np.mean([t[i] in R[n] for i, n in enumerate(rows)]))
def recall10(S, rows):
    top = np.argsort(-S, axis=1)[:, :10]
    return float(np.mean([sum(1 for x in top[i] if x in R[n]) / min(len(R[n]), 10) for i, n in enumerate(rows)]))
def top10(S): return np.argsort(-S, axis=1)[:, :10]

def score(rows, T, W, cap=CAP):
    Cq = Q256[rows] @ T.T
    G = np.maximum(0.0, (Cq - theta) / (1 - theta)) * W
    S = G.sum(1)
    tbar = (G @ T) / np.maximum(S, 1e-12)[:, None]
    al = cap * S / (S + CC)
    return (1 - al)[:, None] * base[rows] + al[:, None] * (tbar @ D256.T), al

def groups_random(k):
    p = rng.permutation(N); return [p[i:i + k] for i in range(0, N, k)]
def groups_near(k):
    left = set(range(N)); out = []
    while left:
        i = min(left); cand = sorted(left, key=lambda j: -UU[i, j])[:k]
        out.append(np.array(cand)); left -= set(cand)
    return out

def sum_form(g):                      # associative: (s, W)
    s = U[g].sum(0); return s / np.linalg.norm(s), float(len(g))
def naive_seq(g):                     # renormalised mean each step, weight 1
    d = U[g[0]]
    for j in g[1:]: d = norm((d + U[j])[None])[0]
    return d, 1.0

ref_sc = {k_: score(rows, U, np.ones(N))[0] for k_, rows in (("rep", A), ("new", Bq))}
print(f"theta256={theta:.3f} totems={N} base rep h1 {hit1(base[A], A):.3f} base new rec {recall10(base[Bq], Bq):.4f}")
print(f"{'groups':>9} {'k':>3} {'n':>3} | {'order dir diff (naive)':>22} {'cos naive~sum':>13} | "
      f"{'rep a':>6} {'rep h1':>6} {'ov10':>5} {'new rec':>7} {'maxa':>7}")
for mode, gf in (("random", groups_random), ("near", groups_near)):
    for k in (1, 2, 4, 8, 16):
        gs = gf(k)
        Ts, Ws, Tn = [], [], []
        od, cs = 0.0, 1.0
        for g in gs:
            d, w = sum_form(g); Ts.append(d); Ws.append(w)
            dn, _ = naive_seq(list(g)); Tn.append(dn); cs = min(cs, float(d @ dn))
            if len(g) > 2:
                alt = naive_seq(list(rng.permutation(g)))[0]
                od = max(od, float(np.abs(alt - dn).max()))
        T, W = np.array(Ts), np.array(Ws)
        o = {}
        for lab, rows in (("rep", A), ("new", Bq)):
            sc, al = score(rows, T, W)
            ov = float(np.mean([len(set(x) & set(y)) / 10 for x, y in zip(top10(sc), top10(ref_sc[lab]))]))
            o[lab] = (al.mean(), hit1(sc, rows), ov, recall10(sc, rows), al.max())
        print(f"{mode:>9} {k:3d} {len(gs):3d} | {od:22.3e} {cs:13.4f} | "
              f"{o['rep'][0]:6.4f} {o['rep'][1]:6.3f} {o['rep'][2]:5.3f} {o['new'][3]:7.4f} "
              f"{max(o['rep'][4], o['new'][4]):7.5f}")

# extreme weight: cap must hold
T = U; W = np.full(N, 1e9)
_, al = score(np.concatenate([A, Bq]), T, W)
print(f"\nextreme W=1e9: max alpha {al.max():.6f} (cap {CAP:.6f})  ok={al.max() <= CAP + 1e-12}")
