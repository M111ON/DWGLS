"""Reranker / keyword vs cosine on out-of-corpus questions (2026-12-21).

Real 300 queries + null_a/b/c (100 each) from the v1 Thai MIRACL subset.
Candidates = nomic top-10 per query.
Signals per query: cosine top-1, cross-encoder max over the 10, BM25 max over the 10.
Reports AUC vs each null set, and null pass rate at the 90%-real-pass threshold.
"""
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request

import numpy as np
import psutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
V1 = os.path.join(ROOT, "build")
DATA = r"D:\models\miracl-th"
NSEED = 20261221
CAND = 10
EMB_PORT = 18095
RR_PORT = 18097
PROC = psutil.Process()


def norm(X):
    return X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)


def embed(port, texts, prefix, batch=16):
    out = []
    for i in range(0, len(texts), batch):
        chunk = [prefix + t for t in texts[i:i + batch]]
        body = json.dumps({"input": chunk}).encode()
        req = urllib.request.Request("http://127.0.0.1:%d/v1/embeddings" % port, data=body,
                                     headers={"Content-Type": "application/json"})
        r = json.loads(urllib.request.urlopen(req, timeout=600).read())
        out.extend(d["embedding"] for d in r["data"])
    return norm(np.asarray(out, dtype=np.float32))


def null_texts(meta):
    rng = np.random.default_rng(NSEED)
    thai = list("กขคงจฉชซญฎฏฐฑฒณดตถทธนบปผพฟภมยรลวศษสหฬอฮะาำิีึืุูเแโใไ่้๊๋็์")
    a = ["".join(rng.choice(thai, int(rng.integers(5, 31)))) for _ in range(100)]
    latin = list("abcdefghijklmnopqrstuvwxyz ")
    b = []
    for _ in range(100):
        s = "".join(rng.choice(latin, int(rng.integers(5, 41)))).strip()
        b.append(s or "xqzv")
    topics = {}
    for split in ("dev", "train"):
        p = os.path.join(DATA, "miracl-v1.0-th", "topics", "topics.miracl-v1.0-th-%s.tsv" % split)
        for line in open(p, encoding="utf-8"):
            q = line.rstrip("\n").split("\t")
            if len(q) >= 2:
                topics[q[0]] = q[1]
    used = set(meta["query_ids"])
    pool = [q for q in topics if q not in used]
    c = [topics[q] for q in pool[:100]]
    return {"null_a": a, "null_b": b, "null_c": c}


def get_doc_texts(meta):
    want = set(meta["doc_ids"])
    got = {}
    for shard in ("docs-0.jsonl.gz", "docs-1.jsonl.gz"):
        with gzip.open(os.path.join(DATA, "miracl-corpus-v1.0-th", shard), "rt", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                d = json.loads(line)
                if d["docid"] in want:
                    got[d["docid"]] = ((d.get("title") or "") + " " + (d.get("text") or "")).strip()
    return [got[d] for d in meta["doc_ids"]]


def auc(pos, neg):
    pos = np.asarray(pos, float)
    neg = np.asarray(neg, float)
    allv = np.concatenate([pos, neg])
    order = np.argsort(allv, kind="mergesort")
    ranks = np.empty(len(allv))
    sv = allv[order]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1
        i = j + 1
    rp = ranks[: len(pos)].sum()
    return (rp - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def thai_tokens(text):
    from pythainlp.tokenize import word_tokenize
    return [w.lower() for w in word_tokenize(text, keep_whitespace=False) if w.strip()]


def bm25_index(doc_texts):
    from collections import Counter
    tfs, df, dl = [], Counter(), []
    for t in doc_texts:
        toks = thai_tokens(t)
        c = Counter(toks)
        tfs.append(c)
        dl.append(max(1, len(toks)))
        df.update(c.keys())
    N = len(doc_texts)
    avgdl = float(np.mean(dl))
    idf = {w: float(np.log((N - d + 0.5) / (d + 0.5) + 1)) for w, d in df.items()}
    return tfs, idf, np.array(dl, float), avgdl


def rerank_call(query, docs, timeout=300):
    last = None
    for ep in ("/v1/rerank", "/rerank"):
        body = json.dumps({"model": "reranker", "query": query, "documents": docs,
                           "top_n": len(docs)}).encode()
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (RR_PORT, ep), data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
            return max(float(x["relevance_score"]) for x in r["results"])
        except urllib.error.HTTPError as e:
            last = "%d %s" % (e.code, e.read()[:120])
            if e.code == 404:
                continue
            raise
    raise RuntimeError(last)


def stats_of(x):
    x = np.asarray(x)
    return (x.mean(), np.percentile(x, 10), np.percentile(x, 50), np.percentile(x, 90))


def main():
    meta = json.load(open(os.path.join(V1, "meta.json"), encoding="utf-8"))
    dim = meta["dim"]
    Dn = norm(np.fromfile(os.path.join(V1, "docs.f32"), dtype=np.float32).reshape(-1, dim))
    real_v = np.fromfile(os.path.join(V1, "queries.f32"), dtype=np.float32).reshape(-1, dim)
    nulls = null_texts(meta)
    with open(os.path.join(HERE, "null_queries.json"), "w", encoding="utf-8") as f:
        json.dump(nulls, f, ensure_ascii=False)

    sets = {"real": real_v}
    for k, v in nulls.items():
        sets[k] = embed(EMB_PORT, v, "search_query: ")
    groups = [("real", np.arange(len(real_v)))] + [(k, np.arange(len(v))) for k, v in nulls.items()]
    # concatenate for one cosine pass
    allv = np.concatenate([sets[g[0]] for g in groups])
    S = norm(allv) @ Dn.T
    top = np.argsort(-S, axis=1)[:, :CAND]
    cos1 = np.take_along_axis(S, top[:, :1], 1)[:, 0]
    offset, idx_of = 0, {}
    for name, _ in groups:
        n = len(sets[name])
        idx_of[name] = np.arange(offset, offset + n)
        offset += n

    doc_texts = get_doc_texts(meta)
    print("building BM25 index over %d Thai docs..." % len(doc_texts), flush=True)
    t0 = time.time()
    from collections import Counter
    tfs, df, dl = [], Counter(), []
    for t in doc_texts:
        toks = thai_tokens(t)
        c = Counter(toks)
        tfs.append(c)
        dl.append(max(1, len(toks)))
        df.update(c.keys())
    N = len(doc_texts)
    avgdl = float(np.mean(dl))
    idf = {w: float(np.log((N - d + 0.5) / (d + 0.5) + 1)) for w, d in df.items()}
    print("BM25 index %.1fs  terms %d  peak RSS %.0f MB"
          % (time.time() - t0, len(idf), PROC.memory_info().peak_wset / 1e6), flush=True)

    def bm25_max(qtext, cand):
        qt = thai_tokens(qtext)
        best = 0.0
        for d in cand:
            tf = tfs[d]
            dl_d = dl[d]
            s = 0.0
            for w in qt:
                f = tf.get(w, 0)
                if f:
                    s += idf[w] * f * 2.5 / (f + 1.5 * (1 - 0.75 + 0.75 * dl_d / avgdl))
            best = max(best, s)
        return best

    texts = {"real": [None] * len(real_v)}
    topics = {}
    for split in ("dev", "train"):
        p = os.path.join(DATA, "miracl-v1.0-th", "topics", "topics.miracl-v1.0-th-%s.tsv" % split)
        for line in open(p, encoding="utf-8"):
            q = line.rstrip("\n").split("\t")
            if len(q) >= 2:
                topics[q[0]] = q[1]
    texts["real"] = [topics[q] for q in meta["query_ids"]]
    texts.update(nulls)

    bm = {name: np.array([bm25_max(texts[name][i], top[r]) for i, r in enumerate(idx_of[name])])
          for name, _ in groups}
    print("BM25 signals done  peak RSS %.0f MB" % (PROC.memory_info().peak_wset / 1e6), flush=True)

    rr, rr_sec = {}, []
    try:
        urllib.request.urlopen("http://127.0.0.1:%d/health" % RR_PORT, timeout=3)
        have_rr = True
    except Exception:
        have_rr = False
    if have_rr:
        for name, _ in groups:
            vals = []
            for i, r in enumerate(idx_of[name]):
                t1 = time.time()
                vals.append(rerank_call(texts[name][i], [doc_texts[d][:2000] for d in top[r]]))
                rr_sec.append(time.time() - t1)
            rr[name] = np.array(vals)
            print("rerank", name, "done", flush=True)
    else:
        print("reranker server not up on", RR_PORT)

    lines = ["rerank/keyword vs cosine - Thai MIRACL subset (300 real, null 100 each)",
             "candidates = nomic top-10; docs %d" % len(doc_texts), ""]
    for label, sig in [("cos", {g: cos1[idx_of[g]] for g, _ in groups}),
                       ("bm25", bm),
                       ("rerank", rr)]:
        if not sig:
            continue
        lines.append("[%s] real mean %.3f p10 %.3f p50 %.3f p90 %.3f"
                     % ((label,) + stats_of(sig["real"])))
        lines.append("%-7s %8s %8s %8s | thr90 -> null pass" % ("", "AUC_a", "AUC_b", "AUC_c"))
        t = np.percentile(sig["real"], 10)
        lines.append("%-7s %8.3f %8.3f %8.3f | %.3f -> a %.0f%% b %.0f%% c %.0f%%"
                     % (label, auc(sig["real"], sig["null_a"]), auc(sig["real"], sig["null_b"]),
                        auc(sig["real"], sig["null_c"]), t,
                        100 * (sig["null_a"] >= t).mean(), 100 * (sig["null_b"] >= t).mean(),
                        100 * (sig["null_c"] >= t).mean()))
    # combined: cos AND (rerank OR bm25), thresholds at 90% real pass each
    tc = np.percentile(cos1[idx_of["real"]], 10)
    tb = np.percentile(bm["real"], 10)
    combo_lines = []
    if rr:
        tr = np.percentile(rr["real"], 10)
        for name, _ in groups:
            c = cos1[idx_of[name]] >= tc
            v = (rr[name] >= tr) | (bm[name] >= tb)
            combo_lines.append("%s %.0f%%" % (name, 100 * (c & v).mean()))
        lines.append("")
        lines.append("combo cos>=%.3f AND (rerank>=%.3f OR bm25>=%.2f): %s"
                     % (tc, tr, tb, "  ".join(combo_lines)))
        strict = []
        for name, _ in groups:
            strict.append("%s %.0f%%" % (name, 100 * ((cos1[idx_of[name]] >= tc) & (rr[name] >= tr)).mean()))
        lines.append("combo cos>=%.3f AND rerank>=%.3f: %s" % (tc, tr, "  ".join(strict)))
        np.savez(os.path.join(HERE, "signals.npz"),
                 **{"cos_" + k: cos1[v] for k, v in idx_of.items()},
                 **{"bm25_" + k: bm[k] for k, _ in groups},
                 **{"rerank_" + k: rr[k] for k, _ in groups})
    lines.append("")
    if rr_sec:
        lines.append("rerank time/query: mean %.0f ms  p90 %.0f ms  (10 docs per call)"
                     % (1000 * np.mean(rr_sec), 1000 * np.percentile(rr_sec, 90)))
    lines.append("peak RSS: %.0f MB" % (PROC.memory_info().peak_wset / 1e6))
    txt = "\n".join(lines)
    print(txt)
    with open(os.path.join(HERE, "rerank_results.txt"), "w", encoding="utf-8") as f:
        f.write(txt + "\n")


if __name__ == "__main__":
    main()
