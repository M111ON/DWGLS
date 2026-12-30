"""totem_v2.py - totem acceptance loop on the harder Thai v2 corpus.

Protocol as v1 / accept_loop.py: 3 rounds, click 0.8, wrong feedback 0.3,
cap 1/16, c 0.5, 5 seeds, 256-d totems, score-level mixing.
Sets: repeat (build originals), similar (paraphrases of the build originals),
new (held-out originals). Arms: flat cosine gate p99, prefix L3 + back-off 3->2->1.
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "build")
D, CAP, CC, CLICK, NOISE, ROUNDS, SEEDS = 256, 1 / 16, 0.5, 0.8, 0.3, 3, 5
norm = lambda X: X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)

meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
dim = meta["dim"]
docs = np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim)
qv = np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim)
rel = [set(int(x) for x in r) for r in meta["rel"]]
qids = meta["query_ids"]
paths = np.load(os.path.join(B, "paths.npy"))
NQ, ND = len(qids), docs.shape[0]
Dn, Qn = norm(docs), norm(qv)
D256, Q256 = norm(docs[:, :D]), norm(qv[:, :D])
base = Qn @ Dn.T
cos256 = Q256 @ D256.T
nonrel = np.ones_like(cos256, dtype=bool)
for n in range(NQ):
    nonrel[n, list(rel[n])] = False
THETA = float(np.percentile(cos256[nonrel], 99))

orig = [i for i, q in enumerate(qids) if not q.startswith("p")]
para_of = {q[1:]: i for i, q in enumerate(qids) if q.startswith("p")}
pairs = json.load(open(os.path.join(B, "similar_pairs.json"), encoding="utf-8"))
qid2n = {q: n for n, q in enumerate(qids)}


def hit1(S, rows):
    t = np.argmax(S, axis=1)
    return np.array([t[i] in rel[n] for i, n in enumerate(rows)], float)


def rec10(S, rows):
    top = np.argsort(-S, axis=1)[:, :10]
    return np.array([sum(1 for x in top[i] if x in rel[n]) / min(len(rel[n]), 10)
                     for i, n in enumerate(rows)])


def score(rows, reg, arm):
    S = np.zeros(len(rows))
    T = np.zeros((len(rows), D))
    keys = list(reg.keys())
    for i, n in enumerate(rows):
        num = np.zeros(D)
        den = 0.0
        if arm == "flat":
            for k in keys:
                s, W = reg[k]
                d = norm(s[None])[0]
                g = max(0.0, (Q256[n] @ d - THETA) / (1 - THETA)) * W
                if g > 0:
                    num += g * d
                    den += g
        else:
            L = 0
            for l in (3, 2, 1):
                if any(tuple(paths[n][:l]) == k[:l] for k in keys):
                    L = l
                    break
            if L:
                for k in keys:
                    if tuple(paths[n][:L]) == k[:L]:
                        s, W = reg[k]
                        num += W * norm(s[None])[0]
                        den += W
        if den > 0:
            S[i] = den
            T[i] = num / den
    al = CAP * S / (S + CC)
    return (1 - al)[:, None] * base[rows] + al[:, None] * (T @ D256.T), al, (S > 0).astype(float)


def seed_run(seed, arm):
    rng = np.random.default_rng(seed)
    perm = rng.permutation(len(orig))
    A = np.array([orig[i] for i in perm[: len(orig) // 2]])
    Bq = np.array([orig[i] for i in perm[len(orig) // 2:]])
    sim = np.array([para_of[qids[a]] for a in A if qids[a] in para_of], int)
    sets = {"repeat": A, "similar": sim, "new": Bq}
    bh = {k: hit1(base[v], v) for k, v in sets.items()}
    br = {k: rec10(base[v], v) for k, v in sets.items()}
    reg = {}
    amax = 0.0
    for r in range(ROUNDS):
        sc, _, _ = score(A, reg, arm)
        shown = np.argsort(-sc, axis=1)[:, :5]
        for i, n in enumerate(A):
            if rng.random() > CLICK:
                continue
            rs = [int(d) for d in shown[i] if d in rel[n]]
            d = rs[0] if rs and rng.random() > NOISE else int(rng.choice(shown[i]))
            key = (d,) if arm == "flat" else tuple(int(x) for x in paths[n][:3])
            u = D256[d].astype(np.float64)
            if key in reg:
                reg[key][0] += u
                reg[key][1] += 1
            else:
                reg[key] = [u.copy(), 1]
        sc, al, _ = score(A, reg, arm)
        amax = max(amax, float(al.max()))
    out = {"n_totems": len(reg), "alpha_max": amax}
    for k, v in sets.items():
        sc, al, cov = score(v, reg, arm)
        out[k] = dict(d_h1=float((hit1(sc, v) - bh[k]).mean()),
                      d_rec=float((rec10(sc, v) - br[k]).mean()),
                      alpha=float(al.mean()), cov=float(cov.mean()), n=len(v))
    return out


results = {}
for arm in ("flat", "prefix"):
    runs = [seed_run(s, arm) for s in range(SEEDS)]
    results[arm] = runs
    print(f"\n### arm {arm} (theta p99 {THETA:.3f})")
    print(f"{'set':>8} {'n':>5} {'cov':>5} {'alpha':>6} {'d top1':>16} {'d rec@10':>16}")
    for k in ("repeat", "similar", "new"):
        g = lambda f: np.array([f(run[k]) for run in runs])
        print(f"{k:>8} {g(lambda x: x['n']).mean():5.1f} {g(lambda x: x['cov']).mean():5.2f} "
              f"{g(lambda x: x['alpha']).mean():6.4f} "
              f"{g(lambda x: x['d_h1']).mean():+.3f}+-{g(lambda x: x['d_h1']).std():.3f} "
              f"{g(lambda x: x['d_rec']).mean():+.3f}+-{g(lambda x: x['d_rec']).std():.3f}")
    print(f"  totems/seed {np.mean([r['n_totems'] for r in runs]):.0f}  "
          f"alpha max {max(r['alpha_max'] for r in runs):.5f}  cap {CAP:.5f}")
json.dump(results, open(os.path.join(HERE, "totem_results.json"), "w"), indent=1)
