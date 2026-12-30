"""Realistic acceptance + feedback loop on SciFact (2026-12-21), 256-d tier.
Registry keyed by accepted doc: W[doc] += 1 per acceptance (same doc == natural merge).
Round r: users see top-5 of the CURRENT ranking (totem-influenced), click with prob CLICK;
a click picks the first relevant shown doc with prob 1-NOISE, else a random shown doc.
Gate theta = percentile of cos(q256, doc256) over non-relevant docs. cap 1/16, c 0.5.
10 random build/new splits; deltas are vs no-totem baseline, mean +- sd over seeds."""
import json, os
import numpy as np

B = r"D:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10\build"
D, CAP, CC, CLICK, ROUNDS, SEEDS = 256, 1 / 16, 0.5, 0.8, 3, 10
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
D256 = norm(docs[:, :D]); Q256 = norm(qv[qidx][:, :D])
NQ, ND = len(qidx), len(docs)
cos256 = Q256 @ D256.T
nonrel = np.ones_like(cos256, dtype=bool)
for n in range(NQ): nonrel[n, list(R[n])] = False
THETA = {p: float(np.percentile(cos256[nonrel], p)) for p in (90, 99)}
print("theta256:", {k: round(v, 3) for k, v in THETA.items()}, "queries", NQ)

def hit1(S, rows):
    t = np.argmax(S, axis=1); return np.array([t[i] in R[n] for i, n in enumerate(rows)], float)
def rec10(S, rows):
    top = np.argsort(-S, axis=1)[:, :10]
    return np.array([sum(1 for x in top[i] if x in R[n]) / min(len(R[n]), 10) for i, n in enumerate(rows)])

def score(rows, W, theta):
    keys = np.fromiter(W.keys(), int); w = np.array([W[k] for k in keys], float)
    if len(keys) == 0: return base[rows].copy(), np.zeros(len(rows))
    T = D256[keys]
    G = np.maximum(0.0, (Q256[rows] @ T.T - theta) / (1 - theta)) * w
    S = G.sum(1); tbar = (G @ T) / np.maximum(S, 1e-12)[:, None]
    al = CAP * S / (S + CC)
    return (1 - al)[:, None] * base[rows] + al[:, None] * (tbar @ D256.T), al

def seed_run(seed, noise, theta):
    rng = np.random.default_rng(seed)
    perm = rng.permutation(NQ); A = perm[: NQ // 2]; Bq = perm[NQ // 2:]
    W = {}; out = []
    bh_rep, bh_new, br_new = hit1(base[A], A), hit1(base[Bq], Bq), rec10(base[Bq], Bq)
    for r in range(ROUNDS):
        sc, _ = score(A, W, theta)
        shown = np.argsort(-sc, axis=1)[:, :5]
        for i, n in enumerate(A):
            if rng.random() > CLICK: continue
            relshown = [int(d) for d in shown[i] if d in R[n]]
            if relshown and rng.random() > noise: d = relshown[0]
            else: d = int(rng.choice(shown[i]))
            W[d] = W.get(d, 0) + 1
        sc_a, al_a = score(A, W, theta); sc_b, al_b = score(Bq, W, theta)
        tot = sum(W.values()); top5 = sum(sorted(W.values(), reverse=True)[:5]) / tot
        out.append(dict(rep_a=al_a.mean(), new_a=al_b.mean(),
                        d_rep_h1=(hit1(sc_a, A) - bh_rep).mean(),
                        d_new_h1=(hit1(sc_b, Bq) - bh_new).mean(),
                        d_new_rec=(rec10(sc_b, Bq) - br_new).mean(), n=len(W), top5=top5))
    return out

print(f"{'noise':>5} {'gate':>5} {'rd':>2} | {'#tot':>4} {'top5W':>5} | {'a rep':>6} {'a new':>6} | "
      f"{'d rep h1':>14} {'d new h1':>14} {'d new rec':>14}")
for noise in (0.0, 0.3, 0.5):
    for p in (90, 99):
        runs = [seed_run(s, noise, THETA[p]) for s in range(SEEDS)]
        for r in (0, ROUNDS - 1):
            g = lambda k: np.array([run[r][k] for run in runs])
            ms = lambda k: f"{g(k).mean():+.3f}+-{g(k).std():.3f}"
            print(f"{noise:5.1f} {'p'+str(p):>5} {r+1:2d} | {g('n').mean():4.0f} {g('top5').mean():5.2f} | "
                  f"{g('rep_a').mean():6.4f} {g('new_a').mean():6.4f} | "
                  f"{ms('d_rep_h1'):>14} {ms('d_new_h1'):>14} {ms('d_new_rec'):>14}")

