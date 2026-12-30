"""Totem promotion to a lower Matryoshka tier (2026-12-21)

Question (owner): when totems multiply, promote the cold ones to a lower
Matryoshka tier (store the 256-d prefix) instead of keeping all 768-d.

This probe measures the FIDELITY of that promotion on real SciFact vectors
(nomic-embed-text-v2-moe, 768-d, Matryoshka-trained 768/512/256):

  score = (1-a) * cos768(q, x) + a * cos_d(t, x[:d])      d = 768 or 256

with t = the totem vector, L2-normalised after truncation. The same totem is
used in both arms, so the only difference is the dimension at which the totem
term is evaluated.

Two totem sources:
  oracle  - t = mean of the query's relevant docs (upper-bound fidelity; leaks
            qrels by construction, so recall here is NOT evidence of benefit)
  round1  - t = mean of the top-2 docs of the plain 768 baseline (no qrels;
            this one can show whether a real totem's benefit survives)

Also measured: top-10 overlap between the two arms, top-1 agreement, and the
"gear" variant (shortlist B by the 256-d mixed score, rescore at 768 without
the totem term).

Nothing is written by this script.
"""
import json
import os
import sys

import numpy as np

B = os.environ.get(
    "SCIFACT_BUILD",
    r"D:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10\build",
)
if len(sys.argv) > 1:
    B = sys.argv[1]
D_SHORT = 256
KS = (10,)
ALPHAS = (1 / 64, 1 / 32, 1 / 16, 1 / 8, 1 / 4)
GEAR_B = 100


def norm(X):
    return X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)


meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8"))
dim = meta["dim"]
docs = np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim)
qv = np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim)

rel_mapped = {}
for qi, rel in enumerate(meta["rel"]):
    if not rel:
        continue
    r = {int(x) for x in rel if 0 <= int(x) < docs.shape[0]}
    if r:
        rel_mapped[qi] = r
qidx = sorted(rel_mapped)
print(f"docs {docs.shape}  queries-with-qrels {len(qidx)}  dim {dim}")

Dn = norm(docs)
Qn = norm(qv[qidx])
R = [rel_mapped[qi] for qi in qidx]
base = Qn @ Dn.T                                  # (Q, N) exact 768 score


def recall_at10(S):
    top = np.argsort(-S, axis=1)[:, :10]
    return float(np.mean([sum(1 for x in row if x in rel) / min(len(rel), 10)
                          for row, rel in zip(top, R)]))


def top10(S):
    return np.argsort(-S, axis=1)[:, :10]


def totem_matrix(kind):
    T = np.zeros((len(qidx), dim), dtype=np.float32)
    for n in range(len(qidx)):
        if kind == "oracle":
            src = list(R[n])
        else:
            src = list(np.argsort(-base[n])[:2])
        T[n] = norm(docs[src].mean(axis=0)[None])[0]
    return T


def run(kind):
    T = totem_matrix(kind)
    T_short = norm(T[:, :D_SHORT])
    D_short = norm(docs[:, :D_SHORT])
    term768 = T @ Dn.T
    term256 = T_short @ D_short.T
    print(f"\n== totem source: {kind} ==")
    print(f"  baseline (no totem)            recall@10 = {recall_at10(base):.4f}")
    print(f"  {'alpha':>6} {'mix768':>7} {'mix256':>7} {'delta':>7} "
          f"{'top10 ov':>8} {'top1 eq':>7} {'gear256/768':>11}")
    for a in ALPHAS:
        S768 = (1 - a) * base + a * term768
        S256 = (1 - a) * base + a * term256
        r768, r256 = recall_at10(S768), recall_at10(S256)
        o10 = float(np.mean([len(set(x) & set(y)) / 10
                             for x, y in zip(top10(S768), top10(S256))]))
        o1 = float(np.mean(np.argmax(S768, axis=1) == np.argmax(S256, axis=1)))
        cand = np.argsort(-S256, axis=1)[:, :GEAR_B]
        gear = np.zeros_like(S256)
        rows = np.arange(len(qidx))[:, None]
        gear[rows, cand] = base[rows, cand]
        print(f"  {a:6.4f} {r768:7.4f} {r256:7.4f} {r256 - r768:+7.4f} "
              f"{o10:8.3f} {o1:7.3f} {recall_at10(gear):11.4f}")
    # energy kept by the 256 prefix of the totems
    e = (T[:, :D_SHORT] ** 2).sum(axis=1)
    print(f"  totem energy kept at {D_SHORT}: mean {e.mean():.3f} "
          f"p5 {np.percentile(e, 5):.3f} p95 {np.percentile(e, 95):.3f}")


run("oracle")
run("round1")

N = docs.shape[0]
print("\ncost accounting (dot-products per query):")
print(f"  mix768: {N}*768 base + {N}*768 totem = {2 * N * dim:,}")
print(f"  mix256: {N}*768 base + {N}*256 totem = {N * dim + N * D_SHORT:,} "
      f"({(N * dim + N * D_SHORT) / (2 * N * dim):.1%} of mix768)")
print(f"  totem term alone is {dim / D_SHORT:.0f}x cheaper; storage is "
      f"{dim / D_SHORT:.0f}x smaller ({dim * 4} -> {D_SHORT * 4} bytes/totem)")
