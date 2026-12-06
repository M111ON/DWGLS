#!/usr/bin/env python3
"""cross_row_structure_poc.py -- is there structure ACROSS rows of a real weight matrix?
Tests low-rank / shared-basis hypothesis: SVD singular-value decay, effective rank,
reconstruction error at various ranks, vs Gaussian random matrix of same shape.
Structural/measurement only, read-only model.
"""
import json, time
import numpy as np
from gguf import GGUFReader
from gguf.quants import dequantize

PATH = r"I:\model\Qwen2.5-0.5B-Instruct-Q8_0.gguf"
rng = np.random.default_rng(7)

def svd_stats(W, ranks):
    # W: (m, n) float64
    s = np.linalg.svd(W, compute_uv=False)
    energy = s**2
    cum = np.cumsum(energy) / (energy.sum() + 1e-30)
    m, n = W.shape
    out = {
        "shape": [m, n],
        "n_singular": int(s.shape[0]),
        "top5_sv": [round(float(x), 4) for x in s[:5]],
        "sv_ratio_s1_slast": round(float(s[0] / (s[-1] + 1e-30)), 3),
        "rank_90pct_energy": int(np.searchsorted(cum, 0.90) + 1),
        "rank_99pct_energy": int(np.searchsorted(cum, 0.99) + 1),
        "rank_99.9pct_energy": int(np.searchsorted(cum, 0.999) + 1),
        "recon_relerr": {},
    }
    # reconstruction relative L2 error at given ranks using top-r SVD
    U, S, Vt = np.linalg.svd(W, full_matrices=False)
    for r in ranks:
        r = min(r, S.shape[0])
        Wr = (U[:, :r] * S[:r]) @ Vt[:r, :]
        rel = float(np.linalg.norm(W - Wr) / (np.linalg.norm(W) + 1e-30))
        out["recon_relerr"][str(r)] = round(rel, 4)
    # Gaussian baseline same shape
    G = rng.standard_normal(W.shape).astype(np.float64)
    # normalize scale to match W frobenius? keep raw; compare ratios
    sG = np.linalg.svd(G, compute_uv=False)
    eG = sG**2; cumG = np.cumsum(eG) / (eG.sum() + 1e-30)
    out["gaussian_baseline"] = {
        "rank_90pct_energy": int(np.searchsorted(cumG, 0.90) + 1),
        "rank_99pct_energy": int(np.searchsorted(cumG, 0.99) + 1),
        "sv_ratio_s1_slast": round(float(sG[0] / (sG[-1] + 1e-30)), 3),
    }
    return out

def main():
    rd = GGUFReader(PATH)
    ts = {t.name: t for t in rd.tensors}
    targets = [
        "blk.0.attn_q.weight",
        "blk.12.attn_q.weight",
        "blk.23.attn_q.weight",
        "blk.0.ffn_up.weight",
        "blk.12.ffn_up.weight",
        "blk.23.ffn_gate.weight",
        "token_embd.weight",
    ]
    # row counts to cap heavy SVD (token_embd is 151936x896 -> subsample rows)
    MAXROWS = 2048
    ranks = [1, 2, 4, 8, 16, 32, 64, 128]
    out = {"model": PATH, "max_rows_used": MAXROWS, "tensors": {}}
    for name in targets:
        t = ts.get(name)
        if t is None:
            out["tensors"][name] = "missing"; continue
        W = dequantize(t.data, t.tensor_type).astype(np.float64)
        # W shape from gguf: (ne0, ne1, ...) -> reshape to 2D
        shape = [int(v) for v in t.shape]
        if len(shape) < 2:
            out["tensors"][name] = "not 2D"; continue
        W = W.reshape(shape[1], shape[0]) if W.ndim == 2 else W.reshape(-1, shape[0])
        # dequantize may return (ne0*ne1...) flattened; ensure 2D
        if W.ndim != 2:
            W = W.reshape(-1, shape[0])
        if W.shape[0] > MAXROWS:
            idx = np.sort(rng.choice(W.shape[0], MAXROWS, replace=False))
            W = W[idx]
        t0 = time.time()
        stats = svd_stats(W, ranks)
        stats["elapsed_s"] = round(time.time() - t0, 2)
        out["tensors"][name] = stats
        print(name, stats["rank_90pct_energy"], stats["rank_99pct_energy"], stats["recon_relerr"], flush=True)
    json.dump(out, open("cross_row_structure_results.json", "w"), indent=1)
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()