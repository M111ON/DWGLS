"""path_v2.py - K=512 Thai anchor path on the harder v2 corpus.

Trains 512 centroids on the v2 docs, kNN+MST graph, best-first walk per query
(300 originals + 150 paraphrases). Measures, over the 150 (original, paraphrase)
pairs, L=1/2/3 prefix agreement and back-off (the other query's true end bucket
inside the first L visited). Saves paths.npy / true_bucket.npy / centroids.npy.
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "build")
K, KNN, ITERS = 512, 6, 10
norm = lambda X: X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)

meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
dim = meta["dim"]
D = norm(np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim))
Q = norm(np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim))
rel = [set(int(x) for x in r) for r in meta["rel"]]
qidx = [i for i, r in enumerate(rel) if r]
Qn = Q[qidx]
pairs = json.load(open(os.path.join(B, "similar_pairs.json"), encoding="utf-8"))
qid2n = {q: n for n, q in enumerate(meta["query_ids"])}
ppairs = [(qid2n[p["orig"]], qid2n[p["para"]]) for p in pairs]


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
adj = adj_list(K, knn_edges(C, KNN) | mst_edges(C))
dist = np.linalg.norm(Qn[:, None, :] - C[None, :, :], axis=-1)
paths = [walk_best(adj, int(dist[n].argmin()), dist[n]) for n in range(len(qidx))]
label = (2 * (D @ C.T) - (C * C).sum(1)[None, :]).argmax(1)
true_bucket = label[np.argmax(D @ Qn.T, axis=0)]
end_step = np.array([paths[n].index(int(true_bucket[n])) for n in range(len(qidx))])
np.save(os.path.join(B, "paths.npy"), np.array([p[:16] for p in paths], dtype=np.int32))
np.save(os.path.join(B, "true_bucket.npy"), true_bucket.astype(np.int32))
np.save(os.path.join(B, "centroids.npy"), C)

res = {"K": K, "n_queries": len(qidx), "n_pairs": len(ppairs),
       "end_step_mean": float(end_step.mean()), "end_step_p95": float(np.percentile(end_step, 95))}
print("pairs", len(ppairs))
for L in (1, 2, 3):
    same = sum(paths[a][:L] == paths[b][:L] for a, b in ppairs)
    back = sum(int(true_bucket[b]) in paths[a][:L] or int(true_bucket[a]) in paths[b][:L]
               for a, b in ppairs)
    res[f"L{L}_same"] = same / len(ppairs)
    res[f"L{L}_backoff"] = back / len(ppairs)
    print(f"L={L}: prefix same {same / len(ppairs):.3f}  end-in-first-L {back / len(ppairs):.3f}")
print(f"clean end-bucket step: mean {end_step.mean():.1f} p95 {np.percentile(end_step, 95):.0f}")
json.dump(res, open(os.path.join(B, "path_results.json"), "w"), indent=1)
