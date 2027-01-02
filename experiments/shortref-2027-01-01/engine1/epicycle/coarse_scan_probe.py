"""Coarse-scan add-ring counts (owner question).

During the coarse first pass, how many points force adding a ring?
Measured on Qwen samples (262144 codes each):
  A. residual per code after R rings (R=1..4, freqs 1..R): count of
     codes with max|residual| > tol for tol in {0,32,128,512} (A=16384
     scale) -> these codes need another ring at that tolerance.
  B. code-triple collisions at R=3: duplicate (ring1,ring2,ring3)
     triples whose target waves differ (playback ambiguity = true
     collision), vs merely duplicate triples with identical waves.
Writes COARSE-COLLISIONS-LEDGER.md + receipts/coarse_collisions.txt.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import epicycle_engine as ee  # noqa: E402
from checklist_round2_probe import sample_wave  # noqa: E402

sf = ee.sf
TOLS = (0, 32, 128, 512)
QWEN = r"D:\models\qwen2.5-0.5b-instruct-q8_0.gguf"


def scan(wave, label):
    base = sf.make_shape_set("circle")
    shapes4 = [base[0], base[1], base[2], base[0]]
    freqs4 = (1, 2, 3, 4)
    rows = []
    codes3 = None
    for r in (1, 2, 3, 4):
        shapes = shapes4[:r]
        freqs = freqs4[:r]
        codes, _, _ = sf.decode(wave, shapes, freqs)
        rend = sf.encode(codes, shapes, freqs)
        resid = np.abs(wave.astype(np.int64) - rend.astype(np.int64))
        rmax = resid.max(axis=(1, 2))
        counts = [int((rmax > t).sum()) for t in TOLS]
        rows.append((r, rmax, counts))
        if r == 3:
            codes3 = codes
        print(f"{label} R={r}: resid>tol {dict(zip(TOLS, counts))} "
              f"mean_rmax={rmax.mean():.1f}", flush=True)
    # B: triple collisions at R=3
    n = len(codes3)
    _u, inv_t, cnt_t = np.unique(codes3, axis=0, return_inverse=True, return_counts=True)
    dup_extra = int(n - len(cnt_t))
    dup_groups = int((cnt_t > 1).sum())
    _uw, inv_w = np.unique(wave.reshape(n, -1), axis=0, return_inverse=True)
    pairs = np.unique(np.column_stack([inv_t.ravel(), inv_w.ravel()]), axis=0)
    bad_triples = int(len(pairs) - len(cnt_t))
    print(f"{label} R=3 collisions: triples={len(cnt_t)} dup_extra={dup_extra} "
          f"dup_groups={dup_groups} bad_triplesdiffwave={bad_triples}", flush=True)
    return rows, (len(cnt_t), dup_extra, dup_groups, bad_triples)


def main():
    out = []
    for tensor in ("blk.0.ffn_gate.weight", "token_embd.weight"):
        wave = sample_wave(QWEN, tensor)
        rows, coll = scan(wave, tensor)
        out.append((tensor, rows, coll))
    lines = [
        "# Coarse-scan add-ring / collision ledger (generated)",
        "",
        "Question: in the coarse first pass, how many points force adding",
        "a ring? A: codes with max|residual| > tol after R rings.",
        "B: R=3 code triples colliding across different target waves.",
        "Samples: 262144 codes each (per-120k column = count x 120000/262144).",
        "",
    ]
    for (tensor, rows, coll) in out:
        lines.append(f"## {tensor}")
        lines.append("")
        lines.append("| rings R | resid>0 | resid>32 | resid>128 | resid>512 | per120k(resid>128) |")
        lines.append("|---|---|---|---|---|---|")
        for (r, _rm, counts) in rows:
            lines.append(f"| {r} | {counts[0]} | {counts[1]} | {counts[2]} | {counts[3]} | {counts[2] * 120000 // 262144} |")
        lines.append("")
        lines.append(f"R=3 triple collisions: distinct triples={coll[0]}, "
                     f"duplicate-extra codes={coll[1]}, dup groups={coll[2]}, "
                     f"triples mapping to >1 distinct wave={coll[3]}.")
        lines.append("")
    lines += [
        "## Reading",
        "- resid>0 at any R: exact playback needs more than rings",
        "  (radial/DC/Nyquist content) — see per-tol curve.",
        "- bad triples = true playback collisions at R=3.",
        "- Probe only.",
    ]
    with open(os.path.join(HERE, "COARSE-COLLISIONS-LEDGER.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    rec_dir = os.path.join(HERE, "receipts")
    os.makedirs(rec_dir, exist_ok=True)
    rec = []
    for (tensor, rows, coll) in out:
        for (r, _rm, counts) in rows:
            rec.append(f"{tensor} R={r} " + " ".join(f">{t}:{c}" for t, c in zip(TOLS, counts)))
        rec.append(f"{tensor} R3 distinct={coll[0]} dup_extra={coll[1]} dup_groups={coll[2]} bad={coll[3]}")
    with open(os.path.join(rec_dir, "coarse_collisions.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(rec) + "\n")
    print("COARSE-COLLISIONS-LEDGER.md written; receipt: receipts/coarse_collisions.txt", flush=True)


if __name__ == "__main__":
    main()
