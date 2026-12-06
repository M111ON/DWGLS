#!/usr/bin/env python3
"""
vector_equation_probe.py -- can a real weight vector be replaced by a SHORT equation that recomputes its values?   2026-11-28
Model: I:\\model\\Qwen2.5-0.5B-Instruct-Q8_0.gguf (read-only).  Vectors = rows of length 896 (dequantized Q8_0).
"Equation" = K terms of an orthonormal DCT-II (smooth-curve / Fourier family; Gabor/epicycles are the same family).
  lowK = first K frequencies (no index cost)      topK = K largest terms (upper bound, needs K indices too)
Also tests an address-defined reorder (stride 37 over the 896 positions) and a Gaussian baseline of equal length.
Metric: cosine(original, reconstruction) and relative L2 error.  Structural/measurement only, nothing written back.
"""
import json, math, sys
import numpy as np
from gguf import GGUFReader
from gguf.quants import dequantize

PATH = r"I:\model\Qwen2.5-0.5B-Instruct-Q8_0.gguf"
L, NROWS = 896, 96
rng = np.random.default_rng(0)

n = np.arange(L)
C = np.sqrt(2.0 / L) * np.cos(np.pi * (n[None, :] + 0.5) * n[:, None] / L); C[0] /= np.sqrt(2)   # C @ x = DCT, C.T = inverse

def recon(x, K, mode):
    c = C @ x
    if mode == "low":
        keep = np.zeros(L, bool); keep[:K] = True
    else:
        keep = np.zeros(L, bool); keep[np.argsort(-np.abs(c))[:K]] = True
    return C.T @ np.where(keep, c, 0.0)

def score(X, K, mode, perm=None):
    cs, es = [], []
    for x in X:
        y = x[perm] if perm is not None else x
        r = recon(y, K, mode)
        cs.append(float(y @ r / (np.linalg.norm(y) * np.linalg.norm(r) + 1e-30)))
        es.append(float(np.linalg.norm(y - r) / (np.linalg.norm(y) + 1e-30)))
    return round(float(np.mean(cs)), 3), round(float(np.mean(es)), 3)

def main():
    rd = GGUFReader(PATH)
    want = ["token_embd.weight", "blk.0.attn_q.weight", "blk.12.ffn_up.weight", "blk.23.ffn_gate.weight"]
    ts = {t.name: t for t in rd.tensors}
    perm37 = (37 * np.arange(L)) % L
    Ks = [L // 32, L // 16, L // 8, L // 4]
    out = {"L": L, "rows_per_tensor": NROWS, "Ks": Ks, "tensors": {}}
    for name in want:
        t = ts.get(name)
        if t is None or int(t.shape[0]) != L:
            out["tensors"][name] = "skipped (missing or ne0 != 896)"; continue
        nrows = int(t.shape[1])
        idx = np.sort(rng.choice(nrows, NROWS, replace=False))
        X = dequantize(t.data[idx], t.tensor_type).astype(np.float64).reshape(NROWS, L)
        res = {"type": str(t.tensor_type.name), "shape": [int(v) for v in t.shape]}
        for K in Ks:
            res["K=%d (%.1f%%)" % (K, 100 * K / L)] = {
                "lowK": score(X, K, "low"), "topK": score(X, K, "top"),
                "lowK_stride37_order": score(X, K, "low", perm37)}
        out["tensors"][name] = res
    G = rng.standard_normal((NROWS, L))
    out["gaussian_baseline"] = {"K=%d" % K: {"lowK": score(G, K, "low"), "topK": score(G, K, "top")} for K in Ks}
    smooth = np.cumsum(rng.standard_normal((NROWS, L)), 1); smooth -= smooth.mean(1, keepdims=True)
    out["smooth_random_walk_baseline"] = {"K=%d" % K: {"lowK": score(smooth, K, "low")} for K in Ks}
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()
