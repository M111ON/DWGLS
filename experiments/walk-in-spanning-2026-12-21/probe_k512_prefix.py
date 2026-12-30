"""K=512 path-address probe (2026-12-21)

Phase 1 of PLAN-2026-12-21. The K=64 anchor graph has diameter 4, so hop
counts mean nothing; this trains K=512 centroids on the same SciFact docs and
asks whether the PATH (best-first walk from the query) is a usable address.

Measured
  1. recall@10 by visited buckets m = 1..512, flat vs best-first vs BFS
  2. steps to the bucket of the true top-1 doc (now with resolution)
  3. path prefix as address: a near-repeat query (cos ~0.9) - does its L=3
     prefix agree with the clean one, does it land on the same END bucket,
     and is the clean END inside the L=2 prefix (one back-off step)?
Nothing is written.
"""
import json
import os
import sys

import numpy as np

B = sys.argv[1] if len(sys.argv) > 1 else r"D:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10\build"
K = int(sys.argv[2]) if len(sys.argv) > 2 else 512
KNN = 6
ITERS = 10
MS = (1, 2, 4, 8, 16, 32, 64, 128, 256, 512)
SEEDS = 5
COS = 0.9


def norm(X):
    return X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)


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


def walk_bfs(adj, entry):
    seen = {entry}
    q = [entry]
    out = []
    while q:
        u = q.pop(0)
        out.append(u)
        for v in adj[u]:
            if v not in seen:
                seen.add(v)
                q.append(v)
    return out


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


meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
dim = meta["dim"]
D = norm(np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim))
Q = norm(np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim))
rel = {}
for qi, r in enumerate(meta["rel"]):
    if r:
        s = {int(x) for x in r if 0 <= int(x) < D.shape[0]}
        if s:
            rel[qi] = s
qidx = sorted(rel)
Qn = Q[qidx]

rng = np.random.default_rng(7)
C = D[rng.choice(D.shape[0], K, replace=False)].copy()
for it in range(ITERS):
    lab = (2 * (D @ C.T) - (C * C).sum(1)[None, :]).argmax(1)
    for b in range(K):
        m = lab == b
        if m.any():
            C[b] = D[m].mean(0)
C = norm(C)
print(f"K={K} trained {ITERS} Lloyd steps on {D.shape[0]} docs, dim {dim}")

label = (2 * (D @ C.T) - (C * C).sum(1)[None, :]).argmax(1)
dist = np.linalg.norm(Qn[:, None, :] - C[None, :, :], axis=-1)
entry = dist.argmin(1)
dcm = np.linalg.norm(C - C.mean(0), axis=1)
root = int(dcm.argmin())
edges0 = knn_edges(C, KNN) | mst_edges(C)
adj = adj_list(K, edges0)
members = [np.where(label == b)[0] for b in range(K)]
sizes = np.array([len(m) for m in members])
print(f"graph edges {len(edges0)}  onion root {root}  bucket sizes min {sizes.min()} "
      f"mean {sizes.mean():.1f} max {sizes.max()}")


def recall(orders, m):
    out = []
    for n, qi in enumerate(qidx):
        vis = orders[n][:m]
        cand = np.concatenate([members[b] for b in vis]) if vis else np.array([], int)
        if cand.size == 0:
            out.append(0.0)
            continue
        s = D[cand] @ Qn[n]
        top = cand[np.argsort(-s)[:10]]
        r = rel[qi]
        out.append(sum(1 for x in top if x in r) / min(len(r), 10))
    return float(np.mean(out))


orders = {
    "flat": [list(np.argsort(dist[n])) for n in range(len(qidx))],
    "best": [walk_best(adj, int(entry[n]), dist[n]) for n in range(len(qidx))],
    "bfs": [walk_bfs(adj, int(entry[n])) for n in range(len(qidx))],
}
print("\n1) recall@10 by visited buckets")
print(f"  {'m':>4} {'flat':>7} {'best':>7} {'bfs':>7}")
for m in MS:
    print(f"  {m:4d} {recall(orders['flat'], m):7.4f} {recall(orders['best'], m):7.4f} "
          f"{recall(orders['bfs'], m):7.4f}")

print("\n2) steps to the bucket of the true top-1 doc")
t1 = np.argmax(D @ Qn.T, axis=0)
tb = label[t1]
for name in ("flat", "best", "bfs"):
    pos = [orders[name][n].index(int(tb[n])) for n in range(len(qidx))]
    print(f"  {name:5s} mean {np.mean(pos):6.2f}  p95 {np.percentile(pos, 95):5.0f}  max {max(pos)}")

print(f"\n3) path prefix as address (near repeat, cos {COS}, {SEEDS} seeds)")
stats = {"L3 same": 0, "END same": 0, "END in L2": 0, "END in L3": 0, "n": 0}
for seed in range(SEEDS):
    r2 = np.random.default_rng(100 + seed)
    noise = r2.standard_normal(Qn.shape).astype(np.float32)
    # make cos(q, q+n) = COS: n orthogonal to q with |n| = sqrt(1/COS^2 - 1)
    noise -= (noise * Qn).sum(1, keepdims=True) * Qn
    noise = norm(noise) * np.sqrt(1 / COS ** 2 - 1)
    Qp = norm(Qn + noise)
    d2 = np.linalg.norm(Qp[:, None, :] - C[None, :, :], axis=-1)
    e2 = d2.argmin(1)
    for n in range(len(qidx)):
        p0 = walk_best(adj, int(entry[n]), dist[n])
        p1 = walk_best(adj, int(e2[n]), d2[n])
        end = int(tb[n])
        stats["n"] += 1
        stats["L3 same"] += p0[:3] == p1[:3]
        stats["END same"] += p1.index(end) == p0.index(end)
        stats["END in L2"] += end in p1[:2]
        stats["END in L3"] += end in p1[:3]
n = stats["n"]
for key in ("L3 same", "END same", "END in L2", "END in L3"):
    print(f"  {key:9s}: {stats[key] / n:.3f}")
print(f"  clean END step mean {np.mean([orders['best'][n].index(int(tb[n])) for n in range(len(qidx))]):.1f}")
