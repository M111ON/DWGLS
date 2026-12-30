"""Totem merge in the 256-d tier (2026-12-21)
Stored form: (s, W, ids)  s = sum_i w_i * unit(t_i)  (256-d, NOT renormalised),
W = sum w_i, ids = set of source event ids.  direction = s/|s|.
Arms (same gate theta=p99 per-dim, cap 1/16, c 0.5, as gate_theta.py):
  unmerged   : every totem separate (reference)
  sumW       : clusters merged, direction=s/|s|, weight=W          (proposed)
  meanW      : clusters merged, direction=s/|s|, weight=1          (weight lost)
  naive      : mean of directions renormalised, weight=1, pairwise sequential
Checks: order invariance, replay idempotence (id dedup), 256-vs-768-merge cosine.
"""
import json, os, itertools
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
    if rr:
        rel[qi] = rr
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
U = norm(docs[tot_doc][:, :D])               # unit 256 totems
ids = [frozenset([int(n)]) for n in A]       # acceptance event ids


def recall10(S, rows):
    top = np.argsort(-S, axis=1)[:, :10]
    return float(np.mean([sum(1 for x in top[i] if x in R[n]) / min(len(R[n]), 10) for i, n in enumerate(rows)]))

def hit1(S, rows):
    t = np.argmax(S, axis=1)
    return float(np.mean([t[i] in R[n] for i, n in enumerate(rows)]))

def top10(S): return np.argsort(-S, axis=1)[:, :10]

# ---- merge primitives -------------------------------------------------
def merge(a, b):
    """a,b = (s, W, ids). Replay-safe: shared event ids are not double counted."""
    if a[2] == b[2]: return a
    if b[2] <= a[2]: return a
    if a[2] <= b[2]: return b
    return (a[0] + b[0], a[1] + b[1], a[2] | b[2])   # disjoint assumed (true here)

items = [(U[i].astype(np.float64), 1.0, ids[i]) for i in range(len(A))]

# unrelated-pair gate threshold at p99 (256)
C = Q256[A] @ U.T
theta = float(np.percentile(C[~np.eye(len(A), dtype=bool)], 99))
print(f"theta256 (p99 unrelated) = {theta:.3f}  totems {len(A)}")

# cluster totems: greedy single pass on cos(U_i, U_j) > tau (related totems)
UU = U @ U.T
for tau in (0.80, 0.70):
    lab = -np.ones(len(A), dtype=int); k = 0
    for i in range(len(A)):
        if lab[i] >= 0: continue
        grp = [j for j in range(len(A)) if lab[j] < 0 and UU[i, j] > tau]
        for j in grp: lab[j] = k
        k += 1
    sizes = np.bincount(lab)
    print(f"tau {tau}: clusters {k}, merged items {int((sizes>1).sum())}, max size {sizes.max()}")

TAU = 0.70
lab = -np.ones(len(A), dtype=int); k = 0
for i in range(len(A)):
    if lab[i] >= 0: continue
    for j in range(len(A)):
        if lab[j] < 0 and UU[i, j] > TAU: lab[j] = k
    k += 1
groups = [np.where(lab == g)[0] for g in range(k)]

# ---- invariance checks --------------------------------------------------
big = max(groups, key=len)
print(f"\nlargest cluster size {len(big)}")
def fold(order):
    acc_ = items[order[0]]
    for j in order[1:]: acc_ = merge(acc_, items[j])
    return acc_
ref = fold(list(big))
worst = 0.0
for _ in range(20):
    o = list(rng.permutation(big)); r = fold(o)
    worst = max(worst, float(np.abs(r[0] / np.linalg.norm(r[0]) - ref[0] / np.linalg.norm(ref[0])).max()), abs(r[1] - ref[1]))
print(f"order invariance (20 shuffles) max abs diff: {worst:.2e}")
rep = merge(ref, items[big[0]])           # replay an already-merged event
print(f"replay idempotent: s equal {np.allclose(rep[0], ref[0])}  W equal {rep[1] == ref[1]}")
naive = items[big[0]]
for j in big[1:]:
    d = norm((naive[0] / np.linalg.norm(naive[0]) + U[j])[None])[0]; naive = (d, 1.0, None)
nd = naive[0] / np.linalg.norm(naive[0]); rd = ref[0] / np.linalg.norm(ref[0])
print(f"naive sequential mean vs sum-form: cos(dir) {float(nd @ rd):.4f}")
# 256-merge vs prefix of a 768-merge
s768 = sum(norm(docs[tot_doc[j]][None])[0] for j in big)
p = norm(s768[None, :D])[0]
print(f"cos(merge in 256, 256-prefix of merge in 768) = {float(p @ rd):.4f}")

# ---- registries ----------------------------------------------------------
def reg_unmerged(): return U.copy(), np.ones(len(A))
def reg_merged(weight_mode):
    dirs, W = [], []
    for g in groups:
        m = fold(list(g)); dirs.append(m[0] / np.linalg.norm(m[0]))
        W.append(m[1] if weight_mode == "sumW" else 1.0)
    return np.array(dirs), np.array(W)

def score(Qs, rows, T, W, cap=1/16, c=0.5):
    Cq = Qs[rows] @ T.T
    G = np.maximum(0.0, (Cq - theta) / (1 - theta)) * W
    S = G.sum(1)
    tbar = (G @ T) / np.maximum(S, 1e-12)[:, None]
    al = cap * S / (S + c)
    return (1 - al)[:, None] * base[rows] + al[:, None] * (tbar @ D256.T), al

regs = {"unmerged": reg_unmerged(), "sumW": reg_merged("sumW"), "meanW": reg_merged("meanW")}
print(f"\ntotems: unmerged {len(regs['unmerged'][0])} -> merged {len(regs['sumW'][0])}")
print(f"{'arm':>9} | {'rep a':>6} {'rep h1':>6} {'ov10 vs unm':>11} | {'new a':>6} {'new rec':>7} {'new h1':>6} {'ov10':>5}")
ref_sc = {lab_: score(Q256, rows, *regs['unmerged'])[0] for lab_, rows in (("rep", A), ("new", Bq))}
for name, (T, W) in regs.items():
    o = {}
    for lab_, rows in (("rep", A), ("new", Bq)):
        sc, al = score(Q256, rows, T, W)
        ov = float(np.mean([len(set(x) & set(y)) / 10 for x, y in zip(top10(sc), top10(ref_sc[lab_]))]))
        o[lab_] = (al.mean(), recall10(sc, rows), hit1(sc, rows), ov)
    r, n = o["rep"], o["new"]
    print(f"{name:>9} | {r[0]:6.4f} {r[2]:6.3f} {r[3]:11.3f} | {n[0]:6.4f} {n[1]:7.4f} {n[2]:6.3f} {n[3]:5.3f}")
print(f"\nbase new recall {recall10(base[Bq], Bq):.4f}  base rep hit1 {hit1(base[A], A):.3f}")
