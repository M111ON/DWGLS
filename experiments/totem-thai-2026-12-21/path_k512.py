"""path_k512.py - Thai K=512 anchor path on the MIRACL subset (step 4).

Trains 512 centroids on the Thai doc vectors, builds the kNN+MST graph, and for
every query walks best-first by query distance (same as walk-in-spanning-2026-12-21).
Then, for query groups that share a relevant document ("similar"), measures how
often the L=1/2/3 path prefix agrees, and how often the other query's end bucket
is inside the first L buckets (back-off / sibling lookup).
Nothing is written except path_results.json.
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "build")
K = 512
KNN = 6
ITERS = 10
norm = lambda X: X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)

meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
dim = meta["dim"]
D = norm(np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim))
Q = norm(np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim))
rel = [set(int(x) for x in r) for r in meta["rel"]]
qidx = [i for i, r in enumerate(rel) if r]
Qn = Q[qidx]
R = [rel[i] for i in qidx]


def knn_edges(C, k):
    d = ((C[:, None, :] - C[None, :, :]) ** 2).sum(-1)
    np.fill_diagonal(d, np.inf)
    nbr = np.argsort(d, axis=1)[:, :k]
    return {(min(i, j), max(i, j)) for i in range(len(C)) for j in nbr[i]}


def mst_edges(C):
    n = len(C)
    d = ((C[:, None, :] - C[None, :, :]) ** 2).sum(-1)
    edges = sorted((d[i, j], i, j) for i in range(n) for j in range(i + 1, n))
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    out = set()
    for w, i, j in edges:
        a, b = find(i), find(j)
        if a != b:
            parent[a] = b
            out.add((i, j))
            if len(out) == n - 1:
                break
    return out


def adj_list(n, edges):
    adj = [[] for _ in range(n)]
    for i, j in edges:
        adj[i].append(j)
        adj[j].append(i)
    return [sorted(a) for a in adj]


def walk_best(adj, entry, dist):
    import heapq
    seen = {entry}
    h = [(dist[entry], entry)]
    out = []
    while h:
        _, u = heapq.heappop(h)
        out.append(u)
        for v in adj[u]:
            if v not in seen:
                seen.add(v)
                heapq.heappush(h, (dist[v], v))
    return out


rng = np.random.default_rng(7)
C = D[rng.choice(D.shape[0], K, replace=False)].copy()
for it in range(ITERS):
    lab = (2 * (D @ C.T) - (C * C).sum(1)[None, :]).argmax(1)
    for b in range(K):
        m = lab == b
        if m.any():
            C[b] = D[m].mean(0)
    print("kmeans", it + 1, "/", ITERS, flush=True)
C = norm(C)
edges = knn_edges(C, KNN) | mst_edges(C)
adj = adj_list(K, edges)
dist = np.linalg.norm(Qn[:, None, :] - C[None, :, :], axis=-1)
entry = dist.argmin(1)
paths = [walk_best(adj, int(entry[n]), dist[n]) for n in range(len(qidx))]

# the true end bucket = bucket of the top-1 doc
top1 = np.argmax(D @ Qn.T, axis=0)
label = (2 * (D @ C.T) - (C * C).sum(1)[None, :]).argmax(1)
true_bucket = label[top1]
end_step = np.array([paths[n].index(int(true_bucket[n])) for n in range(len(qidx))])

# groups of queries sharing a relevant document
by_doc = {}
for n, r in enumerate(R):
    for d in r:
        by_doc.setdefault(d, []).append(n)
pairs = []
for g in by_doc.values():
    for i in range(len(g)):
        for j in range(i + 1, len(g)):
            pairs.append((g[i], g[j]))

res = {"K": K, "n_queries": len(qidx), "n_similar_pairs": len(pairs),
       "end_step_mean": float(end_step.mean()), "end_step_p95": float(np.percentile(end_step, 95))}
np.save(os.path.join(B, "paths.npy"), np.array([p[:16] for p in paths], dtype=np.int32))
np.save(os.path.join(B, "true_bucket.npy"), true_bucket.astype(np.int32))
np.save(os.path.join(B, "centroids.npy"), C)
print("similar pairs (share a relevant doc):", len(pairs))
for L in (1, 2, 3):
    same = 0
    backoff = 0
    for a, b in pairs:
        same += paths[a][:L] == paths[b][:L]
        # back-off: the other query's true end bucket is inside the first L visited
        backoff += int(true_bucket[b]) in paths[a][:L] or int(true_bucket[a]) in paths[b][:L]
    res[f"L{L}_same"] = same / max(len(pairs), 1)
    res[f"L{L}_backoff"] = backoff / max(len(pairs), 1)
    print(f"L={L}: prefix same {same / max(len(pairs), 1):.3f}  end-in-first-L {backoff / max(len(pairs), 1):.3f}")
print(f"clean end-bucket step: mean {end_step.mean():.1f} p95 {np.percentile(end_step, 95):.0f}")
json.dump(res, open(os.path.join(B, "path_results.json"), "w"), indent=1)
