"""Path-address probe on Thai MIRACL docs: K=512 anchors, best-first walk.

Reuses the walk-in-spanning recipe (Lloyd k-means on doc vectors, kNN(6)+MST
anchor graph, best-first walk from the query's nearest anchor).
Similar queries = real query pairs that share at least one relevant document
(no synthetic noise).
"""
import heapq
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "build")
K = 512
KNN = 6
ITERS = 10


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


def walk_best(adj, entry, dist):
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


def main():
    meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
    dim = meta["dim"]
    D = norm(np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim))
    Q = norm(np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim))
    rel = {}
    for qi, r in enumerate(meta["rel"]):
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
        print("lloyd", it + 1, flush=True)
    C = norm(C)
    np.save(os.path.join(HERE, "anchors_thai_k512.npy"), C)

    dist = np.linalg.norm(Qn[:, None, :] - C[None, :, :], axis=-1)
    entry = dist.argmin(1)
    edges0 = knn_edges(C, KNN) | mst_edges(C)
    adj = adj_list(K, edges0)
    print("K=%d edges=%d" % (K, len(edges0)), flush=True)

    paths = [walk_best(adj, int(entry[n]), dist[n]) for n in range(len(qidx))]

    # real similar pairs: share a relevant doc
    pos = {qi: n for n, qi in enumerate(qidx)}
    pairs = set()
    bydoc = {}
    for qi in qidx:
        for d in rel[qi]:
            bydoc.setdefault(d, []).append(qi)
    for g in bydoc.values():
        for a in range(len(g)):
            for b in range(a + 1, len(g)):
                pairs.add((min(g[a], g[b]), max(g[a], g[b])))
    print("similar pairs:", len(pairs), "queries in pairs:",
          len({x for p in pairs for x in p}), flush=True)

    lcp = []
    end_in_2 = []
    end_in_3 = []
    for a, b in pairs:
        pa, pb = paths[pos[a]], paths[pos[b]]
        L = 0
        while L < 3 and pa[L] == pb[L]:
            L += 1
        lcp.append(L)
        end_in_2.append(pb[0] in pa[:2] or pa[0] in pb[:2])
        end_in_3.append(pb[0] in pa[:3] or pa[0] in pb[:3])
    lcp = np.array(lcp)
    n = len(lcp)
    lines = []
    lines.append("K=512 anchors from Thai docs; similar pairs = share a relevant doc (n=%d)" % n)
    for L in (1, 2, 3):
        lines.append("prefix L=%d agree: %.3f" % (L, float((lcp >= L).mean())))
    lines.append("back-off (L=3 else L=2): %.3f" % float(((lcp >= 3) | (lcp == 2)).mean()))
    lines.append("back-off (L=3 else L=2 else L=1): %.3f" % float((lcp >= 1).mean()))
    lines.append("end bucket in other's L=2 prefix: %.3f" % float(np.mean(end_in_2)))
    lines.append("end bucket in other's L=3 prefix: %.3f" % float(np.mean(end_in_3)))
    lines.append("LCP histogram: " + ", ".join("L%d=%d" % (L, int((lcp == L).sum())) for L in (0, 1, 2, 3)))
    txt = "\n".join(lines)
    print(txt)
    with open(os.path.join(HERE, "path_prefix_results.txt"), "w", encoding="utf-8") as f:
        f.write(txt + "\n")


if __name__ == "__main__":
    main()
