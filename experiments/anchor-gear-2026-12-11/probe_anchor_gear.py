#!/usr/bin/env python3
"""
Anchor-gear probe on SciFact (2026-12-11).
- Data: experiments/ann-vs-spanning-2026-12-10/build (docs.f32, queries.f32, meta.json)
- SIFT1M not used (absent); we state this in the report.
- Hierarchical (IVF-like, K=64 coarse centroids, top-a route) on 768-d normalized vectors.
- (a) route in full 768-d to pick top-a clusters, rescore candidates in 768-d.
- (b) gear: route in low-d (256-d, Matryoshka trunc + renorm) to pick top-a clusters, rescore candidates in 768-d.
Recall@10 vs qrels, and multiply-add (MA) counts (per query averages).
"""
import json
import os
import time
import numpy as np

B = r"I:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10\build"
meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
dim = meta["dim"]
docs = np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim)
qv = np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim)

rel_list = meta["rel"]
qidx_all = [i for i, r in enumerate(rel_list) if r]


def relset(qi):
    return {int(x) for x in rel_list[qi] if 0 <= int(x) < docs.shape[0]}


qidx = [qi for qi in qidx_all if relset(qi)]
print(f"docs {docs.shape} queries_total {qv.shape[0]} queries_with_qrels {len(qidx)} (dropped {len(qidx_all)-len(qidx)}) dim {dim}")


def l2norm(X):
    nrm = np.linalg.norm(X, axis=-1, keepdims=True)
    return X / np.maximum(nrm, 1e-12)


docs_n = l2norm(docs)
qv_n = l2norm(qv)


def kmeans(X, K, iters=10, seed=42):
    n = X.shape[0]
    idx = np.linspace(0, n-1, K, dtype=int)
    C = X[idx].copy()
    for it in range(iters):
        sims = X @ C.T
        labels = np.argmax(sims, axis=1)
        Cnew = np.zeros_like(C)
        counts = np.bincount(labels, minlength=K)
        for k in range(K):
            if counts[k] == 0:
                Cnew[k] = C[k]
            else:
                Cnew[k] = X[labels == k].mean(axis=0)
        Cnew = l2norm(Cnew)
        if np.allclose(C, Cnew, atol=1e-6):
            break
        C = Cnew
    return C, labels


print("Training K=64 coarse centroids (768-d)...")
t0 = time.time()
C64_768, labels64 = kmeans(docs_n, 64, iters=15, seed=123)
print(f"done in {time.time()-t0:.1f}s")


def train_centroids_lowd(d, K=64):
    Dd = l2norm(docs_n[:, :d].copy())
    C = l2norm(docs_n[np.linspace(0, docs_n.shape[0]-1, K, dtype=int)][:, :d].copy())
    for it in range(15):
        sims = Dd @ C.T
        labels = np.argmax(sims, axis=1)
        Cnew = np.zeros_like(C)
        counts = np.bincount(labels, minlength=K)
        for k in range(K):
            if counts[k] == 0:
                Cnew[k] = C[k]
            else:
                Cnew[k] = Dd[labels == k].mean(axis=0)
        Cnew = l2norm(Cnew)
        if np.allclose(C, Cnew, atol=1e-6):
            break
        C = Cnew
    return C


print("Training centroids in 256-d for gear routing...")
C64_256 = train_centroids_lowd(256, K=64)


def recall_at10_from_orders(orders):
    out = []
    for n, qi in enumerate(qidx):
        rel = relset(qi)
        if not rel:
            continue
        got = orders[n][:10] if hasattr(orders[n], "__len__") else list(orders[n])[:10]
        out.append(sum(1 for x in got if x in rel) / min(len(rel), 10))
    return float(np.mean(out))


print("Computing exact baseline (768-d full scan)...")
S_exact = docs_n @ qv_n[qidx].T
order_exact = np.argsort(-S_exact, axis=0).T
r_exact = recall_at10_from_orders(order_exact)
print(f"Exact recall@10 (768-d) = {r_exact:.4f}")


def eval_ivf_route(route_d, a_list):
    Q = len(qidx)
    for a in a_list:
        total_ma = 0
        orders_list = []
        for qi_n, qi in enumerate(qidx):
            q = qv_n[qi]
            if route_d is None or route_d == 768:
                sims_c = C64_768 @ q
                total_ma += 64 * 768
            else:
                q_r = l2norm(q[:route_d].reshape(1, -1))[0]
                sims_c = C64_256 @ q_r
                total_ma += 64 * route_d
            topc = np.argsort(-sims_c)[:a]
            cand_mask = np.isin(labels64, topc)
            cand_idx = np.nonzero(cand_mask)[0]
            ncand = len(cand_idx)
            if ncand == 0:
                orders_list.append([])
                continue
            sims_cand = docs_n[cand_idx] @ q
            total_ma += ncand * 768
            topk_local = np.argsort(-sims_cand)[:10]
            orders_list.append(cand_idx[topk_local].tolist())
        r = recall_at10_from_orders([np.array(o) for o in orders_list])
        avg_ma = total_ma / Q
        pct = 100.0 * avg_ma / (docs.shape[0] * 768)
        print(f"  a={a:2d}: recall@10={r:.4f}, avg MA/query={avg_ma:.1f} (={pct:.2f}% of exact {docs.shape[0]*768:.0f})")


print("\n(a) Hierarchical IVF-64, route in 768-d, rescore candidates in 768-d:")
eval_ivf_route(route_d=768, a_list=[1, 2, 4, 8, 16, 32, 64])
print("\n(b) Gear: route in 256-d (trained centroids), rescore candidates in 768-d:")
eval_ivf_route(route_d=256, a_list=[1, 2, 4, 8, 16, 32, 64])
