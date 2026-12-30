"""null_models.py - does each embed model separate real Thai queries from null ones?

Same 10,000-doc Thai corpus for every model. Query groups:
  real   300 MIRACL Thai dev queries (the corpus was built around them)
  null_a 100 random Thai character strings (5-30 chars)
  null_b 100 random ASCII keyboard mash
  null_c 100 real Thai questions from MIRACL train whose answers are NOT in this corpus
Metric per model: top-1 cosine over the corpus, AUC (real vs null) and the share of
null queries that pass the threshold that lets 90% of real queries through.
Each model is served by its own llama-server, then stopped.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import embed_v2 as E  # noqa: E402

PAR = os.path.dirname(HERE)
SRC = os.path.join(PAR, "build_intel")
EXE = r"D:\llama\llama-b13532-cuda13.5\llama-server.exe"
WD = r"D:\llama\llama-b13532-cuda13.5"
MODELS = [
    {"name": "nomic-v2-moe", "gguf": r"D:\models\nomic-embed-text-v2-moe.f16.gguf", "port": 18101,
     "qp": "search_query: ", "dp": "search_document: ", "reuse_docs": True, "reuse_q": True, "pool": "mean"},
    {"name": "e5-small", "gguf": r"D:\llama\multilingual-e5-small-q8_0-fixed.gguf", "port": 18102,
     "qp": "query: ", "dp": "passage: ", "reuse_docs": False, "reuse_q": False, "pool": "mean"},
    {"name": "qwen3-embed-0.6b", "gguf": r"D:\llama\Qwen3-Embedding-0.6B-Q8_0.gguf", "port": 18103,
     "qp": "", "dp": "", "reuse_docs": False, "reuse_q": False, "pool": None},
    {"name": "embeddinggemma-2", "gguf": r"D:\llama\embeddinggemma-2-Q8_0.gguf", "port": 18104,
     "qp": "task: search result | query: ", "dp": "title: none | text: ", "reuse_docs": False, "reuse_q": False,
     "pool": "mean"},
]


def norm(X):
    return X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)


def auc(pos, neg):
    v = np.concatenate([pos, neg])
    order = np.argsort(v, kind="mergesort")
    ranks = np.empty(len(v), float)
    ranks[order] = np.arange(1, len(v) + 1)
    # average ranks for ties
    sv = v[order]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + j + 2) / 2
        i = j + 1
    rp = ranks[:len(pos)].sum()
    return float((rp - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def make_null():
    rng = np.random.default_rng(42)
    thai = [chr(c) for c in range(0x0E01, 0x0E4F) if c not in (0x0E3B, 0x0E3C, 0x0E3D, 0x0E3E)]
    null_a = ["".join(rng.choice(thai, size=int(rng.integers(5, 31)))) for _ in range(100)]
    keys = list("asdfghjklqwertyuiopzxcvbnm1234567890") + [" ", "-", "_", "."]
    null_b = ["".join(rng.choice(keys, size=int(rng.integers(5, 41)))) for _ in range(100)]
    corpus_ids = set(json.load(open(os.path.join(SRC, "meta.json"), encoding="utf-8"))["doc_ids"])
    qrels, topics = {}, {}
    for line in open(os.path.join(PAR, "data", "qrels.th.train.tsv"), encoding="utf-8"):
        p = line.split()
        if len(p) == 4 and p[0] != "qid" and int(p[3]) > 0:
            qrels.setdefault(p[0], set()).add(p[2])
    for line in open(os.path.join(PAR, "data", "topics.th.train.tsv"), encoding="utf-8"):
        p = line.rstrip("\n").split("\t", 1)
        if len(p) == 2:
            topics[p[0]] = p[1]
    out_ids = sorted((q for q in qrels if q in topics and not (qrels[q] & corpus_ids)), key=int)[:100]
    null_c = [topics[q] for q in out_ids]
    return {"null_a": null_a, "null_b": null_b, "null_c": null_c}


def run_model(m, corpus, real_q, nulls, nomic_docs=None, nomic_q=None):
    E.BASE = f"http://127.0.0.1:{m['port']}"
    log = os.path.join(HERE, f"null_{m['name']}.log")
    srv = subprocess.Popen([EXE, "-m", m["gguf"], "--host", "127.0.0.1", "--port", str(m["port"]),
                           "--embeddings"] + (["--pooling", m["pool"]] if m["pool"] else []) +
                          ["-c", "2048", "-b", "2048", "--ubatch-size", "2048", "-ngl", "99"],
                          cwd=WD, stdout=open(log, "w"), stderr=subprocess.STDOUT)
    try:
        ok = False
        for _ in range(90):
            time.sleep(1)
            try:
                urllib.request.urlopen(E.BASE + "/health", timeout=2).read()
                ok = True
                break
            except Exception:
                pass
        if not ok:
            raise RuntimeError("server not healthy: " + m["name"])
        t0 = time.time()
        if m["reuse_docs"]:
            docs = nomic_docs
        else:
            docs, _, _, _ = E.embed([(c["title"] + " " + c["text"]).strip() for c in corpus], m["dp"])
        if m["reuse_q"]:
            qreal = nomic_q
        else:
            qreal, _, _, _ = E.embed(real_q, m["qp"])
        qnull = {k: E.embed(v, m["qp"])[0] for k, v in nulls.items()}
        print(m["name"], "embedded in", round(time.time() - t0), "s", docs.shape, flush=True)
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=20)
        except Exception:
            srv.kill()
    Dn = norm(docs)
    top1 = lambda Q: (norm(Q) @ Dn.T).max(1)
    tr = top1(qreal)
    res = {"model": m["name"], "dim": int(docs.shape[1]), "real_top1_mean": float(tr.mean()),
           "real_top1_p10": float(np.percentile(tr, 10))}
    thr = float(np.percentile(tr, 10))
    for k, Q in qnull.items():
        tn = top1(Q)
        res[k] = {"mean": float(tn.mean()), "p50": float(np.percentile(tn, 50)),
                  "p90": float(np.percentile(tn, 90)), "auc": auc(tr, tn),
                  "pass_at_real90": float((tn >= thr).mean())}
        print(f"  {k}: top1 mean {tn.mean():.3f} p90 {np.percentile(tn, 90):.3f} "
              f"AUC {res[k]['auc']:.3f} pass@real90 {res[k]['pass_at_real90']:.2f}", flush=True)
    return res


def main():
    corpus = [json.loads(l) for l in open(os.path.join(PAR, "build", "corpus.jsonl"), encoding="utf-8") if l.strip()]
    meta = json.load(open(os.path.join(SRC, "meta.json"), encoding="utf-8"))
    qrows = {q["qid"]: q["text"] for q in
             (json.loads(l) for l in open(os.path.join(PAR, "build", "queries.jsonl"), encoding="utf-8"))}
    real_q = [qrows[q] for q in meta["query_ids"]]
    nomic_docs = np.fromfile(os.path.join(SRC, "docs.f32"), dtype=np.float32).reshape(-1, meta["dim"])
    nomic_q = np.fromfile(os.path.join(SRC, "queries.f32"), dtype=np.float32).reshape(-1, meta["dim"])
    nulls = make_null()
    json.dump(nulls, open(os.path.join(HERE, "null_queries.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    out = []
    for m in MODELS:
        if not os.path.exists(m["gguf"]):
            print("missing:", m["gguf"], flush=True)
            continue
        try:
            out.append(run_model(m, corpus, real_q, nulls, nomic_docs, nomic_q))
        except Exception as e:
            print("FAILED", m["name"], repr(e)[:300], flush=True)
            out.append({"model": m["name"], "error": repr(e)[:300]})
        json.dump(out, open(os.path.join(HERE, "null_models_results.json"), "w"), indent=1)
    json.dump(out, open(os.path.join(HERE, "null_models_results.json"), "w"), indent=1)
    print(json.dumps(out, indent=1)[:2000])


if __name__ == "__main__":
    main()
