"""embed_v2.py - embed the v2 corpus and query set through llama-server :18095.

Same 512-token contract as v1 (cut at 510 tokens for BOS/EOS). Writes docs.f32,
queries.f32, meta.json and embed_stats.json into v2/build/.
"""
import json
import os
import time
import urllib.error
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "build")
BASE = os.environ.get("EMBED_URL", "http://127.0.0.1:18095")
MAXTOK = 510


def post(ep, obj, timeout=600):
    req = urllib.request.Request(BASE + ep, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def fit(text, prefix):
    # some GGUFs (e5) have no newline token, so /tokenize fails on raw newlines
    text = " ".join(text.split())
    if not text:
        text = "-"
    toks = post("/tokenize", {"content": prefix + text})["tokens"]
    if len(toks) <= MAXTOK:
        return prefix + text, len(toks), False, False
    over512 = len(toks) > 512
    txt = post("/detokenize", {"tokens": toks[:MAXTOK]})["content"]
    # detokenize -> tokenize is not always exact; verify and cut further if needed
    for _ in range(4):
        n = len(post("/tokenize", {"content": txt})["tokens"])
        if n <= MAXTOK:
            break
        txt = post("/detokenize", {"tokens": toks[: max(MAXTOK - n // 3, 64)]})["content"]
    return txt, MAXTOK, True, over512


def embed(texts, prefix, batch=16, ckpt=None):
    out, ntok, ntrunc, nover = [], [], 0, 0
    start = 0
    if ckpt and os.path.exists(ckpt + ".npy") and os.path.exists(ckpt + ".json"):
        prev = np.load(ckpt + ".npy")
        st = json.load(open(ckpt + ".json"))
        out = list(prev)
        ntok = st["ntok"]
        ntrunc, nover = st["ntrunc"], st["nover"]
        start = (len(out) // batch) * batch
        out = out[:start]
        ntok = ntok[:start]
        print("resume at", start, flush=True)
    t0 = time.time()
    for i in range(start, len(texts), batch):
        chunk, lens = [], []
        for t in texts[i:i + batch]:
            txt, n, cut, over = fit(t, prefix)
            chunk.append(txt)
            lens.append(n)
            ntrunc += int(cut)
            nover += int(over)
        for attempt in range(5):
            try:
                r = post("/v1/embeddings", {"input": chunk})
                break
            except urllib.error.HTTPError as e:
                if e.code != 400 or attempt == 4:
                    raise
                chunk = [c[: max(len(c) // 2, 1)] for c in chunk]
        out.extend(d["embedding"] for d in r["data"])
        ntok.extend(lens)
        if ckpt and (i // batch) % 320 == 0:
            np.save(ckpt + ".npy", np.asarray(out, dtype=np.float32))
            json.dump({"ntok": ntok, "ntrunc": ntrunc, "nover": nover},
                      open(ckpt + ".json", "w"))
            print("%6d / %d  %.1fs  checkpoint" % (i, len(texts), time.time() - t0), flush=True)
        elif (i // batch) % 40 == 0:
            print("%6d / %d  %.1fs" % (i, len(texts), time.time() - t0), flush=True)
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
                                     "search_document: ",
                                     ckpt=os.path.join(B, "ckpt_docs"))
    qv, qtok, qtrunc, qover = embed([q["text"] for q in queries], "search_query: ",
                                   ckpt=os.path.join(B, "ckpt_queries"))
    docs.tofile(os.path.join(B, "docs.f32"))
    qv.tofile(os.path.join(B, "queries.f32"))
    rel = [[] for _ in queries]
    for line in open(os.path.join(B, "qrels.tsv"), encoding="utf-8"):
        q, d = line.split()
        rel[int(q)].append(int(d))
    meta = {"doc_ids": [d["docid"] for d in corpus], "query_ids": [q["qid"] for q in queries],
            "rel": rel, "dim": int(docs.shape[1]), "n_docs": int(docs.shape[0]),
            "n_queries": int(qv.shape[0]), "source": "MIRACL Thai dev + BM25 hard negatives + paraphrases"}
    json.dump(meta, open(os.path.join(B, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    stats = {"docs": int(docs.shape[0]), "queries": int(qv.shape[0]), "dim": int(docs.shape[1]),
             "docs_truncated_510": int(dtrunc), "docs_over_512_tokens": int(dover),
             "queries_truncated_510": int(qtrunc),
             "doc_tokens_mean": float(dtok.mean()), "doc_tokens_p95": float(np.percentile(dtok, 95)),
             "query_tokens_max": int(qtok.max())}
    json.dump(stats, open(os.path.join(B, "embed_stats.json"), "w"), indent=1)
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
