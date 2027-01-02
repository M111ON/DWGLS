"""Checklist round 2: int16-frame line-2 comparison + per-tensor-kind
gain characterization (probe).

Part 1 (Qwen blk.0.ffn_gate rendered stream): variants A/B/C stored
in int16 stream frame; total = 2 bytes/sample + side stream; MAE vs
original stream after decode (clipping counted).
Part 2 (tensor kinds): token_embd / attn_q / ffn_gate samples from
Qwen0.5B + token_embd from nomic Q8_0: corr, MAE, MAE with global
alpha, per-code alpha, per-ring alphas (3 LS gains per code).
Writes LINE2-INT16-KINDS-LEDGER.md + receipts/checklist_round2.txt.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import epicycle_engine as ee  # noqa: E402
from run_fullmodel_probe import parse_gguf, dequant  # noqa: E402
from line2_variants_probe import variant_b, variant_c, causal_means  # noqa: E402

sf = ee.sf
A_AMP = 16384
L = sf.L


def sample_wave(path, tensor_name, take_codes=262144):
    _a, tensors, ds = parse_gguf(path)
    meta = [t for t in tensors if t[0] == tensor_name][0]
    ne = 1
    for d in meta[1]:
        ne *= int(d)
    gtype = meta[2]
    take = min(take_codes * L, ne)
    if gtype == 8:
        take = (take // 32) * 32
        nb = (take // 32) * 34
        vals = dequant_full(path, ds, meta, nb, take)
    elif gtype == 0:
        mm = np.memmap(path, dtype=np.uint8, mode="r")
        vals = np.frombuffer(bytes(mm[ds + meta[3]: ds + meta[3] + 4 * take]),
                             dtype="<f4").astype(np.float32)
    else:
        raise ValueError(f"sample_wave type {gtype} not handled here")
    amax = float(np.abs(vals).max())
    s = A_AMP / amax if amax > 0 else 1.0
    nc = take // L
    w = np.clip(np.rint(vals[:nc * L] * s), -A_AMP, A_AMP).astype(np.int32).reshape(nc, L)
    wave = np.zeros((nc, L, 2), dtype=np.int32)
    wave[:, :, 0] = w
    return wave


def dequant_full(path, ds, meta, nb, take):
    mm = np.memmap(path, dtype=np.uint8, mode="r")
    raw = bytes(mm[ds + meta[3]: ds + meta[3] + nb])
    return dequant(raw, meta[2], take)


def ring_components(codes, shapes):
    """Float per-ring component waves (nc, R, L*2), encode formula."""
    nc, R = codes.shape
    comps = np.zeros((nc, R, L * 2), dtype=np.float64)
    t = np.arange(L)
    for r in range(R):
        base = shapes[r].points[codes[:, r]]
        fr = sf.FREQS[r]
        for ti in range(L):
            ang = fr * ti * (2.0 * np.pi / L)
            ca, sa = np.cos(ang), np.sin(ang)
            comps[:, r, ti * 2 + 0] = base[:, 0] * ca - base[:, 1] * sa
            comps[:, r, ti * 2 + 1] = base[:, 0] * sa + base[:, 1] * ca
    return comps


def kind_stats(wave, shapes, label):
    codes, _, _ = sf.decode(wave, shapes)
    rend = sf.encode(codes, shapes)
    wf = wave.astype(np.float64).reshape(len(wave), -1)
    rf = rend.astype(np.float64).reshape(len(wave), -1)
    mae = float(np.abs(rf - wf).mean())
    ag = float((rf * wf).sum() / (rf * rf).sum())
    mae_g = float(np.abs(rf * ag - wf).mean())
    num = (rf * wf).sum(axis=1)
    den = (rf * rf).sum(axis=1)
    apc = num / np.where(den > 0, den, 1.0)
    mae_pc = float(np.abs(rf * apc[:, None] - wf).mean())
    comps = ring_components(codes, shapes)
    G = np.einsum("nki,nji->nkj", comps, comps)
    G += 1e-9 * np.eye(comps.shape[1])[None, :, :]
    b = np.einsum("nki,ni->nk", comps, wf)
    al = np.linalg.solve(G, b[:, :, None])[:, :, 0]
    pred = np.einsum("nk,nki->ni", al, comps)
    mae_pr = float(np.abs(pred - wf).mean())
    x0 = wave[:, :, 0].astype(np.float64).ravel()
    y0 = rend[:, :, 0].astype(np.float64).ravel()
    corr = float(np.corrcoef(x0, y0)[0, 1])
    meanabs = float(np.abs(wf).mean())
    line = (f"{label}: corr={corr:.4f} meanabs_in={meanabs:.1f} MAE={mae:.1f} "
            f"global={mae_g:.1f} percode={mae_pc:.1f} perring={mae_pr:.1f}")
    print(line, flush=True)
    return (label, corr, meanabs, mae, mae_g, mae_pc, mae_pr)


def main():
    shapes = sf.make_shape_set("circle")
    qwen = r"D:\models\qwen2.5-0.5b-instruct-q8_0.gguf"
    nomic = r"D:\models\nomic-embed-text-v2-moe.Q8_0.gguf"

    # Part 1: int16 frame on blk.0.ffn_gate rendered stream
    wave = sample_wave(qwen, "blk.0.ffn_gate.weight")
    codes, _, _ = sf.decode(wave, shapes)
    rend = sf.encode(codes, shapes)
    S = rend.reshape(-1).astype(np.int64)
    n = len(S)
    Sf = S.astype(np.float64)
    rows1 = []
    # A batch-p90 in int16 frame
    tamed, flags, alpha, T = ee.tame(rend)
    t16 = np.clip(tamed.reshape(-1).astype(np.int64), -32768, 32767)
    nclip_a = int((np.abs(tamed.reshape(-1).astype(np.int64)) > 32767).sum())
    unt = ee.untame(t16.reshape(rend.shape).astype(np.int32), flags, alpha, T)
    mae_a = float(np.abs(unt.reshape(-1).astype(np.float64) - Sf).mean())
    tot_a = 2 * n + (n + 7) // 8 + 12
    rows1.append(("A batch-p90 int16", nclip_a, tot_a, mae_a))
    # B variants in int16 frame
    for k in (2.25, 2.5):
        a = np.abs(Sf)
        mp = causal_means(a)
        trig = (a > k * mp) & (np.arange(n) > 0)
        stream = Sf.copy()
        g16 = (np.abs(S[trig].astype(np.float64)) / 2.0).astype(np.float16).astype(np.float64)
        stream[trig] = np.sign(S[trig]) * 2.0
        s16 = np.clip(stream, -32768, 32767)
        nclip = int((np.abs(stream) > 32767).sum())
        rec = s16.copy()
        rec[trig] = np.sign(S[trig]) * 2.0 * g16
        mae = float(np.abs(rec - Sf).mean())
        side = (n + 7) // 8 + int(trig.sum()) * 2 + (int(trig.sum()) + 7) // 8
        rows1.append((f"B causal-mult k={k} int16", nclip, 2 * n + side, mae))
    # C in int16 frame
    k = 2.25
    a = np.abs(Sf)
    mp = causal_means(a)
    trig = (a > k * mp) & (np.arange(n) > 0)
    stream = Sf.copy()
    cap = np.sign(S[trig]) * np.rint(k * mp[trig])
    exc16 = (S[trig].astype(np.float64) - cap).astype(np.float16).astype(np.float64)
    stream[trig] = cap
    s16 = np.clip(stream, -32768, 32767)
    nclip = int((np.abs(stream) > 32767).sum())
    rec = s16.copy()
    rec[trig] = s16[trig] + exc16
    mae = float(np.abs(rec - Sf).mean())
    side = (n + 7) // 8 + int(trig.sum()) * 2
    rows1.append(("C causal-add k=2.25 int16", nclip, 2 * n + side, mae))
    for (nm, nclip, tot, mae) in rows1:
        print(f"{nm}: clipped={nclip} total={tot} MAE={mae:.3f}", flush=True)

    # Part 2: per-tensor-kind gain characterization
    rows2 = []
    rows2.append(kind_stats(wave, shapes, "qwen blk.0.ffn_gate"))
    rows2.append(kind_stats(sample_wave(qwen, "blk.0.attn_q.weight"), shapes, "qwen blk.0.attn_q"))
    rows2.append(kind_stats(sample_wave(qwen, "token_embd.weight"), shapes, "qwen token_embd"))
    rows2.append(kind_stats(sample_wave(nomic, "token_embd.weight"), shapes, "nomic token_embd"))

    lines = [
        "# Line-2 int16-frame + per-kind gains ledger (generated)",
        "",
        "## Part 1: int16 stream frame (Qwen blk.0.ffn_gate rendered stream)",
        f"samples={n} stream_bytes={2 * n}",
        "",
        "| variant | clipped | total B (stream+side) | MAE |",
        "|---|---|---|---|",
    ]
    for (nm, nclip, tot, mae) in rows1:
        lines.append(f"| {nm} | {nclip} | {tot} | {mae:.3f} |")
    lines += [
        "",
        "Compare int32-frame round (LINE2-VARIANTS-LEDGER.md): A side",
        "524,300 B MAE 0.034; C MAE 0.067. Int16 frame is where taming",
        "pays (magnitude caps), untriggered values may clip.",
        "",
        "## Part 2: gain fix by tensor kind (262144-code samples)",
        "",
        "| sample | corr | meanabs_in | MAE | global-a | per-code-a | per-ring-a |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows2:
        lines.append(f"| {r[0]} | {r[1]:.4f} | {r[2]:.1f} | {r[3]:.1f} | {r[4]:.1f} | {r[5]:.1f} | {r[6]:.1f} |")
    lines += [
        "",
        "## Reading",
        "- Global/per-code/per-ring gains: what one extra variable buys",
        "  per tensor kind (embedding rows expected weakest).",
        "- Probe only; engine integration pending owner split choice.",
    ]
    with open(os.path.join(HERE, "LINE2-INT16-KINDS-LEDGER.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    rec_dir = os.path.join(HERE, "receipts")
    os.makedirs(rec_dir, exist_ok=True)
    rec = [f"P1 {nm} clipped={nclip} total={tot} MAE={mae:.3f}" for (nm, nclip, tot, mae) in rows1]
    rec += [f"P2 {r[0]} corr={r[1]:.4f} MAE={r[3]:.1f} global={r[4]:.1f} percode={r[5]:.1f} perring={r[6]:.1f}" for r in rows2]
    with open(os.path.join(rec_dir, "checklist_round2.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(rec) + "\n")
    print("LINE2-INT16-KINDS-LEDGER.md written; receipt: receipts/checklist_round2.txt", flush=True)


if __name__ == "__main__":
    main()
