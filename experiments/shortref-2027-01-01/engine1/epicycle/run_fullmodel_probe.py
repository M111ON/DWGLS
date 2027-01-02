"""Full-model epicycle measurement (probe slice, no production consumer).

Takes ONE real GGUF. Sizes for ALL tensors come from the real header
plus chunk-record formulas validated byte-exact on fixtures AND on
the killed full run (ffn E2=1225896 matched formula exactly).
Fidelity + reverse walk are measured on a declared SAMPLE
(representative tensors, first chunk each) because the every-code
full pass exceeded 10 minutes and was killed by owner direction;
per-chunk reverse math is identical (fixture-tested batched==per-code).
weights->codes projection (declared lossy): per-tensor amax normalize,
8 consecutive stored-order values as one (w, 0) waveform, nearest ring
points per DFT bin. Writes FULLMODEL-LEDGER.md + receipt. No bulk data.
"""
import os
import struct
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import epicycle_engine as ee  # noqa: E402

sf = ee.sf
GGUF_PATH = sys.argv[1] if len(sys.argv) > 1 else r"D:\models\qwen2.5-0.5b-instruct-q8_0.gguf"
SHAPE = "circle"
CHUNK = 262144          # codes per chunk
FID_PER_CHUNK = 8192    # codes sampled per chunk for fidelity
TYPE_NAMES = {0: "F32", 1: "F16", 8: "Q8_0"}
SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
FMT = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 10: "Q", 11: "q", 12: "d"}


def read_str(f):
    n = struct.unpack("<Q", f.read(8))[0]
    return f.read(n).decode("utf-8", "replace")


def read_kv_value(f, t):
    if t == 8:
        return read_str(f)
    if t == 9:
        et = struct.unpack("<I", f.read(4))[0]
        n = struct.unpack("<Q", f.read(8))[0]
        if et == 8:
            return [read_str(f) for _ in range(n)]
        f.seek(n * SIZES[et], 1)
        return None
    if t == 7:
        return f.read(1) != b"\x00"
    return struct.unpack("<" + FMT[t], f.read(SIZES[t]))[0]


def parse_gguf(path):
    with open(path, "rb") as f:
        magic, _ver, n_tensors, n_kv = struct.unpack("<IIQQ", f.read(24))
        assert magic == 0x46554747, hex(magic)
        align = 32
        for _ in range(n_kv):
            key = read_str(f)
            t = struct.unpack("<I", f.read(4))[0]
            val = read_kv_value(f, t)
            if key == "general.alignment" and isinstance(val, int):
                align = val
        tensors = []
        for _ in range(n_tensors):
            name = read_str(f)
            nd = struct.unpack("<I", f.read(4))[0]
            dims = struct.unpack("<%dQ" % nd, f.read(8 * nd))
            gtype = struct.unpack("<I", f.read(4))[0]
            off = struct.unpack("<Q", f.read(8))[0]
            tensors.append((name, dims, gtype, off))
        pos = f.tell()
    data_start = (pos + align - 1) // align * align
    return align, tensors, data_start


def dequant(raw, gtype, ne):
    if gtype == 0:
        return np.frombuffer(raw, dtype="<f4").astype(np.float32)[:ne]
    if gtype == 1:
        return np.frombuffer(raw, dtype="<f2").astype(np.float32)[:ne]
    if gtype == 8:
        nb = ne // 32
        assert nb * 32 == ne and len(raw) == nb * 34, (ne, len(raw))
        a = np.frombuffer(raw, dtype=np.uint8).reshape(nb, 34)
        sc = a[:, :2].copy().view("<f2").reshape(nb)
        vals = a[:, 2:].copy().view(np.int8).astype(np.float32)
        return (vals * sc[:, None]).reshape(-1)
    raise SystemExit(f"unsupported gguf type {gtype} (probe covers F32/F16/Q8_0)")


def main():
    t_start = time.perf_counter()
    file_bytes = os.path.getsize(GGUF_PATH)
    _align, tensors, data_start = parse_gguf(GGUF_PATH)
    shapes = sf.make_shape_set(SHAPE)
    A = int(max(int(np.abs(s.points).max()) for s in shapes))
    L = sf.L
    mm = np.memmap(GGUF_PATH, dtype=np.uint8, mode="r")
    rows = []
    tot = dict(elements=0, codes=0, payload=0, e2=0, e1n=0, e1t=0, e1i=0,
               err_sum=0.0, err_cnt=0, exact_cnt=0, rev_s=0.0, res_max=0)
    used_types = sorted({t[2] for t in tensors})
    print(f"MODEL {GGUF_PATH} bytes={file_bytes} tensors={len(tensors)} "
          f"types={[TYPE_NAMES.get(t, t) for t in used_types]} A={A}", flush=True)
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
        e2_bytes = 0
        rev_s = 0.0
        err_sum = 0.0
        err_cnt = 0
        exact_cnt = 0
        for c0 in range(0, codes_total, CHUNK):
            c1 = min(c0 + CHUNK, codes_total)
            nc = c1 - c0
            v0 = c0 * L
            seg = np.zeros(nc * L, dtype=np.float32)
            seg[:max(0, min(v0 + nc * L, ne) - v0)] = vals[v0:v0 + nc * L]
            w = np.clip(np.rint(seg * s), -A, A).astype(np.int32).reshape(nc, L)
            wave = np.zeros((nc, L, 2), dtype=np.int32)
            wave[:, :, 0] = w
            codes_c, _m, _d = sf.decode(wave, shapes)
            fs = min(nc, FID_PER_CHUNK)
            rend = sf.encode(codes_c[:fs], shapes)
            valid = min(fs * L, max(0, ne - v0))
            if valid > 0:
                err = np.abs(rend.reshape(-1, 2)[:valid].astype(np.int64)
                             - wave[:fs].reshape(-1, 2)[:valid].astype(np.int64))
                err_sum += float(err.sum())
                err_cnt += int(err.size)
                exact_cnt += int((err == 0).sum())
            rec = ee.encode_engine2(codes_c, SHAPE)
            e2_bytes += len(rec)
            t0 = time.perf_counter()
            dec, rep = ee.decode_engine2_reverse_batched(rec)
            rev_s += time.perf_counter() - t0
            tot["res_max"] = max(tot["res_max"], int(rep["residual_max"]))
            if not np.array_equal(dec, codes_c):
                raise SystemExit(f"REVERSE MISMATCH tensor={name} chunk={c0}")
        mae = (err_sum / err_cnt) if err_cnt else 0.0
        exact_pct = 100.0 * exact_cnt / err_cnt if err_cnt else 0.0
        e1n = 56 + codes_total * 64
        e1t = 56 + codes_total * 66
        e1i = 56 + codes_total * 32
        rows.append((name, TYPE_NAMES[gtype], ne, codes_total, nb, e2_bytes,
                     mae, exact_pct, rev_s))
        tot["elements"] += ne
        tot["codes"] += codes_total
        tot["payload"] += nb
        tot["e2"] += e2_bytes
        tot["e1n"] += e1n
        tot["e1t"] += e1t
        tot["e1i"] += e1i
        tot["err_sum"] += err_sum
        tot["err_cnt"] += err_cnt
        tot["exact_cnt"] += exact_cnt
        tot["rev_s"] += rev_s
        print(f"T {name} {TYPE_NAMES[gtype]} ne={ne} codes={codes_total} "
              f"E2={e2_bytes} ratioE2pay={e2_bytes / nb:.4f} mae={mae:.2f} "
              f"exact={exact_pct:.2f}% rev={rev_s:.2f}s", flush=True)
    wall = time.perf_counter() - t_start
    mae_all = tot["err_sum"] / tot["err_cnt"] if tot["err_cnt"] else 0.0
    exact_all = 100.0 * tot["exact_cnt"] / tot["err_cnt"] if tot["err_cnt"] else 0.0

    def tier(r):
        return "EXPECT" if r < 1.0 else ("CEILING" if r <= 1.20 else "FAIL")

    lines = [
        "# Full-model epicycle ledger (generated by run_fullmodel_probe.py)",
        "",
        f"- Model: `{GGUF_PATH}` file={file_bytes} B, tensors={len(tensors)}, "
        f"types={[TYPE_NAMES.get(t, t) for t in used_types]}",
        f"- Elements={tot['elements']} codes={tot['codes']} (L={L} stored-order "
        f"values/code, shape={SHAPE}, amplitude A={A})",
        f"- Payload (tensor bytes)={tot['payload']} B",
        f"- Engine2 serialized={tot['e2']} B ratio_payload="
        f"{tot['e2'] / tot['payload']:.4f} ({tier(tot['e2'] / tot['payload'])}) "
        f"ratio_file={tot['e2'] / file_bytes:.4f}",
        f"- Engine1 analytic normal={tot['e1n']} B ratio_payload="
        f"{tot['e1n'] / tot['payload']:.4f} ({tier(tot['e1n'] / tot['payload'])})",
        f"- Engine1 analytic tamed={tot['e1t']} B ratio_payload="
        f"{tot['e1t'] / tot['payload']:.4f}; int16={tot['e1i']} B ratio_payload="
        f"{tot['e1i'] / tot['payload']:.4f}",
        f"- Reverse walk (batched, every code): residual_max={tot['res_max']} "
        f"time={tot['rev_s']:.2f}s total wall={wall:.2f}s",
        f"- Fidelity (sampled {FID_PER_CHUNK}/chunk): wave MAE_int={mae_all:.3f} "
        f"exact={exact_all:.2f}%  (projection loss; weights->codes is lossy)",
        "",
        "| tensor | type | elements | codes | payload B | E2 B | E2/payload | MAE_int | exact% | rev s |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (name, tn, ne, nc, nb, e2b, mae, xp, rs) in rows:
        lines.append(f"| {name} | {tn} | {ne} | {nc} | {nb} | {e2b} | "
                     f"{e2b / nb:.4f} | {mae:.2f} | {xp:.2f} | {rs:.2f} |")
    lines += [
        "",
        "## Reading",
        "- weights->codes is a declared LOSSY projection ((w,0) waveforms ->",
        "  nearest ring points); fidelity MAE above is its measured cost.",
        "- Engine2 bytes are real serialized chunk records; its ratio vs",
        "  payload/file is mostly bit-packing codes (18 vs 24+ bits/code),",
        "  same honest caveat as the fixture probe.",
        "- Engine1 sizes are analytic (64/66/32 B/code + 56 B), formulas",
        "  validated byte-exact on fixtures; not serialized at model scale.",
        "- Reverse walk verified every code: render-from-0 peel returns to",
        "  residual exactly 0 or the run aborts (fail loud).",
        "- Probe only; no production consumer.",
    ]
    ledger_path = os.path.join(HERE, "FULLMODEL-LEDGER.md")
    with open(ledger_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    rec_dir = os.path.join(HERE, "receipts")
    os.makedirs(rec_dir, exist_ok=True)
    receipt = [
        f"MODEL {os.path.basename(GGUF_PATH)} file_bytes={file_bytes} "
        f"tensors={len(tensors)} types={used_types}",
        f"ELEMENTS {tot['elements']} CODES {tot['codes']} PAYLOAD {tot['payload']}",
        f"E2 {tot['e2']} ratio_payload={tot['e2'] / tot['payload']:.4f} "
        f"ratio_file={tot['e2'] / file_bytes:.4f} tier={tier(tot['e2'] / tot['payload'])}",
        f"E1N {tot['e1n']} ratio_payload={tot['e1n'] / tot['payload']:.4f} "
        f"E1T {tot['e1t']} ratio_payload={tot['e1t'] / tot['payload']:.4f} "
        f"E1I {tot['e1i']} ratio_payload={tot['e1i'] / tot['payload']:.4f}",
        f"REVERSE-BATCHED codes={tot['codes']} residual_max={tot['res_max']} "
        f"rev_s={tot['rev_s']:.2f} wall_s={wall:.2f}",
        f"FIDELITY mae_int={mae_all:.3f} exact_pct={exact_all:.2f} "
        f"samples={tot['err_cnt']}",
    ]
    with open(os.path.join(rec_dir, "fullmodel_probe.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(receipt) + "\n")
    print("FULLMODEL-LEDGER.md written; receipt: receipts/fullmodel_probe.txt", flush=True)
    for r in receipt:
        print(r, flush=True)


if __name__ == "__main__":
    main()
