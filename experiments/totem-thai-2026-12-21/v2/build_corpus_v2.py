"""build_corpus_v2.py - harder Thai corpus: relevant + BM25 hard negatives + random.

Target ~40,000 docs (cap from the owner). Queries = the 300 originals plus 150
paraphrases (same qrels, qid prefixed 'p').
Outputs in v2/build/: corpus.jsonl, queries.jsonl, qrels.tsv, meta.json-ready data.
"""
import gzip
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PAR = os.path.dirname(HERE)
DATA = os.path.join(PAR, "data")
SRC = os.path.join(PAR, "build_intel")
OUT = os.path.join(HERE, "build")
SEED = 20261221
NDOCS_TARGET = 40000


def main():
    os.makedirs(OUT, exist_ok=True)
    meta = json.load(open(os.path.join(SRC, "meta.json"), encoding="utf-8"))
    qrows = [json.loads(l) for l in open(os.path.join(PAR, "build", "queries.jsonl"), encoding="utf-8")]
    paras = [l.rstrip("\n").split("\t", 1) for l in
             open(os.path.join(HERE, "paraphrases.tsv"), encoding="utf-8") if l.strip()]
    hn = json.load(open(os.path.join(HERE, "hardneg_top50.json"), encoding="utf-8"))
    rel_docids = set()
    for r in meta["rel"]:
        rel_docids |= {meta["doc_ids"][i] for i in r}
    hn_docids = {d for v in hn.values() for d in v}
    need = rel_docids | hn_docids
    print("relevant", len(rel_docids), "hard negatives", len(hn_docids), "union", len(need), flush=True)

    rng = np.random.default_rng(SEED)
    kept, rand, seen = {}, [], set()
    reservoir = NDOCS_TARGET - len(need)
    n_rand_seen = 0
    for fn in ("docs-0.jsonl.gz", "docs-1.jsonl.gz"):
        with gzip.open(os.path.join(DATA, fn), "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                d = json.loads(line)
                did = d.get("docid") or d.get("_id")
                if did in need:
                    kept[did] = d
                    seen.add(did)
                elif did not in seen:
                    seen.add(did)
                    if len(rand) < reservoir:
                        rand.append(d)
                    else:
                        j = int(rng.integers(0, n_rand_seen + 1))
                        if j < reservoir:
                            rand[j] = d
                    n_rand_seen += 1
        print(fn, "kept", len(kept), "random", len(rand), flush=True)
    docs = list(kept.values()) + rand
    docids = [d.get("docid") or d.get("_id") for d in docs]
    idx = {d: i for i, d in enumerate(docids)}
    with open(os.path.join(OUT, "corpus.jsonl"), "w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps({"docid": d.get("docid") or d.get("_id"), "title": d.get("title") or "",
                                "text": d.get("text") or ""}, ensure_ascii=False) + "\n")

    queries, rel_out, pairs = [], [], []
    for qi, q in enumerate(qrows):
        queries.append({"qid": q["qid"], "text": q["text"], "kind": "original"})
        rel_out.append(sorted(idx[meta["doc_ids"][i]] for i in meta["rel"][qi] if meta["doc_ids"][i] in idx))
    for qid, text in paras:
        queries.append({"qid": "p" + qid, "text": text, "kind": "paraphrase"})
        qi = next(i for i, q in enumerate(qrows) if q["qid"] == qid)
        rel_out.append(sorted(idx[meta["doc_ids"][i]] for i in meta["rel"][qi] if meta["doc_ids"][i] in idx))
        pairs.append({"orig": qid, "para": "p" + qid})
    with open(os.path.join(OUT, "queries.jsonl"), "w", encoding="utf-8") as f:
        for q in queries:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")
    with open(os.path.join(OUT, "qrels.tsv"), "w", encoding="utf-8") as f:
        for qi, r in enumerate(rel_out):
            for i in r:
                f.write(f"{qi}\t{i}\n")
    stats = {"n_docs": len(docs), "n_relevant": len(rel_docids), "n_hardneg": len(hn_docids),
             "n_random": len(rand), "n_queries": len(queries), "n_paraphrase_pairs": len(pairs),
             "n_hardneg_union_found": len(kept & hn_docids) if False else sum(1 for d in kept if d in hn_docids)}
    json.dump(stats, open(os.path.join(OUT, "prep_stats.json"), "w"), indent=1)
    json.dump(pairs, open(os.path.join(OUT, "similar_pairs.json"), "w"), indent=1)
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
