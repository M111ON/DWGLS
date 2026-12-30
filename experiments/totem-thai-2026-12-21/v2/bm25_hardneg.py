"""bm25_hardneg.py - BM25 over the full Thai MIRACL corpus, top-50 hard negatives per query.

Tokenised with pythainlp newmm. Postings are array('i') doc ids + array('H') tfs to
keep memory low. The 300 evaluation queries and their relevant docs come from
build/ (same set as v1). Output: v2/hardneg_top50.json (qid -> [docid, ...]).
"""
import gzip
import json
import os
import time
from array import array
from collections import Counter

import numpy as np
from pythainlp.tokenize import word_tokenize

HERE = os.path.dirname(os.path.abspath(__file__))
PAR = os.path.dirname(HERE)
DATA = os.path.join(PAR, "data")
OUT = os.path.join(HERE, "hardneg_top50.json")
K1, BB = 1.2, 0.75


def toks(s):
    return [t for t in word_tokenize(s, keep_whitespace=False) if t.strip()]


def main():
    t0 = time.time()
    post = {}   # term -> (array doc ids, array tf)
    docids = []
    lengths = []
    n = 0
    for fn in ("docs-0.jsonl.gz", "docs-1.jsonl.gz"):
        with gzip.open(os.path.join(DATA, fn), "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                d = json.loads(line)
                did = d.get("docid") or d.get("_id")
                ts = toks((d.get("title") or "") + " " + (d.get("text") or ""))
                tf = Counter(ts)
                for t, c in tf.items():
                    e = post.get(t)
                    if e is None:
                        post[t] = (array("i", [n]), array("H", [min(c, 65535)]))
                    else:
                        e[0].append(n)
                        e[1].append(min(c, 65535))
                docids.append(did)
                lengths.append(len(ts))
                n += 1
                if n % 50000 == 0:
                    print(n, "docs", round(time.time() - t0), "s", "vocab", len(post), flush=True)
    print("indexed", n, "docs, vocab", len(post), "in", round(time.time() - t0), "s", flush=True)

    N = n
    L = np.array(lengths, dtype=np.float64)
    avg = L.mean()
    idf = {t: float(np.log(1 + (N - len(p[0]) + 0.5) / (len(p[0]) + 0.5))) for t, p in post.items()}

    meta = json.load(open(os.path.join(PAR, "build_intel", "meta.json"), encoding="utf-8"))
    doc2i = {d: i for i, d in enumerate(docids)}
    rel = [set(int(x) for x in r) for r in meta["rel"]]
    qrows = [json.loads(l) for l in open(os.path.join(PAR, "build", "queries.jsonl"), encoding="utf-8")]
    rel_docids = {}
    for qi, r in enumerate(rel):
        rel_docids[qrows[qi]["qid"]] = {meta["doc_ids"][i] for i in r}

    out = {}
    for qi, q in enumerate(qrows):
        sc = np.zeros(N, dtype=np.float32)
        for t in set(toks(q["text"])):
            e = post.get(t)
            if e is None:
                continue
            ids, tfs = e
            a = np.fromiter(ids, dtype=np.int32, count=len(ids))
            tf = np.fromiter(tfs, dtype=np.float32, count=len(tfs))
            sc[a] += idf[t] * tf * (K1 + 1) / (tf + K1 * (1 - BB + BB * L[a] / avg))
        relset = rel_docids[q["qid"]]
        order = np.argsort(-sc)
        picked = []
        for i in order:
            if len(picked) >= 50:
                break
            if docids[i] not in relset:
                picked.append(docids[i])
        out[q["qid"]] = picked
        if qi % 50 == 0:
            print("query", qi, "/", len(qrows), round(time.time() - t0), "s", flush=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    uniq = len({d for v in out.values() for d in v})
    print("hard negatives saved: queries", len(out), "unique docids", uniq)


if __name__ == "__main__":
    main()
