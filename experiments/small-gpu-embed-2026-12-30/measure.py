"""measure.py — precomputed embeddings for a SMALL GPU: how light, how reliable?

Scenario: embeddings are computed ahead (offline) and stored quantized;
the small GPU (4 GB class) only holds the stored corpus and scores queries
(query embedding itself stays exact f32). Reliability = recall@10 and
top-10 overlap against the exact-f32 ranking on the same vectors.
Lightness = bytes/vector resident, projected to 1M docs vs a 4 GB budget.

Data (already on disk, not regenerated):
  experiments/totem-thai-2026-12-21/null_test/bge_docs.npy   10000x1024 f32
  experiments/totem-thai-2026-12-21/null_test/bge_real.npy      300x1024 f32 (queries)
NOTE: bge_real is taken as the query set as stored; relevance qrels are not
available here, so "reliability" is measured as self-consistency of the
quantized ranking vs the exact ranking (quantization damage), which is the
question that decides whether precomputed-light storage can be trusted.
"""
import numpy as np, sys

DOCS = r'experiments\totem-thai-2026-12-21\null_test\bge_docs.npy'
QUER = r'experiments\totem-thai-2026-12-21\null_test\bge_real.npy'
K = 10

def norm_rows(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.maximum(n, 1e-12)

def topk(q, d, k=K):
    return np.argpartition(-(q @ d.T), k, axis=1)[:, :k]

def recall_at_k(ref, got, k=K):
    hits = [len(set(r) & set(g)) for r, g in zip(ref, got)]
    h = np.array(hits, dtype=float)
    return h.mean() / k, h

docs_raw = np.load(DOCS).astype(np.float32)
quer_raw = np.load(QUER).astype(np.float32)
print(f'docs={docs_raw.shape} queries={quer_raw.shape} dtype=f32')
print(f'doc row-norm mean={np.linalg.norm(docs_raw,axis=1).mean():.4f} '
      f'query row-norm mean={np.linalg.norm(quer_raw,axis=1).mean():.4f}')
docs = norm_rows(docs_raw); quer = norm_rows(quer_raw)
ref = topk(quer, docs)
# sanity: exact top1 cosine distribution (same-space check)
top1 = (quer @ docs[ref[:, 0], :].T).diagonal() if False else \
       np.einsum('ij,ij->i', quer, docs[ref[:, 0]])
print(f'exact top1 cosine: mean={top1.mean():.3f} p10={np.percentile(top1,10):.3f} min={top1.min():.3f}')

def dequant_int8(d):
    scale = np.max(np.abs(d), axis=1, keepdims=True) / 127.0
    q = np.round(d / np.maximum(scale, 1e-12)).astype(np.int8)
    return q.astype(np.float32) * scale

variants = {
    'f32 exact (baseline)': (docs, docs.itemsize * docs.shape[1]),
    'f16': (norm_rows(docs.astype(np.float16).astype(np.float32)),
            2 * docs.shape[1]),
    'int8 per-vector': (norm_rows(dequant_int8(docs)),
                        1 * docs.shape[1] + 4),
    'f16 dim256 (truncate)': (norm_rows(docs[:, :256].astype(np.float16).astype(np.float32)),
                              2 * 256),
    'f32 dim256 (truncate)': (norm_rows(docs[:, :256].copy()), 4 * 256),
    'binary sign (1-bit)': (norm_rows(np.where(docs >= 0, 1.0, -1.0).astype(np.float32)),
                            (docs.shape[1] + 7) // 8),
}

print(f'\n{"variant":<26} {"B/vec":>6} {"x1M docs":>10} {"recall@10":>10} {"min-decile":>10}')
results = {}
for name, (d, bpv) in variants.items():
    q = norm_rows(quer[:, :d.shape[1]]) if d.shape[1] != docs.shape[1] else quer
    got = topk(q, d)
    rec, hits = recall_at_k(ref, got)
    decile = np.percentile(hits, 10) / K
    results[name] = rec
    print(f'{name:<26} {bpv:>6} {bpv*1_000_000/1e9:>9.2f}G {rec:>10.4f} {decile:>10.2f}')

print('\n4 GB small-GPU budget check (corpus alone, 1M docs):')
for name, (_, bpp) in variants.items():
    gb = bpp * 1_000_000 / 1e9
    print(f'  {name:<26} {gb:5.2f} GB  {"FITS" if gb < 3.5 else "NO (leaves <0.5GB for runtime)"}')
print('\ndone')
