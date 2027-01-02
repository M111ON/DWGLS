"""Wave line-2 (peak-taming) variants test (probe).

Owner rule under test: tame ONLY outliers above 2-2.5x the causal
running average of recently seen values; small peaks pass untouched.
Variants (all operate on the rendered circle wavelet stream, row-major
(code,t,ch); fidelity = MAE vs that stream after untame):
  A batch-p90   : existing engine rule (ee.tame/untame mirror)
  B causal-mult : trigger |v|>k*runmean(W=64); split v=gauge*residual,
                  gauge fp16 |v|/2, residual stored sign*2 (+sign bit)
  C causal-add  : trigger same; stored=round(sign*k*runmean),
                  side excess fp16 (v-stored)
  D none        : reference (no taming, side=0)
Example sequence from owner design traced through B and C.
Writes LINE2-VARIANTS-LEDGER.md + receipts/line2_variants.txt.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import epicycle_engine as ee  # noqa: E402
from run_fullmodel_probe import parse_gguf, dequant  # noqa: E402

sf = ee.sf
W = 64
EXAMPLE = [1, 2, 1, 2, 1, 1, 8, 1, 2, -6, 1, 2, 1]


def causal_means(a):
    """Mean of previous up-to-W values (excluding current), per index."""
    cs = np.concatenate([[0.0], np.cumsum(a)])
    idx = np.arange(len(a))
    lo = np.maximum(0, idx - W)
    cnt = np.maximum(idx - lo, 1)
    mean_prev = (cs[idx] - cs[lo]) / cnt
    mean_prev[0] = a[0]
    return mean_prev


def variant_b(S, k):
    a = np.abs(S.astype(np.float64))
    mean_prev = causal_means(a)
    trig = (a > k * mean_prev) & (np.arange(len(S)) > 0)
    rec = S.astype(np.float64).copy()
    g = np.abs(S[trig].astype(np.float64)) / 2.0
    g16 = g.astype(np.float16).astype(np.float64)
    rec[trig] = np.sign(S[trig]) * 2.0 * g16
    side = (len(S) + 7) // 8 + int(trig.sum()) * 2 + (int(trig.sum()) + 7) // 8
    return rec, trig, side


def variant_c(S, k):
    a = np.abs(S.astype(np.float64))
    mean_prev = causal_means(a)
    trig = (a > k * mean_prev) & (np.arange(len(S)) > 0)
    rec = S.astype(np.float64).copy()
    cap = np.sign(S[trig]) * np.rint(k * mean_prev[trig])
    excess16 = (S[trig].astype(np.float64) - cap).astype(np.float16).astype(np.float64)
    rec[trig] = cap + excess16
    side = (len(S) + 7) // 8 + int(trig.sum()) * 2
    return rec, trig, side


def trace_example():
    S = np.asarray(EXAMPLE, dtype=np.int64)
    a = np.abs(S.astype(np.float64))
    mean_prev = causal_means(a)
    print("EXAMPLE sequence trace (W=64 causal, k=2.25):", flush=True)
    rec_b, trig_b, _ = variant_b(S, 2.25)
    _r, trig_c, _s = variant_c(S, 2.25)
    for i, v in enumerate(EXAMPLE):
        print(f"  i={i} v={v} runmean_prev={mean_prev[i]:.3f} "
              f"trigB={bool(trig_b[i])} trigC={bool(trig_c[i])} recB={rec_b[i]:.1f}",
              flush=True)


def main():
    path = r"D:\models\qwen2.5-0.5b-instruct-q8_0.gguf"
    _a, tensors, ds = parse_gguf(path)
    mm = np.memmap(path, dtype=np.uint8, mode="r")
    meta = [t for t in tensors if t[0] == "blk.0.ffn_gate.weight"][0]
    ne = 1
    for d in meta[1]:
        ne *= int(d)
    nb = (ne // 32) * 34
    vals = dequant(bytes(mm[ds + meta[3]: ds + meta[3] + nb]), meta[2], ne)
    A = 16384
    s = A / float(np.abs(vals).max())
    take = 262144 * 8
    w = np.clip(np.rint(vals[:take] * s), -A, A).astype(np.int32).reshape(-1, 8)
    wave = np.zeros((262144, 8, 2), dtype=np.int32)
    wave[:, :, 0] = w
    shapes = sf.make_shape_set("circle")
    codes, _, _ = sf.decode(wave, shapes)
    rend = sf.encode(codes, shapes)
    S = rend.reshape(-1).astype(np.int64)
    n = len(S)
    rows = []
    # D none
    rows.append(("D none", 0, 0, 524288, 0.0, 0.0))
    # A batch p90 via engine mirror
    tamed, flags, alpha, T = ee.tame(rend)
    untamed = ee.untame(tamed, flags, alpha, T)
    mae_a = float(np.abs(untamed.reshape(-1).astype(np.float64) - S.astype(np.float64)).mean())
    side_a = (n + 7) // 8 + 12
    rows.append(("A batch-p90 (current)", int(flags.sum()), side_a, 524288, mae_a,
                 float(np.abs(untamed.reshape(-1).astype(np.float64) - S.astype(np.float64)).max())))
    # B mult at k values
    for k in (2.0, 2.25, 2.5):
        rec, trig, side = variant_b(S, k)
        mae = float(np.abs(rec - S.astype(np.float64)).mean())
        mx = float(np.abs(rec - S.astype(np.float64)).max())
        rows.append((f"B causal-mult k={k}", int(trig.sum()), side, 524288, mae, mx))
    # C add at k=2.25
    rec, trig, side = variant_c(S, 2.25)
    mae = float(np.abs(rec - S.astype(np.float64)).mean())
    mx = float(np.abs(rec - S.astype(np.float64)).max())
    rows.append(("C causal-add k=2.25", int(trig.sum()), side, 524288, mae, mx))

    print(f"samples={n} stream_int32_bytes={n * 4}", flush=True)
    for (nm, tr, side, _sb, mae, mx) in rows:
        print(f"{nm}: triggers={tr} ({100.0 * tr / n:.3f}%) side={side} B "
              f"side+stream={side + n * 4} MAE={mae:.3f} maxerr={mx:.1f}", flush=True)
    trace_example()
    lines = [
        "# Wave line-2 variants ledger (generated by line2_variants_probe.py)",
        "",
        "- Stream: rendered circle wavelet of blk.0.ffn_gate sample "
        "(262144 codes x 16 samples = 4,194,304 values, row-major).",
        "- Fidelity = MAE vs that stream after untame (taming loss isolated).",
        "- Causal mean: previous up-to-64 values, trigger |v| > k*mean.",
        "",
        "| variant | triggers | trig % | side B | side+stream B | MAE | maxerr |",
        "|---|---|---|---|---|---|---|",
    ]
    for (nm, tr, side, _sb, mae, mx) in rows:
        lines.append(f"| {nm} | {tr} | {100.0 * tr / n:.3f} | {side} | {side + n * 4} | {mae:.3f} | {mx:.1f} |")
    lines += [
        "",
        "## Reading",
        "- A (current batch rule) flags 10% of samples by construction (p90).",
        "- B/C trigger only causal outliers; side bytes scale with triggers.",
        "- Owner-example trace printed in receipt/run log (8 and -6 trigger;",
        "  small values pass untouched).",
        "- Probe only; engine setting integration is a later slice.",
    ]
    with open(os.path.join(HERE, "LINE2-VARIANTS-LEDGER.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    rec_dir = os.path.join(HERE, "receipts")
    os.makedirs(rec_dir, exist_ok=True)
    receipt = [f"SAMPLES {n} STREAM_INT32_BYTES {n * 4}"]
    for (nm, tr, side, _sb, mae, mx) in rows:
        receipt.append(f"{nm} triggers={tr} side={side} total={side + n * 4} "
                       f"MAE={mae:.3f} maxerr={mx:.1f}")
    with open(os.path.join(rec_dir, "line2_variants.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(receipt) + "\n")
    print("LINE2-VARIANTS-LEDGER.md written; receipt: receipts/line2_variants.txt", flush=True)


if __name__ == "__main__":
    main()
