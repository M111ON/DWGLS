#!/usr/bin/env python3
"""embed_scifact.py - BEIR SciFact -> fresh nomic embeddings, one clean vector set.

Everything downstream (the ANN server and the DWGLS routing) reads the SAME
float32 vectors from here, so a comparison cannot be skewed by two embedders.

Outputs (build/):
    docs.f32        [N x dim] float32, L2-normalised
    queries.f32     [Q x dim] float32, L2-normalised
    meta.json       doc_ids, query_ids, per-query relevant doc indices, dim
    ann_index.jsonl index rows for the ANN server (vec + readable file text)
"""
import json
import os
import sys
import time
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "scifact")
OUT = os.path.join(HERE, "build")
BASE = os.environ.get("EMBED_URL", "http://127.0.0.1:18095")
MAXCHARS = 2000  # the sidecar has a hard 512-token cap and refuses rather than truncates


def read_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def embed(texts, prefix, batch=32):
    out = []
    maxchars = MAXCHARS
    t0 = time.time()
    for i in range(0, len(texts), batch):
        chunk = [prefix + t[:maxchars] for t in texts[i:i + batch]]
        for attempt in range(4):
            body = json.dumps({"input": chunk}).encode()
            req = urllib.request.Request(BASE + "/v1/embeddings", data=body,
                                         headers={"Content-Type": "application/json"})
            try:
                r = json.loads(urllib.request.urlopen(req, timeout=600).read())
                break
            except Exception as e:  # tokenizer refusal on long/compat text: cut and retry
                if attempt == 3:
                    raise
                maxchars = maxchars // 2
                sys.stderr.write("retry at %d chars: %s\n" % (maxchars, e))
                chunk = [prefix + t[:maxchars] for t in texts[i:i + batch]]
        out.extend(d["embedding"] for d in r["data"])
        if (i // batch) % 20 == 0:
            print("%5d / %d  %.1fs" % (i, len(texts), time.time() - t0), flush=True)
    v = np.asarray(out, dtype=np.float32)
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return v / n


def main():
    os.makedirs(OUT, exist_ok=True)
    corpus = read_jsonl(os.path.join(DATA, "corpus.jsonl"))
    queries = read_jsonl(os.path.join(DATA, "queries.jsonl"))
    docs = embed([(c.get("title") or "") + " " + (c.get("text") or "") for c in corpus],
                 "search_document: ")
    qv = embed([q.get("text") or "" for q in queries], "search_query: ")

    docs.tofile(os.path.join(OUT, "docs.f32"))
    qv.tofile(os.path.join(OUT, "queries.f32"))

    qid2i = {q["_id"]: i for i, q in enumerate(queries)}
    did2i = {d["_id"]: i for i, d in enumerate(corpus)}
    rel = [[] for _ in queries]
    with open(os.path.join(DATA, "qrels", "test.tsv"), encoding="utf-8") as f:
        for line in f:
            p = line.split()
            if len(p) != 3 or p[0] == "query-id":
                continue
            if p[0] in qid2i and p[1] in did2i and int(p[2]) > 0:
                rel[qid2i[p[0]]].append(did2i[p[1]])
    meta = {"doc_ids": [d["_id"] for d in corpus], "query_ids": [q["_id"] for q in queries],
            "rel": rel, "dim": int(docs.shape[1]), "n_docs": int(docs.shape[0]),
            "n_queries": int(qv.shape[0])}
    with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f)

    with open(os.path.join(OUT, "ann_index.jsonl"), "w", encoding="utf-8") as f:
        for i, d in enumerate(corpus):
            row = {"sid": d["_id"][:63], "file": ("scifact/" + (d.get("title") or ""))[:255],
                   "source_file": "beir:scifact", "ts": 1600000000 + i, "npast": 0,
                   "dim": int(docs.shape[1]), "vec": [round(float(x), 6) for x in docs[i]]}
            f.write(json.dumps(row) + "\n")
    print("docs %s queries %s dim %d  queries with qrels %d"
          % (docs.shape, qv.shape, docs.shape[1], sum(1 for r in rel if r)))


if __name__ == "__main__":
    main()
