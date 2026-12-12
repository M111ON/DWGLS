#!/usr/bin/env python3
"""nomic_dim_probe.py - the same text embedded at different output widths.

Any Matryoshka embedder (nomic-embed-text-v2-moe 768/512/256, Qwen3-Embedding
0.6B at its own width): the first d dims of the full vector are a valid d-d
embedding after re-normalisation. This probe asks how much actually changes
when you cut:

  1. does the sidecar itself honour a `dimensions` request field?
  2. per word: how much of the unit vector survives the cut
  3. ranking: does the nearest neighbour of each word stay the same?
     (top-1 agreement and top-5 overlap over the whole word set)
  4. a width sweep down to 1/24 of the model's width

    EMBED_URL=http://127.0.0.1:18096 python nomic_dim_probe.py
"""
import json
import os
import urllib.request

import numpy as np

URL = os.environ.get("EMBED_URL", "http://127.0.0.1:18095") + "/v1/embeddings"
PREFIX = os.environ.get("EMBED_PREFIX", "search_document: ")
WORDS = [
    "cat", "dog", "kitten", "puppy", "moon", "sun", "star", "planet",
    "fire", "water", "ice", "steam", "car", "bicycle", "train", "airplane",
    "rose", "tulip", "orchid", "bank", "money", "river", "computer", "compiler",
    "แมว", "หมา", "ดวงจันทร์", "ไฟ", "น้ำ", "รถ", "กุหลาบ", "ธนาคาร",
]


def embed(texts, dimensions=None):
    body = {"input": texts}
    if dimensions:
        body["dimensions"] = dimensions
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=300).read())
    return np.asarray([d["embedding"] for d in r["data"]], dtype=np.float32)


def norm(v):
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1
    return v / n


def main():
    texts = [PREFIX + w for w in WORDS]
    full = norm(embed(texts))
    W = full.shape[1]
    dims = (W, W * 2 // 3, W // 3)
    print("served width:", W, " model:", os.environ.get("EMBED_URL", "http://127.0.0.1:18095"), " prefix:", repr(PREFIX))

    # 1. does the server itself support a dimensions field?
    try:
        r = embed(texts[:2], dimensions=dims[-1])
        print("dimensions=%d request ->" % dims[-1], r.shape,
              "(honoured)" if r.shape[1] == dims[-1] else "(ignored)")
    except Exception as e:
        print("dimensions request ->", e)

    cut = {d: norm(full[:, :d]) for d in dims}

    # 2. per-word: how much of the unit vector survives the cut (energy, not a
    #    cosine - vectors of different widths have no angle between them)
    print("\n%-14s" % "word" + "".join("%12s" % ("retained%d" % d) for d in dims[1:]))
    rows = []
    for i, w in enumerate(WORDS):
        es = [float(np.linalg.norm(full[i, :d])) for d in dims[1:]]
        rows.append(es)
        print("%-14s" % w + "".join("%12.4f" % e for e in es))
    arr = np.array(rows)
    print("%-14s" % "MEAN" + "".join("%12.4f" % m for m in arr.mean(0)))
    print("%-14s" % "MIN" + "".join("%12.4f" % m for m in arr.min(0)))

    # global change: correlation of the pairwise-similarity matrices
    iu = np.triu_indices(len(WORDS), 1)
    S = cut[W] @ cut[W].T
    print("\n%-8s %12s" % ("width", "sim-matrix r"))
    for d in dims:
        Sd = cut[d] @ cut[d].T
        print("%-8d %12.4f" % (d, float(np.corrcoef(S[iu], Sd[iu])[0, 1])))

    # 3. neighbour stability
    print("\n%-8s %10s %10s" % ("width", "top-1 same", "top-5 overlap"))
    for d in dims:
        Sd = cut[d] @ cut[d].T
        A, B = S.copy(), Sd.copy()
        np.fill_diagonal(A, -9)
        np.fill_diagonal(B, -9)
        na, nb = np.argsort(-A, axis=1), np.argsort(-B, axis=1)
        t1 = np.mean(na[:, 0] == nb[:, 0])
        t5 = np.mean([len(set(na[i, :5]) & set(nb[i, :5])) / 5.0 for i in range(len(WORDS))])
        print("%-8d %10.3f %10.3f" % (d, t1, t5))

    # 4. width sweep
    A = S.copy()
    np.fill_diagonal(A, -9)
    na = np.argsort(-A, axis=1)
    print("\n%-6s %10s %12s %10s" % ("dim", "energy", "sim-matrix r", "top-5 overlap"))
    widths = [W] + [max(32, int(W * f)) for f in (5 / 6, 2 / 3, 1 / 2, 1 / 3, 1 / 4, 1 / 6, 1 / 8, 1 / 12, 1 / 24)]
    for d in widths:
        vd = norm(full[:, :d])
        Sd = vd @ vd.T
        np.fill_diagonal(Sd, -9)
        nb = np.argsort(-Sd, axis=1)
        t5 = np.mean([len(set(na[i, :5]) & set(nb[i, :5])) / 5.0 for i in range(len(WORDS))])
        print("%-6d %10.4f %12.4f %10.3f" % (d, float(np.mean(np.linalg.norm(full[:, :d], axis=1))),
              float(np.corrcoef(S[iu], Sd[iu])[0, 1]), t5))

    # where does the ranking break?
    print("\nchanged nearest neighbour (%d -> %d):" % (W, dims[-1]))
    B = cut[dims[-1]] @ cut[dims[-1]].T
    np.fill_diagonal(B, -9)
    nb = np.argsort(-B, axis=1)
    for i, w in enumerate(WORDS):
        a, b = int(na[i, 0]), int(nb[i, 0])
        if a != b:
            print("  %-14s %-14s -> %s" % (w, WORDS[a], WORDS[b]))


if __name__ == "__main__":
    main()
