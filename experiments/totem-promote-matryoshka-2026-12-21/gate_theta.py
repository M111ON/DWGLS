"""Thresholded totem gate on real SciFact (2026-12-21)

gate g_j = max(0, (cos(q,T_j) - theta) / (1 - theta)); S = sum g_j
alpha = cap * S / (S + c)   (cap proves the bound; c is the ramp)
score = (1-alpha)*cos768(q,x) + alpha * (tbar . x_d)   tbar = sum g_j T_j / S
theta is set per dimension as a percentile of cos over UNRELATED (q, totem) pairs.

Totems are the accepted doc (first relevant doc in baseline top-5) of the
build-half queries.  'repeat' = build-half queries, 'new' = held-out half.
"""
import json, os, sys
import numpy as np

B = r"D:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10\build"
D_SHORT = 256
rng = np.random.default_rng(0)


def norm(X):
    return X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)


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
Dn = norm(docs)
Qn = norm(qv[qidx])
R = [rel[i] for i in qidx]
base = Qn @ Dn.T
top5 = np.argsort(-base, axis=1)[:, :5]

# acceptance: first relevant doc in baseline top-5
acc = [next((int(d) for d in top5[n] if d in R[n]), None) for n in range(len(qidx))]
has = np.array([a is not None for a in acc])
perm = rng.permutation(len(qidx))
half = len(perm) // 2
A = np.array([n for n in perm[:half] if has[n]])       # build + repeat
Bq = np.array([n for n in perm[half:]])                # held-out new
print(f"queries {len(qidx)}  accepted {has.sum()}  build/repeat {len(A)}  new {len(Bq)}")

tot_doc = np.array([acc[n] for n in A])
T768 = Dn[tot_doc]
T256 = norm(docs[tot_doc][:, :D_SHORT])
D256 = norm(docs[:, :D_SHORT])
Q256 = norm(qv[qidx][:, :D_SHORT])


def recall10(S, rows):
    top = np.argsort(-S, axis=1)[:, :10]
    return float(np.mean([sum(1 for x in top[i] if x in R[n]) / min(len(R[n]), 10)
                          for i, n in enumerate(rows)]))


def hit1(S, rows):
    t = np.argmax(S, axis=1)
    return float(np.mean([t[i] in R[n] for i, n in enumerate(rows)]))


def unrelated_cos(Q, T):
    C = Q[A] @ T.T                       # build-half queries vs all totems
    mask = ~np.eye(len(A), dtype=bool)   # exclude own totem
    return C[mask]


def run_arm(name, Q, T, Dx, rows, theta, cap, c):
    C = Q[rows] @ T.T
    G = np.maximum(0.0, (C - theta) / (1 - theta))
    S = G.sum(1)
    tbar = (G @ T) / np.maximum(S, 1e-12)[:, None]
    alpha = cap * S / (S + c)
    sc = (1 - alpha)[:, None] * base[rows] + alpha[:, None] * (tbar @ Dx.T)
    return sc, alpha


def evaluate(cap, c, pcts):
    print(f"\n### cap={cap:.4f} c={c}")
    for rows, lab in ((A, "repeat"), (Bq, "new")):
        print(f"  [{lab}] base recall {recall10(base[rows], rows):.4f} hit1 {hit1(base[rows], rows):.3f}")
    hdr = f"  {'arm':>4} {'pct':>6} {'theta':>6} | " \
          f"{'rep a':>6} {'rep rec':>7} {'rep h1':>6} | {'new a':>6} {'new rec':>7} {'new h1':>6} {'new%a>0':>7}"
    print(hdr)
    for name, Q, T, Dx in (("768", Qn, T768, Dn), ("256", Q256, T256, D256)):
        uc = unrelated_cos(Q, T)
        for p in pcts:
            th = float(np.percentile(uc, p)) if p is not None else 0.0
            out = []
            for rows in (A, Bq):
                sc, al = run_arm(name, Q, T, Dx, rows, th, cap, c)
                out.append((al.mean(), recall10(sc, rows), hit1(sc, rows), float((al > 1e-3).mean())))
            (ra, rr, rh, _), (na, nr, nh, nfrac) = out
            ptxt = "none" if p is None else f"p{p}"
            print(f"  {name:>4} {ptxt:>6} {th:6.3f} | {ra:6.4f} {rr:7.4f} {rh:6.3f} | {na:6.4f} {nr:7.4f} {nh:6.3f} {nfrac:7.3f}")


pcts = [None, 90, 99, 99.9]
evaluate(1 / 16, 0.5, pcts)
evaluate(1 / 4, 0.5, pcts)

# dimension-specific cos distribution (why theta must be per-dim)
for name, Q, T in (("768", Qn, T768), ("256", Q256, T256)):
    uc = unrelated_cos(Q, T)
    print(f"\nunrelated cos {name}: mean {uc.mean():.3f} p50 {np.percentile(uc,50):.3f} "
          f"p90 {np.percentile(uc,90):.3f} p99 {np.percentile(uc,99):.3f} p99.9 {np.percentile(uc,99.9):.3f}")
