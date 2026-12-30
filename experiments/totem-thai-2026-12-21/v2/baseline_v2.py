"""baseline_v2.py - retrieval baseline on the harder v2 corpus.

recall@10 / MRR@10 at 768 and 256 (Matryoshka prefix, renormalised), plus
256 -> 768 rescore (B=100). Reported separately for the 300 originals and the
150 paraphrases.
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
qids = meta["query_ids"]


def recall_mrr(S, rows, k=10):
    top = np.argsort(-S, axis=1)[:, :k]
    rec, mrr = [], []
    for i, n in enumerate(rows):
        r = rel[n]
        hits = [x for x in top[i] if x in r]
        rec.append(len(hits) / min(len(r), k))
        mrr.append(1.0 / (np.where(np.isin(top[i], list(r)))[0][0] + 1) if hits else 0.0)
    return float(np.mean(rec)), float(np.mean(mrr))


groups = {"original": [i for i, q in enumerate(qids) if not q.startswith("p")],
          "paraphrase": [i for i, q in enumerate(qids) if q.startswith("p")]}
out = {}
for gname, rows in groups.items():
    print(f"\n[{gname}] n={len(rows)}")
    print(f"{'dims':>5} {'recall@10':>10} {'MRR@10':>8}")
    out[gname] = {}
    for d in (768, 256):
        Dd, Qd = norm(docs[:, :d]), norm(qv[rows][:, :d])
        r, m = recall_mrr(Qd @ Dd.T, rows)
        out[gname][d] = (r, m)
        print(f"{d:5d} {r:10.4f} {m:8.4f}")
    D256, Q256, D768, Q768 = norm(docs[:, :256]), norm(qv[rows][:, :256]), norm(docs), norm(qv[rows])
    S256 = Q256 @ D256.T
    Sf = np.full(S256.shape, -np.inf, dtype=np.float32)
    for i in range(len(rows)):
        cand = np.argsort(-S256[i])[:100]
        Sf[i, cand] = Q768[i] @ D768[cand].T
    r, m = recall_mrr(Sf, rows)
    out[gname]["256->768"] = (r, m)
    print(f"{'256->768':>5} {r:10.4f} {m:8.4f}")
json.dump({g: {str(k): v for k, v in d.items()} for g, d in out.items()},
          open(os.path.join(B, "baseline_results.json"), "w"), indent=1)
