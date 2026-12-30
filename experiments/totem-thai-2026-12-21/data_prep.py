"""data_prep.py - MIRACL Thai (dev) -> a small retrieval set that runs on old hardware.

- 300 queries that have positive qrels (deterministic seed).
- corpus = every relevant doc of those queries + random docs, capped at ~10000.
- writes queries.jsonl, corpus.jsonl, qrels.tsv and prep_stats.json
"""
import gzip
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
OUT = os.path.join(HERE, "build")
SEED = 20261221
NQ = 300
NDOCS_TARGET = 10000


def read_topics(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t", 1)
            if len(p) == 2:
                out[p[0]] = p[1]
    return out


def read_qrels(path):
    rel = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.split()
            if len(p) != 4 or p[0] == "qid":
                continue
            if int(p[3]) > 0:
                rel.setdefault(p[0], set()).add(p[2])
    return rel


def main():
    os.makedirs(OUT, exist_ok=True)
    topics = read_topics(os.path.join(DATA, "topics.th.dev.tsv"))
    rel = read_qrels(os.path.join(DATA, "qrels.th.dev.tsv"))
    cand = sorted((q for q in rel if rel[q] and q in topics), key=int)
    rng = np.random.default_rng(SEED)
    pick = sorted(rng.choice(len(cand), size=min(NQ, len(cand)), replace=False))
    qids = [cand[i] for i in pick]
    need = set()
    for q in qids:
        need |= rel[q]
    print("queries picked", len(qids), "relevant docids needed", len(need), flush=True)

    rel_docs, rand_docs, seen = {}, [], set()
    n_lines = 0
    n_rand_seen = 0
    reservoir = NDOCS_TARGET - len(need)
    for fn in ("docs-0.jsonl.gz", "docs-1.jsonl.gz"):
        path = os.path.join(DATA, fn)
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                n_lines += 1
                d = json.loads(line)
                did = d.get("docid") or d.get("_id")
                if did in need:
                    rel_docs[did] = d
                    seen.add(did)
                elif did not in seen:
                    seen.add(did)
                    # deterministic reservoir sample of the non-relevant docs
                    if len(rand_docs) < reservoir:
                        rand_docs.append(d)
                    else:
                        j = int(rng.integers(0, n_rand_seen + 1))
                        if j < reservoir:
                            rand_docs[j] = d
                    n_rand_seen += 1
        print(fn, "scanned", n_lines, "kept rel", len(rel_docs), "rand", len(rand_docs), flush=True)

    docs = list(rel_docs.values()) + rand_docs
    docs = docs[: max(NDOCS_TARGET, len(rel_docs))]
    doc_ids = [d.get("docid") or d.get("_id") for d in docs]
    idx = {d: i for i, d in enumerate(doc_ids)}

    with open(os.path.join(OUT, "corpus.jsonl"), "w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps({"docid": d.get("docid") or d.get("_id"),
                                "title": d.get("title") or "", "text": d.get("text") or ""},
                               ensure_ascii=False) + "\n")
    with open(os.path.join(OUT, "queries.jsonl"), "w", encoding="utf-8") as f:
        for q in qids:
            f.write(json.dumps({"qid": q, "text": topics[q]}, ensure_ascii=False) + "\n")
    rel_idx = {}
    with open(os.path.join(OUT, "qrels.tsv"), "w", encoding="utf-8") as f:
        for q in qids:
            hit = sorted(idx[d] for d in rel[q] if d in idx)
            rel_idx[q] = hit
            for i in hit:
                f.write(f"{q}\t{i}\n")

    # query groups that share a relevant document (real "similar" set)
    by_doc = {}
    for q in qids:
        for i in rel_idx[q]:
            by_doc.setdefault(i, []).append(q)
    groups = [g for g in by_doc.values() if len(g) > 1]
    stats = {
        "source": "MIRACL Thai dev (miracl/miracl topics+qrels, miracl/miracl-corpus)",
        "seed": SEED, "n_queries": len(qids), "n_docs": len(docs),
        "n_relevant_docids_needed": len(need), "n_relevant_docids_found": len(rel_docs),
        "missing_relevant": sorted(need - set(rel_docs))[:20],
        "n_missing_relevant": len(need - set(rel_docs)),
        "corpus_lines_scanned": n_lines,
        "rel_per_query": {q: len(rel_idx[q]) for q in qids},
        "shared_rel_docs": len(groups),
        "queries_in_shared_groups": len({q for g in groups for q in g}),
    }
    with open(os.path.join(OUT, "prep_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in stats.items() if k not in ("rel_per_query", "missing_relevant")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
