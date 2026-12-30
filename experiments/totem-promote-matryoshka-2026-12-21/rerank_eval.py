# Cross-encoder check on SciFact (2026-12-21). Runs on Aventador via stdin; reads data there, writes nothing.
import json, os, sys, time
os.environ.setdefault("HF_HOME", os.path.join(os.environ.get("TEMP", "."), "hf"))
import numpy as np, torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from sklearn.metrics import roc_auc_score

ROOT = r"I:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10"
B, DATA = ROOT + r"\build", ROOT + r"\data\scifact"
MODEL = os.environ.get("CE_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
K, MAXLEN = 30, 384

meta = json.load(open(B + r"\meta.json", encoding="utf-8")); dim = meta["dim"]
docs = np.fromfile(B + r"\docs.f32", dtype=np.float32).reshape(-1, dim)
qv = np.fromfile(B + r"\queries.f32", dtype=np.float32).reshape(-1, dim)
corpus = [json.loads(l) for l in open(DATA + r"\corpus.jsonl", encoding="utf-8") if l.strip()]
queries = [json.loads(l) for l in open(DATA + r"\queries.jsonl", encoding="utf-8") if l.strip()]
assert len(corpus) == docs.shape[0] and len(queries) == qv.shape[0]
dtext = [((c.get("title") or "") + ". " + (c.get("text") or "")) for c in corpus]
rel = {i: {int(x) for x in r} for i, r in enumerate(meta["rel"]) if r}
qs = sorted(rel)
print("queries with qrels", len(qs), "model", MODEL, flush=True)

S = qv[qs] @ docs.T
cand = np.argsort(-S, axis=1)[:, :K]

tok = AutoTokenizer.from_pretrained(MODEL)
model = AutoModelForSequenceClassification.from_pretrained(MODEL).eval()
dev = "cpu"
try:
    if torch.cuda.is_available():
        model.to("cuda"); x = tok(["a"], ["b"], return_tensors="pt").to("cuda")
        with torch.no_grad(): model(**x)
        dev = "cuda"
except Exception as e:
    print("cuda failed, cpu:", str(e)[:80]); model.to("cpu")
print("device", dev, flush=True)

pairs = [(qi, int(d)) for r, qi in enumerate(qs) for d in cand[r]]
logit = np.zeros(len(pairs), np.float32); t0 = time.time(); BS = 32
for i in range(0, len(pairs), BS):
    ch = pairs[i:i + BS]
    x = tok([queries[q]["text"] for q, _ in ch], [dtext[d] for _, d in ch],
            truncation="only_second", max_length=MAXLEN, padding=True, return_tensors="pt").to(dev)
    with torch.no_grad(): out = model(**x).logits
    logit[i:i + len(ch)] = out.reshape(len(ch), -1)[:, 0].float().cpu().numpy()
    if (i // BS) % 40 == 0: print(f"{i}/{len(pairs)} {time.time()-t0:.0f}s", flush=True)
sig = 1 / (1 + np.exp(-logit))

N = len(qs)
y = np.array([[int(d in rel[qi]) for d in cand[r]] for r, qi in enumerate(qs)])
cs = np.take_along_axis(S, cand, axis=1)
ce = sig.reshape(N, K)

def recall10(order):
    top = np.take_along_axis(cand, order[:, :10], axis=1)
    return float(np.mean([sum(1 for d in top[r] if d in rel[qi]) / min(len(rel[qi]), 10) for r, qi in enumerate(qs)]))
o_cos = np.argsort(-cs, axis=1); o_ce = np.argsort(-ce, axis=1)
print(f"\nrecall@10 (cand top-{K}): cosine {recall10(o_cos):.4f}  cross-encoder {recall10(o_ce):.4f}")
top1_cos = np.take_along_axis(y, o_cos[:, :1], axis=1)[:, 0].mean()
top1_ce = np.take_along_axis(y, o_ce[:, :1], axis=1)[:, 0].mean()
print(f"top-1 precision: cosine {top1_cos:.3f}  cross-encoder {top1_ce:.3f}")
ok = [r for r in range(N) if 0 < y[r].sum() < K]
print(f"pair AUC (relevant vs not, within each query, mean over {len(ok)} queries): "
      f"cosine {np.mean([roc_auc_score(y[r], cs[r]) for r in ok]):.3f}  cross-encoder {np.mean([roc_auc_score(y[r], ce[r]) for r in ok]):.3f}")
print(f"pooled pair AUC: cosine {roc_auc_score(y.ravel(), cs.ravel()):.3f}  cross-encoder {roc_auc_score(y.ravel(), ce.ravel()):.3f}")

print("\nacceptance signal = top-1 of each ranking passes threshold (false accept = top-1 not in qrels)")
print(f"{'thr':>5} | {'CE accepted':>11} {'CE precision':>12} | {'cos accepted':>12} {'cos precision':>13}")
top1_ce_score = ce[np.arange(N), o_ce[:, 0]]; top1_ce_y = np.take_along_axis(y, o_ce[:, :1], axis=1)[:, 0]
top1_cs_score = cs[np.arange(N), o_cos[:, 0]]; top1_cs_y = np.take_along_axis(y, o_cos[:, :1], axis=1)[:, 0]
for t in (0.1, 0.3, 0.5, 0.7, 0.9, 0.97):
    m = top1_ce_score >= t
    ce_s = f"{m.mean():11.2f} {top1_ce_y[m].mean() if m.any() else float('nan'):12.3f}"
    q = np.quantile(top1_cs_score, 1 - m.mean()) if m.any() else 1.0   # same acceptance rate for cosine
    mc = top1_cs_score >= q
    print(f"{t:5.2f} | {ce_s} | {mc.mean():12.2f} {top1_cs_y[mc].mean() if mc.any() else float('nan'):13.3f}")

print("\ncalibration of CE sigmoid (all candidate pairs): bin -> n, observed relevant rate")
bins = [0, 0.01, 0.05, 0.2, 0.5, 0.8, 1.01]
for lo, hi in zip(bins[:-1], bins[1:]):
    m = (ce.ravel() >= lo) & (ce.ravel() < hi)
    if m.any(): print(f"  [{lo:.2f},{min(hi,1):.2f}) n={int(m.sum()):5d} rel_rate={y.ravel()[m].mean():.3f}")
print("note: SciFact qrels are incomplete, so some 'not relevant' pairs may be unlabeled true matches")
