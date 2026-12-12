#!/usr/bin/env python3
"""ann_eval.py - the live ANN server on the fresh SciFact vectors, vs qrels.

Starts build/ann_search.exe on :8098 against the SciFact index built by
embed_scifact.py (anchors/order already regrown once), one server per search
budget, and scores top-10 against BEIR qrels and the exact ceiling.

    python ann_eval.py
"""
import json
import math
import os
import subprocess
import sys
import time
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "build")
ANN = r"I:\tools\ann"
EXE = os.path.join(ANN, "build", "ann_search.exe")
PORT = 8098
BASE = "http://127.0.0.1:%d" % PORT

ENV = {
    "ANN_INDEX_PATH": os.path.join(B, "ann_index.jsonl"),
    "ANN_ANCH_PATH": os.path.join(B, "ann_anchors.bin"),
    "ANN_ORDER_PATH": os.path.join(B, "ann_index.order"),
    "ANN_ROUTE_ORDER": "cos", "ANN_TOTEM_WARM": "1", "ANN_FLOAT_KERNEL": "1",
    "ANN_DOOR": "0", "ANN_DOOR_EXIT": "0",
}
BUDGETS = [("exact (all)", None), ("62.5%", 3238), ("40%", 2073), ("25%", 1296)]


def kill_port():
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Get-NetTCPConnection -LocalPort %d -State Listen -ErrorAction SilentlyContinue | "
                    "ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }" % PORT],
                   capture_output=True)


def wait_health(proc, timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc.poll() is not None:
            raise SystemExit("server exited early")
        try:
            urllib.request.urlopen(BASE + "/health", timeout=3).read()
            return
        except Exception:
            time.sleep(1)
    raise SystemExit("health timeout")


def search(vec, topk=10):
    body = json.dumps({"vec": vec, "topk": topk}).encode()
    req = urllib.request.Request(BASE + "/v1/state/search", data=body,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def dcg(gains):
    return sum(g / math.log2(i + 2) for i, g in enumerate(gains))


def main():
    meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
    did2i = {d: i for i, d in enumerate(meta["doc_ids"])}
    dim = meta["dim"]
    qv = np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim)
    qidx = [i for i, r in enumerate(meta["rel"]) if r]

    rows = []
    for name, budget in BUDGETS:
        kill_port()
        env = dict(os.environ, **ENV)
        if budget:
            env["LZ_SEARCH_BUDGET"] = str(budget)
        else:
            env.pop("LZ_SEARCH_BUDGET", None)
        proc = subprocess.Popen([EXE, "--serve", str(PORT)], cwd=ANN, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_health(proc)
            hits = []
            t0 = time.time()
            for qi in qidx:
                r = search([float(x) for x in qv[qi]])
                hits.append([h["sid"] for h in r["hits"]])
            ms = (time.time() - t0) / len(qidx) * 1000
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
        rec = nd = hit = 0.0
        for n, qi in enumerate(qidx):
            rel = set(meta["rel"][qi])
            got = [did2i.get(s, -1) for s in hits[n]]
            g = [1 if x in rel else 0 for x in got]
            hit += 1 if any(g) else 0
            rec += sum(g) / min(len(rel), 10)
            ideal = sorted([1] * min(len(rel), 10), reverse=True)
            nd += dcg(g) / (dcg(ideal) if ideal else 1)
        rows.append((name, rec / len(qidx), nd / len(qidx), hit / len(qidx), ms))
        print("ran %-12s %6.1f ms/query" % (name, ms), flush=True)

    print("\n%-14s %8s %8s %8s %8s" % ("ANN budget", "recall@10", "nDCG@10", "hit@10", "ms"))
    for r in rows:
        print("%-14s %8.4f %8.4f %8.4f %8.1f" % r)


if __name__ == "__main__":
    sys.exit(main())
