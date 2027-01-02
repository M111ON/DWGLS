"""Full-slice write-back arbiter for Q4_K_M (2027-01-02, continued).

Two arms spliced into copies of LFM2.5-8B-A1B-Q4_K_M (original
quantizer scales kept, only codes recomputed — same method as
writeback_smoke.py for Q8_0):
  Arm A (corr-first, EXPECT tier): Q4_K -> rings123+slideq4,
          Q6_K -> rings12348+slideq4.
  Arm B (MAE-first, ceiling tier): Q4_K -> rings1235678 angle+alpha,
          Q6_K -> rings1-8 angle+alpha.
Slice: all Q4_K/Q6_K matrices of blk.0/blk.1 + blk.2 attention
matrices (~132M values). F32 tensors untouched. Then llama-cli
generation (temp 0, hard prompts) on orig vs both arms; exact-text
match + common-prefix length decide corr-vs-MAE relevance.
Writes Q4K-WRITEBACK-ARBITER-LEDGER.md + receipts/q4k_writeback_arbiter.txt.
Spliced GGUFs deleted after the run (rerun reproduces). Probe only.
"""
import os
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import epicycle_engine as ee  # noqa: E402
import q4k_bigmodel_probe as q1  # noqa: E402
from q4k_decide2_probe import comps_general  # noqa: E402

sf = ee.sf
base = q2_base = sf.make_shape_set("circle")
MODEL = r"D:\models\LFM2.5-8B-A1B-Q4_K_M.gguf"
EXE = r"D:\llama\llama.cpp-b13532-src\build-msvc-cuda\bin\llama-cli.exe"
OUTDIR = r"D:\DWGLS-native-fs\build\arbiter_lfm"
A_AMP = 16384
CH = 262144  # codes per chunk
PROMPTS = [
    "def fibonacci(n):\n    # return the nth fibonacci number\n",
    "Q: What is 17 * 24 + 13?\nA:",
    "Translate to German: Good morning, how are you today?\nTranslation:",
]
ARMS = {
    "A-corr": {q1.TID["Q4_K"]: ((1, 2, 3), "slide4"), q1.TID["Q6_K"]: ((1, 2, 3, 4, 8), "slide4")},
    "B-mae": {q1.TID["Q4_K"]: ((1, 2, 3, 5, 6, 7, 8), "angle"), q1.TID["Q6_K"]: ((1, 2, 3, 4, 5, 6, 7, 8), "angle")},
}


def shapes_for(freqs):
    return [base[i % 3] for i in range(len(freqs))]


def wave_chunk(vals_flat, lo, hi, s):
    w = np.clip(np.rint(vals_flat[lo:hi] * s), -A_AMP, A_AMP).astype(np.int32)
    n = len(w) // 8
    wave = np.zeros((n, 8, 2), dtype=np.int32)
    wave[:, :, 0] = w[:n * 8].reshape(n, 8)
    return wave


def ls_slides(codes, freqs, wave):
    comps = comps_general(codes, freqs)
    wf = wave.astype(np.float64).reshape(len(wave), -1)
    cf = comps
    R = len(freqs)
    G = np.einsum("nki,nji->nkj", cf, cf) + 1e-9 * np.eye(R)[None, :, :]
    b = np.einsum("nki,ni->nk", cf, wf)
    return np.linalg.solve(G, b[:, :, None])[:, :, 0], comps, wf


def render_tensor(vals, gtype, cfg):
    """vals float32 flat (len divisible by 8). cfg=(freqs, mode). Returns rendered float32 flat."""
    freqs, mode = cfg
    shapes = shapes_for(freqs)
    amax = float(np.abs(vals).max())
    s = A_AMP / amax if amax > 0 else 1.0
    nc = len(vals) // 8
    codes_all = np.zeros((nc, len(freqs)), dtype=np.uint8)
    alpha_num = 0.0
    alpha_den = 0.0
    slide_lo = None
    slide_hi = None
    # pass 1: decode (+render for alpha, +LS for slide ranges)
    for c0 in range(0, nc, CH):
        c1 = min(nc, c0 + CH)
        wave = wave_chunk(vals, c0 * 8, c1 * 8, s)
        codes, _, _ = sf.decode(wave, shapes, freqs)
        codes_all[c0:c1] = codes.astype(np.uint8)
        if mode == "angle":
            rend = sf.encode(codes, shapes, freqs).astype(np.float64)
            wf = wave.astype(np.float64)
            alpha_num += float((rend * wf).sum())
            alpha_den += float((rend * rend).sum())
        else:
            s_ls, _comps, _wf = ls_slides(codes, freqs, wave)
            lo = s_ls.min(axis=0)
            hi = s_ls.max(axis=0)
            slide_lo = lo if slide_lo is None else np.minimum(slide_lo, lo)
            slide_hi = hi if slide_hi is None else np.maximum(slide_hi, hi)
    alpha = alpha_num / alpha_den if alpha_den > 0 else 1.0
    out = np.zeros(nc * 8, dtype=np.float32)
    # pass 2: render from stored codes
    for c0 in range(0, nc, CH):
        c1 = min(nc, c0 + CH)
        wave = wave_chunk(vals, c0 * 8, c1 * 8, s)
        codes = codes_all[c0:c1].astype(np.int64)
        if mode == "angle":
            rend = sf.encode(codes, shapes, freqs).astype(np.float64) * alpha
            out[c0 * 8:c1 * 8] = (rend[:, :, 0] / s).reshape(-1).astype(np.float32)
        else:
            s_ls, comps, wf = ls_slides(codes, freqs, wave)
            sv = s_ls.copy()
            for k in range(len(freqs)):
                lo_k, hi_k = float(slide_lo[k]), float(slide_hi[k])
                step = (hi_k - lo_k) / 15.0
                if step > 0:
                    sv[:, k] = np.clip(np.rint((s_ls[:, k] - lo_k) / step), 0, 15) * step + lo_k
            pred = np.einsum("nk,nki->ni", sv, comps)
            out[c0 * 8:c1 * 8] = (pred.reshape(-1, 8, 2)[:, :, 0] / s).reshape(-1).astype(np.float32)
    return out


def _scale_min_k4(scales):
    nb = scales.shape[0]
    sc = np.zeros((nb, 8), dtype=np.float32)
    mn = np.zeros((nb, 8), dtype=np.float32)
    sc[:, :4] = scales[:, :4] & 63
    mn[:, :4] = scales[:, 4:8] & 63
    for j in range(4, 8):
        sc[:, j] = (scales[:, j + 4] & 0xF) | ((scales[:, j - 4] >> 6) << 4)
        mn[:, j] = (scales[:, j + 4] >> 4) | ((scales[:, j] >> 6) << 4)
    return sc, mn


def requant_q4k(vals, raw_orig):
    nb = len(vals) // 256
    a = np.frombuffer(raw_orig, dtype=np.uint8).reshape(nb, 144).copy()
    d = a[:, 0:2].copy().view("<f2").reshape(nb).astype(np.float32)
    dmin = a[:, 2:4].copy().view("<f2").reshape(nb).astype(np.float32)
    sc, mn = _scale_min_k4(a[:, 4:16])
    D = d[:, None] * sc
    DM = dmin[:, None] * mn
    v = vals.reshape(nb, 8, 32)
    safe = np.where(D == 0, 1.0, D)
    q = np.where(D[:, :, None] == 0, 0, np.clip(np.rint((v + DM[:, :, None]) / safe[:, :, None]), 0, 15)).astype(np.uint8)
    qs = (q[:, 0::2, :] | (q[:, 1::2, :] << np.uint8(4))).reshape(nb, 128)
    a[:, 16:144] = qs
    return a.tobytes()


def requant_q6k(vals, raw_orig):
    nb = len(vals) // 256
    a = np.frombuffer(raw_orig, dtype=np.uint8).reshape(nb, 210).copy()
    d = a[:, 208:210].copy().view("<f2").reshape(nb).astype(np.float32)
    scales = a[:, 192:208].copy().view(np.int8).astype(np.float32)
    denom = d[:, None] * scales
    v = vals.reshape(nb, 16, 16)
    safe = np.where(denom == 0, 1.0, denom)
    code = np.where(denom[:, :, None] == 0, 32,
                    np.clip(np.rint(v / safe[:, :, None]), -32, 31) + 32).astype(np.uint8)
    ql = np.zeros((nb, 128), dtype=np.uint8)
    qh = np.zeros((nb, 64), dtype=np.uint8)
    for k in range(16):
        half = k // 8
        p = (k % 8) // 2
        within = (k % 8) % 2
        l = within * 16 + np.arange(16)
        cvals = code[:, k, :]
        ql_idx = half * 64 + (32 if p % 2 == 1 else 0) + l
        if p >= 2:
            ql[:, ql_idx] |= (cvals & 15) << np.uint8(4)
        else:
            ql[:, ql_idx] |= cvals & 15
        qh[:, half * 32 + l] |= ((cvals >> np.uint8(4)) & 3) << np.uint8(p * 2)
    a[:, :128] = ql
    a[:, 128:192] = qh
    return a.tobytes()


def selected_tensors(tensors):
    sel = []
    for t in tensors:
        name, dims, gtype, off = t
        if gtype not in (q1.TID["Q4_K"], q1.TID["Q6_K"]):
            continue
        parts = name.split(".")
        if parts[0] == "blk" and parts[1] in ("0", "1"):
            sel.append(t)
        elif name in ("blk.2.attn_q.weight", "blk.2.attn_k.weight",
                      "blk.2.attn_v.weight", "blk.2.attn_output.weight"):
            sel.append(t)
    return sel


def splice_arm(arm_name, cfgmap, tensors, ds, sel, rec, lines):
    out_path = os.path.join(OUTDIR, f"lfm_arb_{arm_name}.gguf")
    shutil.copyfile(MODEL, out_path)
    mm = np.memmap(out_path, dtype=np.uint8, mode="r+")
    mmr = np.memmap(MODEL, dtype=np.uint8, mode="r")
    tot_mae = 0.0
    tot_n = 0
    for meta in sel:
        name, dims, gtype, off = meta
        ne = 1
        for d in dims:
            ne *= int(d)
        bb, bv = q1.BLOCK[gtype]
        nbytes = (ne // bv) * bb
        raw_orig = bytes(mmr[ds + off: ds + off + nbytes])
        t0 = time.perf_counter()
        vals = q1.dequant(raw_orig, gtype, ne)
        rend = render_tensor(vals, gtype, cfgmap[gtype])
        packed = requant_q4k(rend, raw_orig) if gtype == q1.TID["Q4_K"] else requant_q6k(rend, raw_orig)
        back = q1.dequant(packed, gtype, ne)
        mae = float(np.abs(back - vals).mean())
        mabs = float(np.abs(vals).mean())
        tot_mae += float(np.abs(back - vals).sum())
        tot_n += ne
        mm[ds + off: ds + off + nbytes] = np.frombuffer(packed, dtype=np.uint8)
        line = f"SPLICE {arm_name} {name} {q1.type_name(gtype)} ne={ne} MAE={mae:.6f} norm={mae / mabs:.4f} sec={time.perf_counter() - t0:.1f}"
        print(line, flush=True)
        rec.append(line)
    mm.flush()
    del mm
    del mmr
    line = f"SPLICE {arm_name} TOTAL MAEnorm={tot_mae / tot_n:.6f} (meanabs-weighted sum) n={tot_n}"
    print(line, flush=True)
    rec.append(line)
    lines.append(f"- arm {arm_name}: spliced {len(sel)} tensors, {tot_n} values, overall MAE={tot_mae / tot_n:.6f}")
    return out_path


def generate(model_path, prompt, ngl):
    cmd = [EXE, "-m", model_path, "-p", prompt, "-n", "192",
           "--temp", "0", "-st", "-ngl", str(ngl)]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    return (r.stdout or "") + (r.stderr or ""), r.returncode


def tail_of(out, prompt):
    i = out.rfind(prompt)
    return out[i + len(prompt):].strip() if i >= 0 else out.strip()


def prefix_stats(a, b):
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return i, (i / len(b) if b else 1.0)


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    _a, tensors, ds = q1.parse_gguf(MODEL)
    sel = selected_tensors(tensors)
    lines = [
        "# Q4_K_M write-back arbiter ledger (generated by q4k_writeback_arbiter.py)",
        "",
        f"Model: {MODEL}; slice: {len(sel)} tensors (blk.0/blk.1 Q4_K/Q6_K matrices + blk.2 attention), F32 untouched.",
        "Arm A corr-first: Q4_K 123+slideq4, Q6_K 12348+slideq4. Arm B MAE-first: Q4_K 1235678 angle+alpha, Q6_K 1-8 angle+alpha.",
        "Requantize keeps original block scales (writeback_smoke method). Generation: llama-cli temp0 n=192.",
        "",
    ]
    rec = []
    paths = {"orig": MODEL}
    for arm_name, cfgmap in ARMS.items():
        paths[arm_name] = splice_arm(arm_name, cfgmap, tensors, ds, sel, rec, lines)
    lines.append("")
    lines.append("## Generation (temp 0, n=192)")
    lines.append("")
    usable_ngl = 99
    for pi, prompt in enumerate(PROMPTS):
        tails = {}
        for (nm, path) in paths.items():
            out, rc = generate(path, prompt, usable_ngl)
            if rc != 0 or not tail_of(out, prompt):
                out, rc = generate(path, prompt, 0)
                usable_ngl = 0
            tails[nm] = tail_of(out, prompt)
            print(f"GEN p{pi} {nm} ngl={usable_ngl} rc={rc} chars={len(tails[nm])}", flush=True)
        lines.append(f"### prompt[{pi}] {prompt!r}")
        for nm in ("orig", "A-corr", "B-mae"):
            lines.append(f"- {nm}: {tails[nm][:300]!r}")
        for nm in ("A-corr", "B-mae"):
            pref, ratio = prefix_stats(tails[nm], tails["orig"])
            exact = tails[nm] == tails["orig"]
            lines.append(f"- {nm} vs orig: exact={exact} common_prefix_chars={pref} ratio={ratio:.3f}")
            rec.append(f"GEN p{pi} {nm} exact={exact} prefix={pref} ratio={ratio:.3f} origlen={len(tails['orig'])}")
        lines.append("")
    lines += [
        "## Reading",
        "- Exact text match / common-prefix ratio vs orig is the end-to-end arbiter between corr-first (A) and MAE-first (B).",
        "- Slice is early layers only (blk.0-1 + blk.2 attention); full-model splice remains the stronger arbiter if both pass.",
        "- Spliced GGUFs deleted after run; rerun reproduces.",
        "- Probe only.",
    ]
    with open(os.path.join(HERE, "Q4K-WRITEBACK-ARBITER-LEDGER.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(HERE, "receipts", "q4k_writeback_arbiter.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(rec) + "\n")
    for p in paths.values():
        if p != MODEL:
            try:
                os.remove(p)
            except OSError:
                pass
    print("Q4K-WRITEBACK-ARBITER-LEDGER.md written; spliced files deleted", flush=True)


if __name__ == "__main__":
    main()
