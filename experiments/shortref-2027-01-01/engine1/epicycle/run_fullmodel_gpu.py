"""Full-model epicycle measurement on GPU (probe slice).

Sizes for ALL tensors: real GGUF header + chunk-record formulas
validated byte-exact on fixtures and on the killed CPU run.
Math (weights->codes bins, render, fidelity, reverse peel) runs in
the CUDA kernel fullmodel_gpu.cu over EVERY code; this script only
dequantizes (numpy), normalizes, streams wave chunks to a temp
binary, launches the kernel, and aggregates. No bulk data kept.
"""
import os
import struct
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_fullmodel_probe import parse_gguf, dequant, TYPE_NAMES  # noqa: E402
import epicycle_engine as ee  # noqa: E402

sf = ee.sf
GGUF_PATH = sys.argv[1] if len(sys.argv) > 1 else r"D:\models\qwen2.5-0.5b-instruct-q8_0.gguf"
EXE = r"C:\Users\Elza\AppData\Local\Temp\opencode\fullmodel_gpu.exe"
TMPDIR = r"C:\Users\Elza\AppData\Local\Temp\opencode"
CU13_BIN = r"D:\tools\cuda-venv\Lib\site-packages\nvidia\cu13\bin"
CHUNK = 1048576        # codes per GPU chunk record
CHUNK_E2 = 262144      # codes per Engine2 record (size formula)
SHAPE = "circle"
L = sf.L


def e2_bytes(codes_total):
    total, n = 0, codes_total
    while n > 0:
        c = min(n, CHUNK_E2)
        total += 56 + (c * 18 + 7) // 8
        n -= c
    return total


def main():
    t_start = time.perf_counter()
    file_bytes = os.path.getsize(GGUF_PATH)
    _align, tensors, data_start = parse_gguf(GGUF_PATH)
    shapes = sf.make_shape_set(SHAPE)
    A = int(max(int(np.abs(s.points).max()) for s in shapes))
    pts = np.stack([s.points for s in shapes]).astype("<i4")  # [R][K][2]
    R, K = pts.shape[0], pts.shape[1]
    shapes_path = os.path.join(TMPDIR, "fullmodel_shapes.bin")
    wave_path = os.path.join(TMPDIR, "fullmodel_wave.bin")
    with open(shapes_path, "wb") as f:
        f.write(struct.pack("<iii", R, K, L))
        f.write(np.asarray(sf.FREQS[:R], dtype="<i4").tobytes())
        f.write(pts.tobytes())
    mm = np.memmap(GGUF_PATH, dtype=np.uint8, mode="r")
    rows = []
    tot = dict(elements=0, codes=0, payload=0, e2=0)
    used_types = sorted({t[2] for t in tensors})
    print(f"MODEL {GGUF_PATH} bytes={file_bytes} tensors={len(tensors)} "
          f"types={[TYPE_NAMES.get(t, t) for t in used_types]} A={A}", flush=True)
    with open(wave_path, "wb") as wf:
        for name, dims, gtype, off in tensors:
            ne = 1
            for d in dims:
                ne *= int(d)
            if gtype == 0:
                nb = 4 * ne
            elif gtype == 1:
                nb = 2 * ne
            elif gtype == 8:
                nb = (ne // 32) * 34
            else:
                raise SystemExit(f"unsupported gguf type {gtype} on {name}")
            raw = bytes(mm[data_start + off: data_start + off + nb])
            vals = dequant(raw, gtype, ne)
            amax = float(np.abs(vals).max()) if ne else 0.0
            s = (A / amax) if amax > 0 else 1.0
            codes_total = (ne + L - 1) // L
            for c0 in range(0, codes_total, CHUNK):
                nc = min(CHUNK, codes_total - c0)
                v0 = c0 * L
                seg = np.zeros(nc * L, dtype=np.float32)
                take = max(0, min(v0 + nc * L, ne) - v0)
                seg[:take] = vals[v0:v0 + take]
                w = np.clip(np.rint(seg * s), -A, A).astype("<i4").reshape(nc, L)
                wave = np.zeros((nc, L, 2), dtype="<i4")
                wave[:, :, 0] = w
                valid = min(nc * L, max(0, ne - v0))
                wf.write(struct.pack("<QQ", nc, valid))
                wf.write(wave.tobytes())
            e2b = e2_bytes(codes_total)
            rows.append((name, TYPE_NAMES[gtype], ne, codes_total, nb, e2b))
            tot["elements"] += ne
            tot["codes"] += codes_total
            tot["payload"] += nb
            tot["e2"] += e2b
            print(f"T {name} {TYPE_NAMES[gtype]} ne={ne} codes={codes_total} "
                  f"E2={e2b} ratioE2pay={e2b / nb:.4f}", flush=True)
    t_produce = time.perf_counter() - t_start
    env = dict(os.environ)
    env["PATH"] = CU13_BIN + ";" + env.get("PATH", "")
    t0 = time.perf_counter()
    proc = subprocess.run([EXE, shapes_path, wave_path], capture_output=True,
                          text=True, env=env, timeout=1800)
    t_gpu = time.perf_counter() - t0
    print(proc.stdout[-3000:], flush=True)
    if proc.returncode != 0:
        print(proc.stderr[-2000:], file=sys.stderr, flush=True)
        raise SystemExit(f"gpu kernel failed rc={proc.returncode}")
    totals = {}
    for line in proc.stdout.splitlines():
        if line.startswith("TOTALS"):
            for kv in line.split()[1:]:
                k, v = kv.split("=")
                totals[k] = int(v)
    for p in (wave_path, shapes_path):
        try:
            os.remove(p)
        except OSError:
            pass
    wall = time.perf_counter() - t_start
    err = totals["err"]
    valid = totals["valid"]
    exact = totals["exact"]
    mae = err / valid if valid else 0.0
    exact_pct = 100.0 * exact / valid if valid else 0.0

    def tier(r):
        return "EXPECT" if r < 1.0 else ("CEILING" if r <= 1.20 else "FAIL")

    e1n = 56 * len(tensors) + tot["codes"] * 64
    e1t = 56 * len(tensors) + tot["codes"] * 66
    e1i = 56 * len(tensors) + tot["codes"] * 32
    lines = [
        "# Full-model epicycle GPU ledger (generated by run_fullmodel_gpu.py)",
        "",
        f"- Model: `{GGUF_PATH}` file={file_bytes} B, tensors={len(tensors)}, "
        f"types={[TYPE_NAMES.get(t, t) for t in used_types]}",
        f"- Elements={tot['elements']} codes={tot['codes']} (L={L} stored-order "
        f"values/code, shape={SHAPE}, amplitude A={A})",
        f"- Payload (tensor bytes)={tot['payload']} B",
        f"- Engine2 bytes={tot['e2']} ratio_payload={tot['e2'] / tot['payload']:.4f} "
        f"({tier(tot['e2'] / tot['payload'])}) ratio_file={tot['e2'] / file_bytes:.4f}",
        f"- Engine1 analytic normal={e1n} B ratio_payload={e1n / tot['payload']:.4f} "
        f"({tier(e1n / tot['payload'])}); tamed={e1t} B "
        f"ratio_payload={e1t / tot['payload']:.4f}; int16={e1i} B "
        f"ratio_payload={e1i / tot['payload']:.4f}",
        f"- GPU kernel (every code): mismatch={totals['mismatch']} "
        f"residual_max={totals['residual_max']} gpu_s={t_gpu:.2f} "
        f"produce_s={t_produce:.2f} wall_s={wall:.2f}",
        f"- Fidelity (every code, GPU): wave MAE_int={mae:.3f} exact={exact_pct:.2f}% "
        f"(valid channel-samples={valid}); weights->codes is a lossy projection",
        "",
        "| tensor | type | elements | codes | payload B | E2 B | E2/payload |",
        "|---|---|---|---|---|---|---|",
    ]
    for (name, tn, ne, nc, nb, e2b) in rows:
        lines.append(f"| {name} | {tn} | {ne} | {nc} | {nb} | {e2b} | {e2b / nb:.4f} |")
    lines += [
        "",
        "## Reading",
        "- Fidelity is catastrophic under this mapping (measured): typical",
        "  weights are tiny vs per-tensor amax, while every ring point sits",
        "  at full radius A — nearest-point projection renders full-amplitude",
        "  wavelets uncorrelated knob-to-input. Size passes trivially because",
        "  Engine2 is just packed codes; it does not imply a viable codec.",
        "- Reverse peel on GPU: mismatch/residual above are the measured",
        "  float32-kernel agreement (CPU reference is the float64 fixture path).",
        "- Engine1 analytic at 64/66/32 B/code (fixture-validated formulas).",
        "- Probe only; no production consumer.",
    ]
    with open(os.path.join(HERE, "FULLMODEL-GPU-LEDGER.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    rec_dir = os.path.join(HERE, "receipts")
    os.makedirs(rec_dir, exist_ok=True)
    receipt = [
        f"MODEL {os.path.basename(GGUF_PATH)} file_bytes={file_bytes} "
        f"tensors={len(tensors)} types={used_types}",
        f"ELEMENTS {tot['elements']} CODES {tot['codes']} PAYLOAD {tot['payload']}",
        f"E2 {tot['e2']} ratio_payload={tot['e2'] / tot['payload']:.4f} "
        f"ratio_file={tot['e2'] / file_bytes:.4f} tier={tier(tot['e2'] / tot['payload'])}",
        f"E1N {e1n} ratio_payload={e1n / tot['payload']:.4f} "
        f"E1T {e1t} ratio_payload={e1t / tot['payload']:.4f} "
        f"E1I {e1i} ratio_payload={e1i / tot['payload']:.4f}",
        f"GPU codes={totals['codes']} mismatch={totals['mismatch']} "
        f"residual_max={totals['residual_max']} gpu_s={t_gpu:.2f} "
        f"produce_s={t_produce:.2f} wall_s={wall:.2f}",
        f"FIDELITY mae_int={mae:.3f} exact_pct={exact_pct:.2f} valid={valid}",
    ]
    with open(os.path.join(rec_dir, "fullmodel_gpu.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(receipt) + "\n")
    print("FULLMODEL-GPU-LEDGER.md written; receipt: receipts/fullmodel_gpu.txt", flush=True)
    for r in receipt:
        print(r, flush=True)


if __name__ == "__main__":
    main()
