"""Thai MIRACL subset -> nomic embeddings (2026-12-21).

Outputs in build/: docs.f32, queries.f32, meta.json, plus stats.txt
Same layout as ann-vs-spanning-2026-12-10/build (docs.f32/queries.f32/meta.json).
Text is truncated to 512 tokens with the model's own tokenizer; truncated
docs are counted.
"""
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = r"D:\models\miracl-th"
OUT = os.path.join(HERE, "build")
BASE = os.environ.get("EMBED_URL", "http://127.0.0.1:18095")
MAXTOK = 500
NQ = 300
NDOC = 10000
SEED = 20261221


def read_tsv(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2:
                rows.append(p)
    return rows


def read_qrels(path):
    rel = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.split()
            if len(p) < 4 or p[0] == "query-id":
                continue
            if int(p[3]) > 0:
                rel.setdefault(p[0], set()).add(p[2])
    return rel


def embed(texts, prefix, batch=32):
    out = []
    t0 = time.time()
    for i in range(0, len(texts), batch):
        chunk = [prefix + t for t in texts[i:i + batch]]
        for attempt in range(4):
            body = json.dumps({"input": chunk}).encode()
            req = urllib.request.Request(BASE + "/v1/embeddings", data=body,
                                         headers={"Content-Type": "application/json"})
            try:
                r = json.loads(urllib.request.urlopen(req, timeout=600).read())
                break
            except urllib.error.HTTPError as e:
                if attempt == 3:
                    raise
                sys.stderr.write("retry: %s\n" % e.read()[:200])
                chunk = [c[: max(16, len(c) * 3 // 4)] for c in chunk]
        out.extend(d["embedding"] for d in r["data"])
        if (i // batch) % 20 == 0:
            print("%5d / %d  %.1fs" % (i, len(texts), time.time() - t0), flush=True)
    v = np.asarray(out, dtype=np.float32)
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return v / n


def main():
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(os.path.join(HERE, "tokenizer.json")).compile()
    os.makedirs(OUT, exist_ok=True)

    topics = {}
    for split in ("dev", "train"):
        for qid, text in read_tsv(os.path.join(DATA, "miracl-v1.0-th", "topics",
                                              "topics.miracl-v1.0-th-%s.tsv" % split)):
            topics[qid] = text
    qrels = {}
    for split in ("dev", "train"):
        for qid, ds in read_qrels(os.path.join(DATA, "miracl-v1.0-th", "qrels",
                                              "qrels.miracl-v1.0-th-%s.tsv" % split)).items():
            qrels.setdefault(qid, set()).update(ds)

    # pass over corpus: keep relevant docs + reservoir sample of the rest
    qids = [q for q in topics if q in qrels]
    sel = qids[:NQ]
    need = set()
    for q in sel:
        need |= qrels[q]
    print("selected queries", len(sel), "relevant docids", len(need), flush=True)

    rng = np.random.default_rng(SEED)
    docs = {}
    rand_pool = []
    seen = 0
    for shard in ("docs-0.jsonl.gz", "docs-1.jsonl.gz"):
        path = os.path.join(DATA, "miracl-corpus-v1.0-th", shard)
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                d = json.loads(line)
                did = d["docid"]
                seen += 1
                if did in need:
                    docs[did] = (d.get("title") or "", d.get("text") or "")
                else:
                    if len(rand_pool) < NDOC:
                        rand_pool.append((did, d.get("title") or "", d.get("text") or ""))
                    else:
                        j = int(rng.integers(0, seen))
                        if j < NDOC:
                            rand_pool[j] = (did, d.get("title") or "", d.get("text") or "")
    print("corpus docs scanned", seen, "relevant found", len(docs), flush=True)

    # fix query selection to those whose relevant docs all exist
    sel = [q for q in sel if any(d in docs for d in qrels[q])]
    relids = set()
    for q in sel:
        relids |= {d for d in qrels[q] if d in docs}
    extra = NDOC - len(relids)
    rand_pool = [r for r in rand_pool if r[0] not in relids][:max(0, extra)]
    all_docs = [(d,) + docs[d] for d in sorted(relids)] + rand_pool
    doc_ids = [d[0] for d in all_docs]
    did2i = {d: i for i, d in enumerate(doc_ids)}
    print("final corpus", len(doc_ids), "queries", len(sel), flush=True)

    texts = [(t + " " + x).strip() for _, t, x in all_docs]
    enc = [tok.encode(t) for t in texts]
    ntok = np.array([len(e.ids) for e in enc])
    cut = ntok > MAXTOK
    texts = [tok.decode(e.ids[:MAXTOK]) if c else t for e, c, t in zip(enc, cut, texts)]
    print("docs >512 tok (truncated): %d / %d" % (int(cut.sum()), len(texts)), flush=True)
    docs_v = embed(texts, "search_document: ")

    qtexts = [topics[q] for q in sel]
    qenc = [tok.encode(t) for t in qtexts]
    qcut = sum(1 for e in qenc if len(e.ids) > MAXTOK)
    qtexts = [tok.decode(e.ids[:MAXTOK]) if len(e.ids) > MAXTOK else t
              for e, t in zip(qenc, qtexts)]
    qv = embed(qtexts, "search_query: ")

    docs_v.tofile(os.path.join(OUT, "docs.f32"))
    qv.tofile(os.path.join(OUT, "queries.f32"))
    rel = [[did2i[d] for d in sorted(qrels[q]) if d in did2i] for q in sel]
    meta = {"doc_ids": doc_ids, "query_ids": sel, "rel": rel, "dim": int(docs_v.shape[1]),
            "n_docs": int(docs_v.shape[0]), "n_queries": int(qv.shape[0]),
            "dataset": "miracl/miracl th (dev+train topics, dev+train qrels)",
            "truncated_512": int(cut.sum()), "queries_truncated_512": int(qcut),
            "docs_scanned": seen}
    with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f)
    # similar groups: queries sharing at least one relevant doc
    bydoc = {}
    for qi, rr in enumerate(rel):
        for d in rr:
            bydoc.setdefault(d, []).append(qi)
    sim = [v for v in bydoc.values() if len(v) > 1]
    with open(os.path.join(OUT, "similar_groups.json"), "w", encoding="utf-8") as f:
        json.dump(sim, f)
    print("similar groups (shared relevant doc):", len(sim),
          "queries in them:", len({i for g in sim for i in g}), flush=True)

    with open(os.path.join(HERE, "stats.txt"), "w", encoding="utf-8") as f:
        f.write("dataset: MIRACL Thai (miracl/miracl + miracl-corpus th)\n")
        f.write("queries: %d (dev+train, in file order)\n" % len(sel))
        f.write("corpus: %d docs (relevant %d + random %d)\n" % (len(doc_ids), len(relids), len(rand_pool)))
        f.write("corpus docs scanned: %d\n" % seen)
        f.write("docs truncated at 512 tok: %d / %d\n" % (int(cut.sum()), len(texts)))
        f.write("queries truncated at 512 tok: %d\n" % qcut)
        f.write("similar groups: %d\n" % len(sim))


if __name__ == "__main__":
    main()
