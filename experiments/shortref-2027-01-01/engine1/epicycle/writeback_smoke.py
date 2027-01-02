"""Write-back generation smoke (end-to-end arbiter).

Splice ONE tensor (blk.0.ffn_gate.weight) of Qwen2.5-0.5B through
the epicycle roundtrip (decode rings 1..8 -> render -> requantize
Q8_0 with ORIGINAL block scales) into copies of the GGUF, then run
llama-cli generation (temp 0, single turn) on original vs spliced
models and compare output text. Variants:
  WB-R8   rings 1..8 angle-only + global alpha
  WB-R8S4 rings 1..8 + per-ring slide LS quantized 4 bit/ring
Writes WRITEBACK-LEDGER.md + receipts/writeback_smoke.txt.
Spliced GGUFs are deleted after the run (script reruns reproduce).
"""
import os
import shutil
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import epicycle_engine as ee  # noqa: E402
from run_fullmodel_probe import parse_gguf, dequant  # noqa: E402

sf = ee.sf
MODEL = r"D:\models\qwen2.5-0.5b-instruct-q8_0.gguf"
EXE = r"D:\llama\llama.cpp-b13532-src\build-msvc-cuda\bin\llama-cli.exe"
TMP = r"C:\Users\Elza\AppData\Local\Temp\opencode"
TENSOR = "blk.0.ffn_gate.weight"
A_AMP = 16384
L = 8
FREQS8 = tuple(range(1, 9))


def comps8(codes, shapes):
    nc = len(codes)
    comps = np.zeros((nc, 8, L * 2), dtype=np.float32)
    for r in range(8):
        base = shapes[r].points[codes[:, r]].astype(np.float64)
        fr = FREQS8[r]
        for ti in range(L):
            ang = fr * ti * (2.0 * np.pi / L)
            ca, sa = np.cos(ang), np.sin(ang)
            comps[:, r, ti * 2 + 0] = (base[:, 0] * ca - base[:, 1] * sa).astype(np.float32)
            comps[:, r, ti * 2 + 1] = (base[:, 0] * sa + base[:, 1] * ca).astype(np.float32)
    return comps


def requantize(vals, raw_orig):
    nb = len(vals) // 32
    a = np.frombuffer(raw_orig, dtype=np.uint8).reshape(nb, 34).copy()
    sc = a[:, :2].copy().view("<f2").reshape(nb).astype(np.float64)
    v = vals.reshape(nb, 32)
    q = np.clip(np.rint(v / sc[:, None]), -128, 127).astype(np.int8)
    a[:, 2:] = q.view(np.uint8)
    return a.tobytes()


def slide_quantize(codes, shapes, wave):
    comps = comps8(codes, shapes)
    wf16 = wave.astype(np.float64).reshape(len(wave), -1)
    cf = comps.astype(np.float64)
    G = np.einsum("nki,nji->nkj", cf, cf)
    G += 1e-9 * np.eye(8)[None, :, :]
    b = np.einsum("nki,ni->nk", cf, wf16)
    s_ls = np.linalg.solve(G, b[:, :, None])[:, :, 0]
    sv = s_ls.copy()
    for k in range(8):
        lo, hi = float(s_ls[:, k].min()), float(s_ls[:, k].max())
        step = (hi - lo) / 15.0
        sv[:, k] = np.clip(np.rint((s_ls[:, k] - lo) / step), 0, 15) * step + lo
    pred = np.einsum("nk,nki->ni", sv, cf)
    return pred.reshape(wave.shape).astype(np.float64)


def splice(vals_float, meta, ds, raw_orig, out_path):
    new_raw = requantize(vals_float.reshape(-1), raw_orig)
    shutil.copyfile(MODEL, out_path)
    mm = np.memmap(out_path, dtype=np.uint8, mode="r+")
    off = ds + meta[3]
    mm[off: off + len(new_raw)] = np.frombuffer(new_raw, dtype=np.uint8)
    mm.flush()
    return out_path


def generate(model_path, prompt):
    cmd = [EXE, "-m", model_path, "-p", prompt, "-n", "24",
           "--temp", "0", "-st", "-ngl", "0"]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    return (r.stdout or "") + (r.stderr or "")


def main():
    os.makedirs(TMP, exist_ok=True)
    _a, tensors, ds = parse_gguf(MODEL)
    meta = [t for t in tensors if t[0] == TENSOR][0]
    ne = 1
    for d in meta[1]:
        ne *= int(d)
    nb = (ne // 32) * 34
    mm = np.memmap(MODEL, dtype=np.uint8, mode="r")
    raw_orig = bytes(mm[ds + meta[3]: ds + meta[3] + nb])
    del mm
    vals = dequant(raw_orig, meta[2], ne)
    amax = float(np.abs(vals).max())
    s = A_AMP / amax
    nc = ne // L
    w = np.clip(np.rint(vals[: nc * L] * s), -A_AMP, A_AMP).astype(np.int32).reshape(nc, L)
    wave = np.zeros((nc, L, 2), dtype=np.int32)
    wave[:, :, 0] = w
    base = sf.make_shape_set("circle")
    shapes8 = [base[i % 3] for i in range(8)]
    codes, _, _ = sf.decode(wave, shapes8, FREQS8)
    rend = sf.encode(codes, shapes8, FREQS8)
    wf = wave.astype(np.float64)
    rf = rend.astype(np.float64)
    alpha = float((rf * wf).sum() / (rf * rf).sum())
    print(f"tensor ne={ne} codes={nc} alpha={alpha:.6f}", flush=True)
    vals_r8 = (rf * alpha)[:, :, 0].reshape(-1) / s
    pred_s = slide_quantize(codes, shapes8, wave)
    vals_s4 = pred_s[:, :, 0].reshape(-1) / s
    mae_r8 = float(np.abs(vals_r8 - vals).mean())
    mae_s4 = float(np.abs(vals_s4 - vals).mean())
    print(f"value MAE vs original: R8={mae_r8:.4f} R8S4={mae_s4:.4f} (mean|v|={np.abs(vals).mean():.4f})", flush=True)

    p_r8 = os.path.join(TMP, "qwen_wb_r8.gguf")
    p_s4 = os.path.join(TMP, "qwen_wb_r8s4.gguf")
    splice(vals_r8, meta, ds, raw_orig, p_r8)
    splice(vals_s4, meta, ds, raw_orig, p_s4)
    prompt = "The capital of France is"
    outs = {}
    for (nm, path) in (("orig", MODEL), ("WB-R8", p_r8), ("WB-R8S4", p_s4)):
        outs[nm] = generate(path, prompt)
        print(f"--- {nm} done ({len(outs[nm])} chars)", flush=True)
    def tail(x):
        i = x.rfind(prompt)
        return x[i + len(prompt):].strip()[:300] if i >= 0 else x.strip()[:300]
    t_orig, t_r8, t_s4 = tail(outs["orig"]), tail(outs["WB-R8"]), tail(outs["WB-R8S4"])
    lines = [
        "# Write-back generation smoke ledger (generated)",
        "",
        f"Tensor spliced: {TENSOR} ne={ne} codes={nc}. Prompt: {prompt!r}, temp 0, n=24, CPU.",
        f"Value MAE vs original dequant: R8={mae_r8:.4f} R8S4={mae_s4:.4f} (mean|v|={float(np.abs(vals).mean()):.4f})",
        "",
        "## Generated continuations (after prompt)",
        f"- orig: {t_orig!r}",
        f"- WB-R8 (rings1-8 angle+alpha): {t_r8!r}",
        f"- WB-R8S4 (+slide q4): {t_s4!r}",
        "",
        "## Reading",
        "- Exact text match vs orig is the end-to-end arbiter.",
        "- Spliced GGUFs deleted after run; rerun reproduces.",
    ]
    with open(os.path.join(HERE, "WRITEBACK-LEDGER.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    rec_dir = os.path.join(HERE, "receipts")
    os.makedirs(rec_dir, exist_ok=True)
    with open(os.path.join(rec_dir, "writeback_smoke.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    for p in (p_r8, p_s4):
        try:
            os.remove(p)
        except OSError:
            pass
    print("WRITEBACK-LEDGER.md written; spliced files deleted", flush=True)


if __name__ == "__main__":
    main()
