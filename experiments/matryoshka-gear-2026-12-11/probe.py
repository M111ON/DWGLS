"""Matryoshka gear probe (2026-12-11)

Question: can a small-dim embedding act as a cheap GEAR that shortlists for the
full-dim one, instead of being an independent lossy index?

Data: the fresh SciFact vectors already in this repo
(experiments/ann-vs-spanning-2026-12-10/build: docs.f32, queries.f32, meta.json
with BEIR qrels). nomic-embed-text-v2-moe is Matryoshka-trained (768/512/256).

Measured:
  1. recall@10 of each truncation 128 / 256 / 512 / 768 (prefix + L2 renormalise)
  2. gear: shortlist B by dim 256, rescore those B at 768, recall@10 vs B
  3. nesting: overlap of top-10 at 256 with top-10 at 768
Nothing is written.
"""
import json
import os

import numpy as np

B = r"I:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10\build"
meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
dim = meta["dim"]
did2i = {d: i for i, d in enumerate(meta["doc_ids"])}
docs = np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim)
qv = np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim)
qidx_all = [i for i, r in enumerate(meta["rel"]) if r]
def relset(qi):
    return {int(x) for x in meta["rel"][qi] if 0 <= int(x) < docs.shape[0]}
qidx = [qi for qi in qidx_all if relset(qi)]
print(f"docs {docs.shape}  queries-with-qrels {len(qidx)} (dropped {len(qidx_all)-len(qidx)} with no doc id in the index)  dim {dim}")

def norm(X):
    return X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)

def recall_at10(orders):
    out = []
    for n, qi in enumerate(qidx):
        rel = relset(qi)
        got = orders[n][:10]
        out.append(sum(1 for x in got if x in rel) / min(len(rel), 10))
    return float(np.mean(out))

def topk_order(S, k):
    return np.argsort(-S, axis=0)[:k].T          # (Q, k)

dqn = norm(qv[qidx])
Scores = {}
for d in (128, 256, 512, 768):
    Scores[d] = norm(docs[:, :d]) @ norm(dqn[:, :d]).T
    print(f"truncate d={d:3d}: recall@10 = {recall_at10(topk_order(Scores[d], 10)):.4f}")

print("\ngear: shortlist by d=256, rescore at 768")
base768 = recall_at10(topk_order(Scores[768], 10))
print(f"  exact ceiling (d=768)          recall@10 = {base768:.4f}  scan 100%")
for Bk in (10, 20, 50, 100, 200, 500):
    cand = np.argsort(-Scores[256], axis=0)[:Bk].T            # (Q, B)
    orders = []
    for n in range(len(qidx)):
        c = cand[n]
        orders.append(c[np.argsort(-Scores[768][c, n])])
    print(f"  shortlist B={Bk:4d} ({100.0*Bk/docs.shape[0]:5.2f}% scan) recall@10 = {recall_at10(orders):.4f}")

t10_256 = topk_order(Scores[256], 10)
t10_768 = topk_order(Scores[768], 10)
ov = np.mean([len(set(a) & set(b)) / 10 for a, b in zip(t10_256, t10_768)])
in100 = np.mean([len(set(a) & set(b)) / 10 for a, b in zip(t10_768, topk_order(Scores[256], 100))])
print(f"\nnesting: |top10@256 ∩ top10@768| = {ov:.3f} · top10@768 inside top100@256 = {in100:.3f}")
