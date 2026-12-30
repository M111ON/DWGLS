"""embed_thai.py - MIRACL Thai build -> nomic embeddings through the local llama-server.

Same contract as ann-vs-spanning-2026-12-10/embed_scifact.py:
  prefix "search_query: " / "search_document: ", L2 normalise, 512-token cap.
Truncation is done on real tokens (tokenize -> cut at 512 -> detokenize) and counted.
Outputs docs.f32, queries.f32, meta.json, embed_stats.json.
"""
import json
import os
import time
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "build")
BASE = os.environ.get("EMBED_URL", "http://127.0.0.1:18095")
MAXTOK = 510  # 512 - BOS/EOS: the server rejects 511+2 tokens (400)


def post(ep, obj, timeout=600):
    req = urllib.request.Request(BASE + ep, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def fit512(text, prefix):
    toks = post("/tokenize", {"content": prefix + text})["tokens"]
    if len(toks) <= MAXTOK:
        return prefix + text, len(toks), False, False
    over512 = len(toks) > 512
    return post("/detokenize", {"tokens": toks[:MAXTOK]})["content"], MAXTOK, True, over512


def embed(texts, prefix, batch=16):
    out, ntok, ntrunc, nover = [], [], 0, 0
    t0 = time.time()
    for i in range(0, len(texts), batch):
        chunk, lens = [], []
        for t in texts[i:i + batch]:
            txt, n, cut, over = fit512(t, prefix)
            chunk.append(txt)
            lens.append(n)
            ntrunc += int(cut)
            nover += int(over)
        r = post("/v1/embeddings", {"input": chunk})
        out.extend(d["embedding"] for d in r["data"])
        ntok.extend(lens)
        if (i // batch) % 20 == 0:
            print("%5d / %d  %.1fs" % (i, len(texts), time.time() - t0), flush=True)
    v = np.asarray(out, dtype=np.float32)
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return v / n, np.array(ntok), ntrunc, nover


def read_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def main():
    corpus = read_jsonl(os.path.join(B, "corpus.jsonl"))
    queries = read_jsonl(os.path.join(B, "queries.jsonl"))
    docs, dtok, dtrunc, dover = embed([(c["title"] + " " + c["text"]).strip() for c in corpus],
                                      "search_document: ")
    qv, qtok, qtrunc, qover = embed([q["text"] for q in queries], "search_query: ")
    docs.tofile(os.path.join(B, "docs.f32"))
    qv.tofile(os.path.join(B, "queries.f32"))

    did2i = {d["docid"]: i for i, d in enumerate(corpus)}
    qid2i = {q["qid"]: i for i, q in enumerate(queries)}
    rel = [[] for _ in queries]
    for line in open(os.path.join(B, "qrels.tsv"), encoding="utf-8"):
        q, d = line.split()
        if q in qid2i:
            rel[qid2i[q]].append(int(d))
    meta = {"doc_ids": [d["docid"] for d in corpus], "query_ids": [q["qid"] for q in queries],
            "rel": rel, "dim": int(docs.shape[1]), "n_docs": int(docs.shape[0]),
            "n_queries": int(qv.shape[0]), "source": "MIRACL Thai dev"}
    json.dump(meta, open(os.path.join(B, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False)

    stats = {"model": "nomic-embed-text-v2-moe.f16.gguf (llama-server, 512-token ctx)",
             "docs": int(docs.shape[0]), "queries": int(qv.shape[0]), "dim": int(docs.shape[1]),
             "docs_truncated_510": int(dtrunc), "docs_over_512_tokens": int(dover),
             "queries_truncated_510": int(qtrunc), "queries_over_512_tokens": int(qover),
             "doc_tokens_mean": float(dtok.mean()), "doc_tokens_p95": float(np.percentile(dtok, 95)),
             "doc_tokens_max": int(dtok.max()), "query_tokens_max": int(qtok.max()),
             "docs_short_256": int((dtok > 256).sum())}
    json.dump(stats, open(os.path.join(B, "embed_stats.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
