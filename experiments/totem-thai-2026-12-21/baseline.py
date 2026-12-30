"""baseline.py - nomic Thai retrieval baseline on the MIRACL Thai subset.

recall@10 and MRR@10 at the Matryoshka prefixes 768/512/256/128 (renormalised),
plus a 256-d shortlist of B=100 rescored at 768-d.
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "build")
norm = lambda X: X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)
meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
dim = meta["dim"]
docs = np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim)
qv = np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim)
rel = [set(int(x) for x in r) for r in meta["rel"]]
qidx = [i for i, r in enumerate(rel) if r]
R = [rel[i] for i in qidx]


def recall_mrr(S, rows, k=10):
    top = np.argsort(-S, axis=1)[:, :k]
    rec, mrr = [], []
    for i, n in enumerate(rows):
        r = R[n]
        hits = [x for x in top[i] if x in r]
        rec.append(len(hits) / min(len(r), k))
        rr = 1.0 / (np.where(np.isin(top[i], list(r)))[0][0] + 1) if hits else 0.0
        mrr.append(rr)
    return float(np.mean(rec)), float(np.mean(mrr))


rows_all = list(range(len(qidx)))
out = {}
print(f"queries with qrels {len(qidx)}  docs {docs.shape[0]}  dim {dim}")
print(f"{'dims':>5} {'recall@10':>10} {'MRR@10':>8}")
for d in (768, 512, 256, 128):
    Dd = norm(docs[:, :d])
    Qd = norm(qv[qidx][:, :d])
    S = Qd @ Dd.T
    r, m = recall_mrr(S, rows_all)
    out[d] = (r, m)
    print(f"{d:5d} {r:10.4f} {m:8.4f}")

# 256 shortlist B=100 -> rescore at 768
D256, Q256 = norm(docs[:, :256]), norm(qv[qidx][:, :256])
D768, Q768 = norm(docs), norm(qv)
S256 = Q256 @ D256.T
Sf = np.full(S256.shape, -np.inf, dtype=np.float32)
for i in range(len(qidx)):
    cand = np.argsort(-S256[i])[:100]
    Sf[i, cand] = Q768[i] @ D768[cand].T
r, m = recall_mrr(Sf, rows_all)
out["256->768 B=100"] = (r, m)
print(f"{'256->768 B=100':>5} {r:10.4f} {m:8.4f}")

json.dump({str(k): v for k, v in out.items()},
          open(os.path.join(B, "baseline_results.json"), "w"), indent=1)
