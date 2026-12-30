"""Walk-in vs map-first routing on the real anchor table (2026-12-21)

Owner point: the system must WALK IN first and create the path, then map the
database, otherwise the numbers differ a lot. This probe measures that order
directly on SciFact vectors with the real memcore anchor file.

Data
  docs / queries / qrels : experiments/ann-vs-spanning-2026-12-10/build
  anchors                : kv_anchors.bin (K=64, dim=768, ANCR header)

Orders compared for the same query (candidate set = members of visited buckets)
  flat      map-first: rank all buckets by centroid distance, take m
  bfs       walk-in: BFS on the onion tree from the query's entry bucket
  best      walk-in: best-first (heap by distance) on the same tree
  dfs       walk-in: DFS from the entry bucket

Measured
  1. recall@10 after m visited buckets, m = 1..64, and multiply-adds
     (m*768 routing + candidates*768 rescore)
  2. steps to the bucket of the true top-1 doc (mean / p95)
  3. bonds: extra tree edges from bucket pairs that co-occur in baseline top-10
     (a stand-in for the totem registry) - steps to the true bucket after them
Nothing is written.
"""
import json
import os
import sys

import numpy as np

B = sys.argv[1] if len(sys.argv) > 1 else r"D:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10\build"
A = sys.argv[2] if len(sys.argv) > 2 else r"D:\tools\ann\data\memcore\kv_anchors.bin"
KNN = 6
MS = (1, 2, 4, 8, 16, 32, 64)


def norm(X):
    return X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)


def load_anchors(path):
    hdr = np.fromfile(path, dtype=np.uint32, count=5)
    assert hdr[0] == 0x414E4352, hex(int(hdr[0]))
    K, dim, ntr = int(hdr[1]), int(hdr[2]), int(hdr[3])
    C = np.fromfile(path, dtype=np.float32, offset=20).reshape(K, dim)
    return C, K, dim, ntr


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


def onion_tree(adj, root):
    n = len(adj)
    par = [-1] * n
    order = []
    seen = [False] * n
    seen[root] = True
    q = [root]
    while q:
        u = q.pop(0)
        order.append(u)
        for v in adj[u]:
            if not seen[v]:
                seen[v] = True
                par[v] = u
                q.append(v)
    return par, order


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


def walk_dfs(adj, entry):
    seen = {entry}
    st = [entry]
    out = []
    while st:
        u = st.pop()
        out.append(u)
        for v in reversed(adj[u]):
            if v not in seen:
                seen.add(v)
                st.append(v)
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
C, K, cdim, ntr = load_anchors(A)
C = C[:, :dim]
print(f"docs {D.shape} anchors K={K} dim={cdim} ntrained={ntr} queries {len(qidx)}")

dist = np.linalg.norm(Qn[:, None, :] - C[None, :, :], axis=-1)      # (Q,K)
entry = dist.argmin(axis=1)
label = (2 * (D @ C.T) - (C * C).sum(1)[None, :]).argmax(axis=1)
dcm = np.linalg.norm(C - C.mean(0), axis=1)
root = int(dcm.argmin())
edges0 = knn_edges(C, KNN) | mst_edges(C)
adj = adj_list(K, edges0)
par, order = onion_tree(adj, root)
print(f"graph kNN{KNN}+MST edges {len(edges0)}  onion root {root}")

members = [np.where(label == b)[0] for b in range(K)]
print("bucket sizes: min %d mean %.1f max %d" % (min(len(m) for m in members),
                                                np.mean([len(m) for m in members]),
                                                max(len(m) for m in members)))


def recall(order, m):
    out = []
    for n, qi in enumerate(qidx):
        vis = order[n][:m]
        cand = np.concatenate([members[b] for b in vis]) if vis else np.array([], dtype=int)
        if cand.size == 0:
            out.append(0.0)
            continue
        s = D[cand] @ Qn[n]
        top = cand[np.argsort(-s)[:10]]
        r = rel[qi]
        out.append(sum(1 for x in top if x in r) / min(len(r), 10))
    return float(np.mean(out))


def ma(order, m):
    tot = 0.0
    for vis in order[:]:
        nb = sum(len(members[b]) for b in vis[:m])
        tot += m * dim + nb * dim
    return tot / len(qidx)


orders = {}
for name in ("flat", "bfs", "best", "dfs"):
    rows = []
    for n in range(len(qidx)):
        if name == "flat":
            rows.append(list(np.argsort(dist[n])))
        elif name == "bfs":
            rows.append(walk_bfs(adj, int(entry[n])))
        elif name == "best":
            rows.append(walk_best(adj, int(entry[n]), dist[n]))
        else:
            rows.append(walk_dfs(adj, int(entry[n])))
    orders[name] = rows

print("\n1) recall@10 after m visited buckets")
print(f"  {'m':>3} {'flat':>7} {'bfs':>7} {'best':>7} {'dfs':>7}   MA(flat) MA(best)")
for m in MS:
    vals = {k: recall(v, m) for k, v in orders.items()}
    print(f"  {m:3d} {vals['flat']:7.4f} {vals['bfs']:7.4f} {vals['best']:7.4f} "
          f"{vals['dfs']:7.4f}   {ma(orders['flat'], m):9.0f} {ma(orders['best'], m):7.0f}")

print("\n2) steps to the bucket of the true top-1 doc")
t1 = np.argmax(D @ Qn.T, axis=0)[:len(qidx)]      # top-1 doc per query
tb = label[t1]
for name, rows in orders.items():
    pos = [rows[n].index(int(tb[n])) for n in range(len(qidx))]
    print(f"  {name:5s} mean {np.mean(pos):6.2f}  p95 {np.percentile(pos, 95):5.0f}  max {max(pos)}")

print("\n3) bonds from co-occurring buckets (baseline top-10, count>=5)")
pairs = {}
for n, qi in enumerate(qidx):
    top = np.argsort(-(D @ Qn[n]))[:10]
    bs = sorted(set(label[top]))
    for i in range(len(bs)):
        for j in range(i + 1, len(bs)):
            pairs[(bs[i], bs[j])] = pairs.get((bs[i], bs[j]), 0) + 1
bonds = {p for p, c in pairs.items() if c >= 5}
print(f"  bonds kept {len(bonds)} (of {len(pairs)})")
adj2 = adj_list(K, edges0 | bonds)
rows = [walk_bfs(adj2, int(entry[n])) for n in range(len(qidx))]
pos = [rows[n].index(int(tb[n])) for n in range(len(qidx))]
print(f"  bfs+bonds steps to true bucket: mean {np.mean(pos):6.2f} p95 {np.percentile(pos, 95):5.0f}")
for m in (1, 2, 4, 8):
    print(f"  recall@{m} buckets with bonds: {recall(rows, m):.4f}  "
          f"(without: {recall(orders['bfs'], m):.4f})")

print("\n4) walk created at 256-d, candidates rescored at 768-d")
C256 = norm(C[:, :256])
Q256 = norm(Qn[:, :256])
dist256 = np.linalg.norm(Q256[:, None, :] - C256[None, :, :], axis=-1)
entry256 = dist256.argmin(axis=1)
rows256_bfs = [walk_bfs(adj, int(entry256[n])) for n in range(len(qidx))]
rows256_best = [walk_best(adj, int(entry256[n]), dist256[n]) for n in range(len(qidx))]
rows256_flat = [list(np.argsort(dist256[n])) for n in range(len(qidx))]
same = float(np.mean(entry256 == entry))
print(f"  256-d entry == 768-d entry: {same:.3f}")
print(f"  {'m':>3} {'flat256':>7} {'best256':>7} {'bfs256':>7}")
for m in MS:
    print(f"  {m:3d} {recall(rows256_flat, m):7.4f} {recall(rows256_best, m):7.4f} "
          f"{recall(rows256_bfs, m):7.4f}")
