"""Path-addressed totems on SciFact (2026-12-21).
Path = 3 'letters' (8-way spherical k-means tree, 3 levels, 512 cells) walked greedily by the query.
A totem is created at the path a query walked when its answer was accepted (key = 3 letters),
sum-form (s,W) at 256-d. Lookup = prefix match of length L (L=0 means flat, all totems).
cosgate=True adds the p99 cosine gate inside the matched set; False = prefix match only (g=1).
Sets: exact repeat (same query), near repeat (query + random noise, cos~0.9), new (held-out).
3 rounds, click .8, wrong-feedback 0.3, cap 1/16, c .5, 5 seeds, flat totem term (no candidate restriction)."""
import json, os
import numpy as np

B = r"D:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10\build"
D, CAP, CC, CLICK, NOISE, ROUNDS, SEEDS, NEAR_SIGMA = 256, 1 / 16, 0.5, 0.8, 0.3, 3, 5, 0.484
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
D256 = norm(docs[:, :D]); NQ = len(qidx)
cos256 = norm(qv[qidx][:, :D]) @ D256.T
nonrel = np.ones_like(cos256, dtype=bool)
for n in range(NQ): nonrel[n, list(R[n])] = False
THETA = float(np.percentile(cos256[nonrel], 99))

# ---- 8-way, 3-level spherical k-means tree over the docs ----
def kmeans(X, k, rng, it=15):
    k = min(k, len(X)); C = X[rng.choice(len(X), k, replace=False)].copy()
    for _ in range(it):
        a = np.argmax(X @ C.T, axis=1)
        for j in range(k):
            if (a == j).any(): C[j] = norm(X[a == j].mean(0)[None])[0]
    return C, np.argmax(X @ C.T, axis=1)
trng = np.random.default_rng(123)
C1, a1 = kmeans(Dn, 8, trng); C2, C3 = {}, {}
for a in range(len(C1)):
    ia = np.where(a1 == a)[0]; C2[a], a2 = kmeans(Dn[ia], 8, trng)
    for b in range(len(C2[a])):
        ib = ia[a2 == b]; C3[(a, b)], _ = kmeans(Dn[ib], 8, trng) if len(ib) else (np.zeros((1, dim)), None)
def paths(V):
    out = np.zeros((len(V), 3), int)
    for i, v in enumerate(V):
        a = int(np.argmax(C1 @ v)); b = int(np.argmax(C2[a] @ v)); c = int(np.argmax(C3[(a, b)] @ v))
        out[i] = (a, b, c)
    return out

def make_set(rows, rng, noisy=False):
    V = Qn[rows]
    if noisy:
        g = norm(rng.standard_normal(V.shape)); V = norm(V + NEAR_SIGMA * g)
    return dict(rows=rows, q256=norm(V[:, :D]), base=V @ Dn.T, path=paths(V))

def hit1(S, rows):
    t = np.argmax(S, axis=1); return np.array([t[i] in R[n] for i, n in enumerate(rows)], float)
def rec10(S, rows):
    top = np.argsort(-S, axis=1)[:, :10]
    return np.array([sum(1 for x in top[i] if x in R[n]) / min(len(R[n]), 10) for i, n in enumerate(rows)])

def score(st, reg, L, cosgate):
    if not reg: return st["base"].copy(), np.zeros(len(st["rows"])), np.zeros(len(st["rows"]))
    K = np.array(list(reg.keys())); s = np.array([v[0] for v in reg.values()]); W = np.array([v[1] for v in reg.values()], float)
    dirs = norm(s)
    M = (K[None, :, :L] == st["path"][:, None, :L]).all(2) if L > 0 else np.ones((len(st["rows"]), len(K)), bool)
    G = M * W
    if cosgate: G = G * np.maximum(0.0, (st["q256"] @ dirs.T - THETA) / (1 - THETA))
    S = G.sum(1); tbar = (G @ dirs) / np.maximum(S, 1e-12)[:, None]
    al = CAP * S / (S + CC)
    return (1 - al)[:, None] * st["base"] + al[:, None] * (tbar @ D256.T), al, (S > 0).astype(float)

def seed_run(seed, L, cosgate):
    rng = np.random.default_rng(seed)
    perm = rng.permutation(NQ); A = perm[: NQ // 2]; Bq = perm[NQ // 2:]
    sets = {"rep": make_set(A, rng), "near": make_set(A, rng, True), "new": make_set(Bq, rng)}
    bh = {k: hit1(v["base"], v["rows"]) for k, v in sets.items()}; br = rec10(sets["new"]["base"], Bq)
    reg = {}
    for r in range(ROUNDS):
        sc, _, _ = score(sets["rep"], reg, L, cosgate)
        shown = np.argsort(-sc, axis=1)[:, :5]
        for i, n in enumerate(A):
            if rng.random() > CLICK: continue
            rs = [int(d) for d in shown[i] if d in R[n]]
            d = rs[0] if rs and rng.random() > NOISE else int(rng.choice(shown[i]))
            key = tuple(int(x) for x in sets["rep"]["path"][i])
            u = D256[d].astype(np.float64)
            if key in reg: reg[key][0] += u; reg[key][1] += 1
            else: reg[key] = [u.copy(), 1]
    res = {}
    for k, st in sets.items():
        sc, al, cov = score(st, reg, L, cosgate)
        res[k] = (al.mean(), cov.mean(), (hit1(sc, st["rows"]) - bh[k]).mean())
    res["new_rec"] = (rec10(score(sets["new"], reg, L, cosgate)[0], Bq) - br).mean()
    res["n"] = len(reg)
    return res

print(f"theta256 p99 = {THETA:.3f}; totem keys are 3-letter paths (max 512 cells)")
print(f"{'L':>2} {'gate':>6} | {'#key':>4} | {'rep cov':>7} {'rep d h1':>9} | {'near cov':>8} {'near d h1':>9} | "
      f"{'new cov':>7} {'new a':>6} {'new d h1':>9} {'new d rec':>9}")
for L, cg in ((0, True), (1, False), (2, False), (3, False), (1, True), (2, True), (3, True)):
    rs = [seed_run(s, L, cg) for s in range(SEEDS)]
    m = lambda f: np.mean([f(r) for r in rs])
    print(f"{L:2d} {'cos' if cg else 'prefix':>6} | {m(lambda r: r['n']):4.0f} | "
          f"{m(lambda r: r['rep'][1]):7.2f} {m(lambda r: r['rep'][2]):+9.3f} | "
          f"{m(lambda r: r['near'][1]):8.2f} {m(lambda r: r['near'][2]):+9.3f} | "
          f"{m(lambda r: r['new'][1]):7.2f} {m(lambda r: r['new'][0]):6.4f} {m(lambda r: r['new'][2]):+9.3f} {m(lambda r: r['new_rec']):+9.3f}")
