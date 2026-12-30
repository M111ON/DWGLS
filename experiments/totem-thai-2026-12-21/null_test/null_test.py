"""Null-query separation test (2026-12-21).

Question: can a model tell a real query from a garbage / out-of-domain one?
Uses the v1 Thai MIRACL subset (300 queries, 10k docs).
Null queries, 100 each:
  a) random Thai character strings (5-30 chars)
  b) random English / keyboard mash
  c) real Thai MIRACL questions whose relevant docs are NOT in the subset corpus

Per model: top-1 cosine stats (mean/p10/p50/p90), AUC real vs null using
  raw top-1, margin(top1-top2), z-score against 20k random query-doc pairs,
and the share of null queries above the threshold that lets 90% of real
queries through.

Usage: python null_test.py nomic | bge
"""
import gzip
import json
import os
import sys
import urllib.error
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
V1 = os.path.join(ROOT, "build")
DATA = r"D:\models\miracl-th"
NSEED = 20261221


def norm(X):
    return X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)


def embed(port, texts, prefix, batch=16):
    out = []
    for i in range(0, len(texts), batch):
        chunk = [prefix + t for t in texts[i:i + batch]]
        for attempt in range(4):
            body = json.dumps({"input": chunk}).encode()
            req = urllib.request.Request("http://127.0.0.1:%d/v1/embeddings" % port, data=body,
                                         headers={"Content-Type": "application/json"})
            try:
                r = json.loads(urllib.request.urlopen(req, timeout=600).read())
                break
            except urllib.error.HTTPError as e:
                if attempt == 3:
                    raise
                sys.stderr.write("retry: %s\n" % e.read()[:160])
                chunk = [c[: max(16, len(c) * 3 // 4)] for c in chunk]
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
    return a, b, c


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


def stats(x):
    x = np.asarray(x)
    return (x.mean(), np.percentile(x, 10), np.percentile(x, 50), np.percentile(x, 90))


def run(name, docs_v, real_v, nulls, lines):
    Dn = norm(docs_v)
    Sr = norm(real_v) @ Dn.T
    rng = np.random.default_rng(NSEED + 1)
    qi = rng.integers(0, len(real_v), 20000)
    di = rng.integers(0, len(docs_v), 20000)
    bg = (norm(real_v)[qi] * Dn[di]).sum(1)
    bg_m, bg_s = float(bg.mean()), float(bg.std())

    def top(S):
        t = np.sort(S, axis=1)[:, -2:]
        return t[:, 1], t[:, 1] - t[:, 0]

    r1, rm = top(Sr)
    lines.append("[%s] dim %d  background 20k pairs: mean %.3f sd %.3f" % (name, Dn.shape[1], bg_m, bg_s))
    lines.append("%-8s %6s %6s %6s %6s %6s" % ("set", "n", "mean", "p10", "p50", "p90"))
    for label, sc in (("real", r1), ("null_a", None), ("null_b", None), ("null_c", None)):
        if sc is None:
            continue
        m = stats(sc)
        lines.append("%-8s %6d %6.3f %6.3f %6.3f %6.3f" % (label, len(sc), m[0], m[1], m[2], m[3]))

    null_top = {}
    for k, V in nulls.items():
        Sn = norm(V) @ Dn.T
        null_top[k] = top(Sn)
    lines.append("")
    lines.append("%-8s %8s %8s %8s   | top1 mean/p90" % ("null", "AUC_raw", "AUC_marg", "AUC_z"))
    for k, (n1, nm) in null_top.items():
        zr = (r1 - bg_m) / bg_s
        zn = (n1 - bg_m) / bg_s
        lines.append("%-8s %8.3f %8.3f %8.3f   | %.3f/%.3f"
                     % (k, auc(r1, n1), auc(rm, nm), auc(zr, zn), n1.mean(), np.percentile(n1, 90)))
    lines.append("")
    for score_name, rsc, nsc in (("raw", r1, {k: v[0] for k, v in null_top.items()}),
                                 ("margin", rm, {k: v[1] for k, v in null_top.items()}),
                                 ("z", (r1 - bg_m) / bg_s,
                                  {k: (v[0] - bg_m) / bg_s for k, v in null_top.items()})):
        t = np.percentile(rsc, 10)
        lines.append("threshold(90%% real pass, %s) = %.3f -> null pass: %s"
                     % (score_name, t,
                        " ".join("%s %.0f%%" % (k, 100 * (v >= t).mean()) for k, v in nsc.items())))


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


def main():
    which = sys.argv[1]
    meta = json.load(open(os.path.join(V1, "meta.json"), encoding="utf-8"))
    a, b, c = null_texts(meta)
    lines = ["null-query separation test: %s (Thai MIRACL subset, %d real queries, %d docs)"
             % (which, len(meta["query_ids"]), meta["n_docs"]),
             "null sets: a = random Thai chars, b = random latin, c = real Thai questions outside corpus", ""]
    if which == "nomic":
        dim = meta["dim"]
        docs_v = np.fromfile(os.path.join(V1, "docs.f32"), dtype=np.float32).reshape(-1, dim)
        real_v = np.fromfile(os.path.join(V1, "queries.f32"), dtype=np.float32).reshape(-1, dim)
        nulls = {"null_a": embed(18095, a, "search_query: "),
                 "null_b": embed(18095, b, "search_query: "),
                 "null_c": embed(18095, c, "search_query: ")}
    elif which == "bge":
        topics = {}
        for split in ("dev", "train"):
            p = os.path.join(DATA, "miracl-v1.0-th", "topics", "topics.miracl-v1.0-th-%s.tsv" % split)
            for line in open(p, encoding="utf-8"):
                q = line.rstrip("\n").split("\t")
                if len(q) >= 2:
                    topics[q[0]] = q[1]
        from tokenizers import Tokenizer
        tok = Tokenizer.from_file(r"D:\models\bge-m3\tok\tokenizer.json").compile()

        def cut(ts):
            enc = [tok.encode(t) for t in ts]
            return [tok.decode(e.ids[:500]) for e in enc]

        dt = cut(get_doc_texts(meta))
        docs_v = embed(18096, dt, "", batch=4)
        real_v = embed(18096, cut([topics[q] for q in meta["query_ids"]]), "", batch=4)
        nulls = {k: embed(18096, cut(v), "", batch=4)
                 for k, v in (("null_a", a), ("null_b", b), ("null_c", c))}
        np.save(os.path.join(HERE, "bge_docs.npy"), docs_v)
        np.save(os.path.join(HERE, "bge_real.npy"), real_v)
        for k, v in nulls.items():
            np.save(os.path.join(HERE, "bge_%s.npy" % k), v)
    else:
        raise SystemExit("unknown model")
    run(which, docs_v, real_v, nulls, lines)
    txt = "\n".join(lines)
    print(txt)
    with open(os.path.join(HERE, "%s_results.txt" % which), "w", encoding="utf-8") as f:
        f.write(txt + "\n")


if __name__ == "__main__":
    main()
