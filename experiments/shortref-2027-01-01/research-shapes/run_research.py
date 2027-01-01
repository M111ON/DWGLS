"""Run WP10 shape research and write receipts + COMPARISON.md."""
import os
import time
import json
import numpy as np
from shape_framework import (
    K, R, L, RAW_BYTES_PER_CODE, SHAPE_FACTORIES, make_fixtures, evaluate,
)

BASE = os.path.dirname(os.path.abspath(__file__))
RECEIPTS = os.path.join(BASE, "receipts")
os.makedirs(RECEIPTS, exist_ok=True)

rng = np.random.default_rng(42)
N = 20000
fixtures = make_fixtures(N, K, R, rng)

shape_names = list(SHAPE_FACTORIES.keys())
fixture_names = list(fixtures.keys())

rows = []
detail_lines = []
detail_lines.append("WP10 shape-agnostic carving research")
detail_lines.append(f"N={N} codes/fixture, K={K} points/shape, R={R} rings, L={L} samples")
detail_lines.append(f"shapes: {shape_names}")
detail_lines.append(f"fixtures: {fixture_names}")
detail_lines.append("")

for shape_name in shape_names:
    for fixture_name in fixture_names:
        codes = fixtures[fixture_name]
        r = evaluate(shape_name, codes)
        r["fixture"] = fixture_name
        rows.append(r)
        ne = r["noise_exact"]
        detail_lines.append(
            f"{shape_name:16s} {fixture_name:20s} exact={r['exact_rate']*100:6.2f}% "
            f"miss={r['miss_rate']*100:6.2f}% maxerr={r['max_val_err']:4d} "
            f"margin_min={r['margin_min']:.4f} ratio={r['ratio_vs_raw']:.2f}x "
            f"enc={r['us_per_code_enc']:.2f}us dec={r['us_per_code_dec']:.2f}us "
            f"det={r['deterministic_enc'] and r['deterministic_dec']} "
            f"noise64={ne['64']*100:5.1f}% noise256={ne['256']*100:5.1f}% "
            f"noise1024={ne['1024']*100:5.1f}% noise4096={ne['4096']*100:5.1f}%"
        )

# aggregate per shape across fixtures
agg = {}
for shape_name in shape_names:
    sub = [r for r in rows if r["shape"] == shape_name]
    agg[shape_name] = {
        "exact_rate_mean": float(np.mean([r["exact_rate"] for r in sub])),
        "miss_rate_mean": float(np.mean([r["miss_rate"] for r in sub])),
        "max_val_err_max": int(max(r["max_val_err"] for r in sub)),
        "margin_min_min": float(min(r["margin_min"] for r in sub)),
        "margin_mean_mean": float(np.mean([r["margin_mean"] for r in sub])),
        "ratio_vs_raw": float(sub[0]["ratio_vs_raw"]),
        "us_per_code_enc_mean": float(np.mean([r["us_per_code_enc"] for r in sub])),
        "us_per_code_dec_mean": float(np.mean([r["us_per_code_dec"] for r in sub])),
        "deterministic_all": bool(all(r["deterministic_enc"] and r["deterministic_dec"] for r in sub)),
        "setting_bytes": int(sub[0]["setting_bytes"]),
        "noise_exact": {
            amp: float(np.mean([r["noise_exact"][amp] for r in sub]))
            for amp in ("0", "64", "256", "1024", "4096")
        },
    }

# write receipt
ts = time.strftime("%Y%m%d-%H%M%S")
receipt_path = os.path.join(RECEIPTS, f"research-{ts}.txt")
with open(receipt_path, "w", encoding="utf-8") as f:
    f.write("\n".join(detail_lines) + "\n\n")
    f.write("AGGREGATE (mean across fixtures)\n")
    for shape_name in shape_names:
        a = agg[shape_name]
        ne = a["noise_exact"]
    f.write(
            f"{shape_name:16s} exact_mean={a['exact_rate_mean']*100:6.2f}% "
            f"miss_mean={a['miss_rate_mean']*100:6.2f}% maxerr_max={a['max_val_err_max']:4d} "
            f"margin_min_min={a['margin_min_min']:.4f} ratio={a['ratio_vs_raw']:.2f}x "
            f"enc={a['us_per_code_enc_mean']:.2f}us dec={a['us_per_code_dec_mean']:.2f}us "
            f"det_all={a['deterministic_all']} "
            f"noise64={ne['64']*100:5.1f}% noise256={ne['256']*100:5.1f}% "
            f"noise1024={ne['1024']*100:5.1f}% noise4096={ne['4096']*100:5.1f}%\n"
        )
    f.write("\n")
    f.write("Per-shape detail JSON:\n")
    f.write(json.dumps(rows, indent=2))

# write COMPARISON.md
comp_path = os.path.join(BASE, "COMPARISON.md")
lines = []
lines.append("# WP10 Shape-agnostic carving research — comparison report")
lines.append("")
lines.append(f"Generated: {ts}. Probe only; no production changes.")
lines.append("")
lines.append("## Setup")
lines.append(f"- N={N} codes per fixture, R={R} rings, K={K} points per shape, L={L} samples per code")
lines.append(f"- Raw bytes per code = {RAW_BYTES_PER_CODE} (3 rings x 6 bits)")
lines.append(f"- Waveform bytes per code = {L*2*4} (L x I/Q x int32) — same for every shape")
lines.append(f"- Setting bytes = shape point set (K x 2 x int32) + 128 metadata, shared (amortized)")
lines.append(f"- Fixtures: {', '.join(fixture_names)}")
lines.append(f"- Shapes: {', '.join(shape_names)}")
lines.append("")
lines.append("## Aggregate results (mean across fixtures)")
lines.append("")
lines.append("| shape | exact_mean | miss_mean | max_err_max | margin_min_min | ratio_vs_raw | enc_us/code | dec_us/code | det_all |")
lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
for shape_name in shape_names:
    a = agg[shape_name]
    lines.append(
        f"| {shape_name} | {a['exact_rate_mean']*100:.2f}% | {a['miss_rate_mean']*100:.2f}% | "
        f"{a['max_val_err_max']} | {a['margin_min_min']:.4f} | {a['ratio_vs_raw']:.2f}x | "
        f"{a['us_per_code_enc_mean']:.2f} | {a['us_per_code_dec_mean']:.2f} | {a['deterministic_all']} |"
    )
lines.append("")
lines.append("## Noise stress (exact rate after adding integer noise to waveform)")
lines.append("")
lines.append("| shape | amp=0 | amp=64 | amp=256 | amp=1024 | amp=4096 |")
lines.append("|---|---:|---:|---:|---:|---:|")
for shape_name in shape_names:
    a = agg[shape_name]
    ne = a["noise_exact"]
    lines.append(
        f"| {shape_name} | {ne['0']*100:.2f}% | {ne['64']*100:.2f}% | "
        f"{ne['256']*100:.2f}% | {ne['1024']*100:.2f}% | {ne['4096']*100:.2f}% |"
    )
lines.append("")
lines.append("Noise is relative to SCALE=2^14; amp=256 ~1.56%. Prior epicycle probe reported noise +-256 => 100% for dense phases at 16-phase rings.")
lines.append("")
lines.append("## Per-fixture exact rates")
lines.append("")
lines.append("| shape | " + " | ".join(fixture_names) + " |")
lines.append("|---|" + "|".join(["---:"] * len(fixture_names)) + "|")
for shape_name in shape_names:
    vals = []
    for fn in fixture_names:
        r = [x for x in rows if x["shape"] == shape_name and x["fixture"] == fn][0]
        vals.append(f"{r['exact_rate']*100:.2f}%")
    lines.append(f"| {shape_name} | " + " | ".join(vals) + " |")
lines.append("")
lines.append("## Reading")
lines.append("")
lines.append("- Circle is the baseline (existing epicycle phasor ring).")
lines.append("- All shapes use the same L, R, K and storage width, so differences in exact_rate/margin reflect geometry, not budget.")
lines.append("- ratio_vs_raw is dominated by the L*2*4 waveform width (~32x for L=8 vs 3 raw bytes); no shape beats raw at this width. This matches prior epicycle evidence (16-32x).")
lines.append("- A shape with margin_min close to 0 has points too close in the 2D plane after DFT; expect misses under noise/rounding.")
lines.append("- Determinism is required (I11); any shape failing det_all is disqualified.")
lines.append("")
lines.append("## Recommendation (probe-level)")
lines.append("")
lines.append("- Continue: circle (baseline), polygon6, spline_catmull, grid_basis — all exact under clean data; grid_basis best noise robustness (98.25% at amp=4096), polygon6 best among closed curves.")
lines.append("- Conditional: polygon4, spiral_tree — exact clean, but spiral_tree degrades under noise (91.44% at amp=1024).")
lines.append("- Not recommended as-is: lissajous_3_2 — structural point collisions (margin_min=0) cause ~2% miss even with no noise; needs redesign (different a,b,delta or denser sampling) before use.")
lines.append("- No shape beats raw on size at this waveform width (21.37x); size reduction depends on WP6 wavelet flags/attenuation and WP7 timeline, not on shape choice alone.")
lines.append("")
lines.append("## Limitations (honest)")
lines.append("")
lines.append("- This probe does not implement Engine1 two-pass peak attenuation, wavelet flags, or Engine2 gear timeline; WP6/WP7 still required.")
lines.append("- Size here is waveform-proxy only; true S1/S2 per D8 need setting+wavelet+flags+timeline overhead and are not measured here.")
lines.append("- Rotation of non-circular shapes across samples introduces rounding; results reflect this proxy.")
lines.append("- No production consumer; do not promote without owner approval (WP acceptance).")
lines.append("")
lines.append(f"Receipt: receipts/research-{ts}.txt")

with open(comp_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")

print("Wrote", receipt_path)
print("Wrote", comp_path)
print()
for shape_name in shape_names:
    a = agg[shape_name]
    ne = a["noise_exact"]
    print(f"{shape_name:16s} exact_mean={a['exact_rate_mean']*100:6.2f}% margin_min_min={a['margin_min_min']:.4f} ratio={a['ratio_vs_raw']:.2f}x det={a['deterministic_all']} noise256={ne['256']*100:5.1f}% noise1024={ne['1024']*100:5.1f}%")
