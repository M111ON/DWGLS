"""Triangle-meets-quantize-every-12 probe (owner hypothesis, 2027-01-02).

Owner: "triangle doesn't overlap the quantize line but meets it
every 12". Tested literally in two domains:
  G (geometry): triangle64 (polygon3 perimeter) and hexagram raw
     72pts (12/edge): indices where a point lies exactly on the
     x-axis (the value line), on the unit circle, or (hexagram) on
     BOTH triangles' edges (crossings) -- grouped by index mod 12.
  V (values): real LFM blk.0.ffn_gate wave (262144 codes), mother
     ring = triangle3 / hexagram-edge (vs circle baseline): render
     real channel vs input values, exact-match rate + MAE per
     stream-position residue mod 12 (and per ti).
Writes TRIANGLE-MEET12-LEDGER.md + receipts/triangle_meet12.txt.
Probe only.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import epicycle_engine as ee  # noqa: E402
import q4k_bigmodel_probe as q1  # noqa: E402
from checklist_round2_probe import kind_stats  # noqa: E402
from gon24_probe import tile_to_k  # noqa: E402
from hexagram_probe import hexagram_edge_pts, tri_vertices  # noqa: E402

sf = ee.sf
A_AMP = 16384
NC = 262144


def seg_dist(p, a, b):
    ab = b - a
    t = np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-12), 0.0, 1.0)
    return float(np.linalg.norm(p - (a + t * ab)))


def tri_float():
    verts = np.asarray(tri_vertices((90.0, 210.0, 330.0)), dtype=np.float64)
    # polygon_shape float stage with sides=3, K=64, arc-length uniform
    v = np.vstack([verts, verts[0]])
    seglen = np.linalg.norm(np.diff(v, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seglen)])
    total = cum[-1]
    s = np.linspace(0.0, total, 64, endpoint=False)
    out = np.zeros((64, 2))
    for i in range(64):
        idx = int(np.searchsorted(cum, s[i], side="right") - 1)
        idx = min(max(idx, 0), 2)
        t = (s[i] - cum[idx]) / max(seglen[idx], 1e-12)
        out[i] = verts[idx] + t * (verts[(idx + 1) % 3] - verts[idx])
    return out


def hx_float():
    pts = []
    for angles in ((90.0, 210.0, 330.0), (270.0, 30.0, 150.0)):
        v = tri_vertices(angles)
        for j in range(3):
            p0, p1 = v[j], v[(j + 1) % 3]
            for k in range(12):
                pts.append(p0 + (k / 12.0) * (p1 - p0))
    return np.asarray(pts, dtype=np.float64)


def geom_report(name, pts, both_edges=None):
    idx = np.arange(len(pts))
    on_axis = np.abs(pts[:, 1]) < 1e-9
    on_circ = np.abs(np.linalg.norm(pts, axis=1) - 1.0) < 1e-9
    lines = [f"- {name}: n={len(pts)} on-xaxis={int(on_axis.sum())} at {idx[on_axis].tolist()} | "
             f"on-circle={int(on_circ.sum())} at {idx[on_circ].tolist()}"]
    for lab, mask in (("xaxis", on_axis), ("circle", on_circ)):
        cnt = [int(((idx % 12) == r)[mask].sum()) if mask.any() else 0 for r in range(12)]
        lines.append(f"  - {lab} by idx mod12: {cnt}")
    if both_edges is not None:
        up_v, dn_v = both_edges
        def on_tri(p, verts):
            return min(seg_dist(p, verts[j], verts[(j + 1) % 3]) for j in range(3)) < 1e-9
        both = np.array([on_tri(p, up_v) and on_tri(p, dn_v) for p in pts])
        lines.append(f"  - on-BOTH-triangles (crossings): {int(both.sum())} at {idx[both].tolist()}")
        cnt = [int(((idx % 12) == r)[both].sum()) if both.any() else 0 for r in range(12)]
        lines.append(f"  - crossings by idx mod12: {cnt}")
    return lines


def sample_wave():
    path = r"D:\models\LFM2.5-8B-A1B-Q4_K_M.gguf"
    _a, tensors, ds = q1.parse_gguf(path)
    meta = [t for t in tensors if t[0] == "blk.0.ffn_gate.weight"][0]
    ne = 1
    for d in meta[1]:
        ne *= int(d)
    bb, bv = q1.BLOCK[meta[2]]
    need = NC * 8 * bb // bv
    mm = np.memmap(path, dtype=np.uint8, mode="r")
    raw = bytes(mm[ds + meta[3]: ds + meta[3] + need])
    del mm
    vals = q1.dequant(raw, meta[2], NC * 8)
    s = A_AMP / float(np.abs(vals).max())
    w = np.clip(np.rint(vals * s), -A_AMP, A_AMP).astype(np.int32)
    wave = np.zeros((NC, 8, 2), dtype=np.int32)
    wave[:, :, 0] = w.reshape(NC, 8)
    return wave


def residue_stats(wave, shapes):
    codes, _, _ = sf.decode(wave, shapes)
    rend = sf.encode(codes, shapes)
    inp = wave[:, :, 0].reshape(-1).astype(np.int64)
    out = rend[:, :, 0].reshape(-1).astype(np.int64)
    resid = np.arange(len(inp)) % 12
    rows = []
    for r in range(12):
        m = resid == r
        exact = float((out[m] == inp[m]).mean())
        mae = float(np.abs(out[m] - inp[m]).mean())
        rows.append((r, exact, mae))
    ti_rows = []
    o2 = out.reshape(NC, 8)
    i2 = inp.reshape(NC, 8)
    for t in range(8):
        ti_rows.append((t, float((o2[:, t] == i2[:, t]).mean()), float(np.abs(o2[:, t] - i2[:, t]).mean())))
    corr = float(np.corrcoef(out, inp)[0, 1])
    mae_all = float(np.abs(out - inp).mean())
    exact_all = float((out == inp).mean())
    return corr, mae_all, exact_all, rows, ti_rows


def main():
    lines = [
        "# Triangle-meets-quantize-every-12 ledger (generated by triangle_meet12_probe.py)",
        "",
        "Owner hypothesis: triangle path does not overlap the quantize line",
        "but meets it every 12. Tested in geometry (G) and value (V) domains.",
        "",
        "## G: geometry (float points, exact predicates)",
    ]
    rec = []
    tf = tri_float()
    lines += geom_report("TRI3 perimeter K=64", tf)
    up_v = np.asarray(tri_vertices((90.0, 210.0, 330.0)), dtype=np.float64)
    dn_v = np.asarray(tri_vertices((270.0, 30.0, 150.0)), dtype=np.float64)
    hf = hx_float()
    lines += geom_report("HXEDGE raw 72 (12/edge)", hf, both_edges=(up_v, dn_v))
    lines.append("")
    lines.append("## V: values (LFM blk.0.ffn_gate, 262144 codes, raw render no alpha)")
    wave = sample_wave()
    base = sf.make_shape_set("circle")
    tri3 = sf.Shape("tri3", sf.polygon_shape(64, 3))
    hx_e = sf.Shape("hexagram_edge", tile_to_k(hexagram_edge_pts()))
    variants = [
        ("BASE circle mother", base),
        ("TRI3 mother", [tri3, base[1], base[2]]),
        ("HXEDGE mother", [hx_e, base[1], base[2]]),
        ("TRI3 full", [tri3, tri3, tri3]),
    ]
    for label, shapes in variants:
        ks = kind_stats(wave, shapes, label)
        corr, mae_all, exact_all, rows, ti_rows = residue_stats(wave, shapes)
        best = min(rows, key=lambda x: x[2])
        worst = max(rows, key=lambda x: x[2])
        lines.append(f"- {label}: kindstats corr={ks[1]:.4f} | raw-render corr={corr:.4f} "
                     f"MAE={mae_all:.1f} exact={exact_all:.4f} | best mod12 r={best[0]} "
                     f"MAE={best[2]:.1f} exact={best[1]:.4f} | worst r={worst[0]} MAE={worst[2]:.1f} exact={worst[1]:.4f}")
        lines.append("  - MAE by stream idx mod12: " + " ".join(f"r{r}:{mae:.0f}/{ex:.2f}" for r, ex, mae in rows))
        lines.append("  - MAE by ti: " + " ".join(f"t{t}:{mae:.0f}/{ex:.2f}" for t, ex, mae in ti_rows))
        rec.append(f"{label} corr={corr:.4f} MAE={mae_all:.1f} exact={exact_all:.4f} best_r={best[0]} bestMAE={best[2]:.1f} worst_r={worst[0]} worstMAE={worst[2]:.1f}")
        print(rec[-1], flush=True)
    lines += [
        "",
        "## Reading",
        "- A mod-12 'meeting' in values would show one residue class with MAE~0 / exact~1 while others stay large.",
        "- Geometry rows show where triangle points lie exactly on axis/circle/crossings, by index mod 12.",
        "- Probe only; no engine change without owner call.",
    ]
    with open(os.path.join(HERE, "TRIANGLE-MEET12-LEDGER.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(HERE, "receipts", "triangle_meet12.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(rec) + "\n")
    print("TRIANGLE-MEET12-LEDGER.md written", flush=True)


if __name__ == "__main__":
    main()
