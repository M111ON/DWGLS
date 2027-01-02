"""Q4_K/Q6_K port + big-model ring-set decision probe (2027-01-02).

Prior-art verdict: close-but-different. The epicycle probe dequant
dispatch covered F32/F16/Q8_0 (+BF16 in spotcheck) and failed loud on
Q4_K/Q6_K (run_fullmodel_probe.py dequant). gguf-py (llama.cpp) has
independent python dequantizers (oracle here, not modified).
This probe: (0) ports Q4_K/Q6_K dequant from ggml-quants.c semantics
and verifies byte-for-byte against the gguf-py oracle on real blocks;
(1) inventories two real Q4_K_M models (Ornith-35B dense, LFM-8B-A1B
MoE) by tensor type + payload bits/value; (2) measures epicycle
ring-set fidelity (corr / MAE-global-alpha / dup-extra) per config
against the Q4_K_M payload denominator (ceiling 1.20x, EXPECT <1.0x);
(3) times dequant+encode on samples and extrapolates a CPU full-model
pass. Writes Q4K-BIGMODEL-LEDGER.md + receipts/q4k_bigmodel.txt.
Probe only; no production code changed.
"""
import os
import struct
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, r"D:\llama\llama.cpp-b13532-src\gguf-py")
import epicycle_engine as ee  # noqa: E402
from checklist_round2_probe import ring_components  # noqa: E402
from coarse_scan2_probe import collisions  # noqa: E402
from gguf.constants import GGMLQuantizationType as QT  # noqa: E402
from gguf.quants import Q4_K as OracleQ4K, Q6_K as OracleQ6K  # noqa: E402

sf = ee.sf
A_AMP = 16384
L = sf.L
TAKE_CODES = 262144
SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
FMT = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 10: "Q", 11: "q", 12: "d"}
TID = {n: int(getattr(QT, n).value) for n in ("F32", "F16", "Q8_0", "Q4_K", "Q6_K")}
# payload bytes per block / values per block
BLOCK = {TID["Q8_0"]: (34, 32), TID["Q4_K"]: (144, 256), TID["Q6_K"]: (210, 256)}
SETS = {"123": (1, 2, 3), "1234": (1, 2, 3, 4), "12348": (1, 2, 3, 4, 8),
        "1-8": (1, 2, 3, 4, 5, 6, 7, 8)}
MODELS = [
    ("Ornith-1.5-35B-Q4_K_M", r"D:\models\Ornith-1.5-35B-Q4_K_M.gguf",
     ["token_embd.weight", "blk.0.attn_q.weight", "blk.0.ffn_gate.weight",
      "blk.10.ffn_gate.weight"]),
    ("LFM2.5-8B-A1B-Q4_K_M", r"D:\models\LFM2.5-8B-A1B-Q4_K_M.gguf",
     ["token_embd.weight", "blk.0.attn_q.weight", "blk.0.ffn_gate_exps.weight"]),
]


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


def _f16col(a, c0, c1):
    return a[:, c0:c1].copy().view("<f2").reshape(-1).astype(np.float32)


def dequant_q4k(raw, ne):
    """ggml-quants.c dequantize_row_q4_K semantics, vectorized."""
    nb = ne // 256
    assert nb * 256 == ne and len(raw) == nb * 144, (ne, len(raw))
    a = np.frombuffer(raw, dtype=np.uint8).reshape(nb, 144)
    d = _f16col(a, 0, 2)
    dmin = _f16col(a, 2, 4)
    scales = a[:, 4:16]
    sc = np.zeros((nb, 8), dtype=np.float32)
    mn = np.zeros((nb, 8), dtype=np.float32)
    sc[:, :4] = scales[:, :4] & 63
    mn[:, :4] = scales[:, 4:8] & 63
    for j in range(4, 8):
        sc[:, j] = (scales[:, j + 4] & 0xF) | ((scales[:, j - 4] >> 6) << 4)
        mn[:, j] = (scales[:, j + 4] >> 4) | ((scales[:, j] >> 6) << 4)
    qs = a[:, 16:144].reshape(nb, 4, 32)
    nib = np.stack([qs & 15, qs >> 4], axis=2).reshape(nb, 8, 32).astype(np.float32)
    D = (d[:, None] * sc)[:, :, None]
    DM = (dmin[:, None] * mn)[:, :, None]
    return (D * nib - DM).reshape(-1)


def dequant_q6k(raw, ne):
    """ggml-quants.c dequantize_row_q6_K semantics, vectorized per scale group."""
    nb = ne // 256
    assert nb * 256 == ne and len(raw) == nb * 210, (ne, len(raw))
    a = np.frombuffer(raw, dtype=np.uint8).reshape(nb, 210)
    d = _f16col(a, 208, 210)
    scales = a[:, 192:208].copy().view(np.int8).astype(np.float32)
    ql = a[:, :128]
    qh = a[:, 128:192]
    out = np.zeros((nb, 256), dtype=np.float32)
    for k in range(16):
        half = k // 8
        p = (k % 8) // 2
        within = (k % 8) % 2
        l = within * 16 + np.arange(16)
        ql_idx = half * 64 + (32 if p % 2 == 1 else 0) + l
        qv = ql[:, ql_idx]
        qv = (qv >> 4) if p >= 2 else (qv & 15)
        hv = (qh[:, half * 32 + l] >> (p * 2)) & 3
        q = (qv.astype(np.int16) | (hv.astype(np.int16) << 4)) - 32
        out[:, k * 16:(k + 1) * 16] = d[:, None] * scales[:, k, None] * q.astype(np.float32)
    return out.reshape(-1)


def dequant(raw, gtype, ne):
    if gtype == TID["F32"]:
        return np.frombuffer(raw, dtype="<f4").astype(np.float32)[:ne]
    if gtype == TID["F16"]:
        return np.frombuffer(raw, dtype="<f2").astype(np.float32)[:ne]
    if gtype == TID["Q8_0"]:
        nb = ne // 32
        sc = _f16col(np.frombuffer(raw, dtype=np.uint8).reshape(nb, 34), 0, 2)
        vals = np.frombuffer(raw, dtype=np.uint8).reshape(nb, 34)[:, 2:].copy().view(np.int8).astype(np.float32)
        return (vals * sc[:, None]).reshape(-1)
    if gtype == TID["Q4_K"]:
        return dequant_q4k(raw, ne)
    if gtype == TID["Q6_K"]:
        return dequant_q6k(raw, ne)
    raise SystemExit(f"unsupported gguf type {gtype}")


def payload_bytes(gtype, ne):
    if gtype == TID["F32"]:
        return ne * 4
    if gtype == TID["F16"]:
        return ne * 2
    bb, bv = BLOCK[gtype]
    return (ne // bv) * bb


def type_name(gtype):
    for n, v in TID.items():
        if v == gtype:
            return n
    return f"T{gtype}"


def read_tensor_prefix(path, ds, meta, take_vals):
    name, dims, gtype, off = meta
    ne = 1
    for d in dims:
        ne *= int(d)
    take = min(take_vals, ne)
    if gtype in BLOCK:
        bb, bv = BLOCK[gtype]
        take = (take // bv) * bv
        nbytes = (take // bv) * bb
    elif gtype == TID["F32"]:
        nbytes = take * 4
    elif gtype == TID["F16"]:
        nbytes = take * 2
    else:
        raise SystemExit(f"{name}: unsupported type {gtype}")
    mm = np.memmap(path, dtype=np.uint8, mode="r")
    raw = bytes(mm[ds + off: ds + off + nbytes])
    return raw, take, ne


def oracle_check(path, ds, tensors, lines, rec):
    for (tname, oracle_cls, tid) in (("Q4_K", OracleQ4K, TID["Q4_K"]),
                                    ("Q6_K", OracleQ6K, TID["Q6_K"])):
        meta = next((t for t in tensors if t[2] == tid), None)
        if meta is None:
            lines.append(f"- oracle {tname}: no tensor of this type in file")
            rec.append(f"ORACLE {tname} absent")
            continue
        bb, bv = BLOCK[tid]
        nblk = 2048
        raw, take, _ne = read_tensor_prefix(path, ds, meta, nblk * bv)
        mine = dequant_q4k(raw, take) if tid == TID["Q4_K"] else dequant_q6k(raw, take)
        blocks = np.frombuffer(raw, dtype=np.uint8).reshape(nblk, bb).copy()
        ref = oracle_cls.dequantize_blocks(blocks).astype(np.float32).reshape(-1)
        md = float(np.abs(mine - ref).max())
        mx = float(np.abs(ref).max())
        verdict = "PASS" if md == 0.0 else ("PASS(tiny)" if md <= 1e-6 * max(mx, 1e-30) else "FAIL")
        line = (f"- oracle {tname} vs gguf-py on first {nblk} blocks of `{meta[0]}`: "
                f"maxabsdiff={md:.3e} (refmax={mx:.6g}) -> {verdict}")
        lines.append(line)
        rec.append(f"ORACLE {tname} tensor={meta[0]} maxdiff={md:.3e} {verdict}")
        print(line, flush=True)


def metrics(wave, base, freqs):
    shapes = [base[i % 3] for i in range(len(freqs))]
    t0 = time.perf_counter()
    codes, _, _ = sf.decode(wave, shapes, freqs)
    rend = sf.encode(codes, shapes, freqs)
    dt = time.perf_counter() - t0
    wf = wave.astype(np.float64)
    rf = rend.astype(np.float64)
    alpha = float((rf * wf).sum() / (rf * rf).sum())
    mae_g = float(np.abs(rf * alpha - wf).mean())
    meanabs = float(np.abs(wf).mean())
    corr = float(np.corrcoef(wf[:, :, 0].ravel(), rf[:, :, 0].ravel())[0, 1])
    _d, dupx, _g, _b = collisions(codes, wave)
    return corr, mae_g, meanabs, dupx, dt


def slide_q4(wave, base):
    """R=3 angle codes + per-ring LS slide quantized to 4 bits (decide B)."""
    codes, _, _ = sf.decode(wave, base, (1, 2, 3))
    comps = ring_components(codes, base)
    wf16 = wave.astype(np.float64).reshape(len(wave), -1)
    G = np.einsum("nki,nji->nkj", comps, comps) + 1e-9 * np.eye(3)[None, :, :]
    b = np.einsum("nki,ni->nk", comps, wf16)
    s_ls = np.linalg.solve(G, b[:, :, None])[:, :, 0]
    sv = s_ls.copy()
    q = 4
    levels = (1 << q) - 1
    for k in range(3):
        lo, hi = float(s_ls[:, k].min()), float(s_ls[:, k].max())
        step = (hi - lo) / levels if levels else 1.0
        sv[:, k] = np.clip(np.rint((s_ls[:, k] - lo) / step), 0, levels) * step + lo
    pred = np.einsum("nk,nki->ni", sv, comps)
    mae = float(np.abs(pred - wf16).mean())
    meanabs = float(np.abs(wf16).mean())
    x0 = wf16[:, 0::2].ravel()
    corr = float(np.corrcoef(x0, pred[:, 0::2].ravel())[0, 1])
    return corr, mae, meanabs


def main():
    base = sf.make_shape_set("circle")
    lines = ["# Q4_K/Q6_K port + big-model ring-set decision ledger (generated by q4k_bigmodel_probe.py)", "",
             f"GGUF type ids (gguf-py enum): {TID}", ""]
    rec = [f"TIDS {TID}"]
    totals = {}
    for (label, path, targets) in MODELS:
        if not os.path.exists(path):
            lines.append(f"## {label}: MISSING {path}")
            rec.append(f"{label} MISSING")
            continue
        _align, tensors, ds = parse_gguf(path)
        fsize = os.path.getsize(path)
        lines.append(f"## {label} ({path}, {fsize} B, {len(tensors)} tensors, data_start={ds})")
        lines.append("")
        # inventory
        lines.append("### Inventory by type")
        lines.append("")
        lines.append("| type | tensors | params | payload B | bits/val |")
        lines.append("|---|---|---|---|---|")
        by_type = {}
        tot_params = 0
        tot_bytes = 0
        for (_nm, dims, gtype, _off) in tensors:
            ne = 1
            for d in dims:
                ne *= int(d)
            if gtype not in BLOCK and gtype not in (TID["F32"], TID["F16"]):
                raise SystemExit(f"{label}: unsupported tensor type {gtype} in inventory")
            pb = payload_bytes(gtype, ne)
            e = by_type.setdefault(gtype, [0, 0, 0])
            e[0] += 1
            e[1] += ne
            e[2] += pb
            tot_params += ne
            tot_bytes += pb
        for gtype in sorted(by_type):
            c, np_, pb = by_type[gtype]
            lines.append(f"| {type_name(gtype)} | {c} | {np_} | {pb} | {8 * pb / np_:.4f} |")
            rec.append(f"INV {label} {type_name(gtype)} tensors={c} params={np_} bytes={pb}")
        lines.append(f"| TOTAL | {len(tensors)} | {tot_params} | {tot_bytes} | {8 * tot_bytes / tot_params:.4f} |")
        lines.append("")
        rec.append(f"INV {label} TOTAL params={tot_params} payload_bytes={tot_bytes} bits_per_val={8 * tot_bytes / tot_params:.4f}")
        totals[label] = (tot_params, tot_bytes)
        # oracle correctness
        lines.append("### Dequant oracle check (mine vs gguf-py, real blocks)")
        lines.append("")
        oracle_check(path, ds, tensors, lines, rec)
        lines.append("")
        # fidelity per target tensor
        tmap = {t[0]: t for t in tensors}
        for tname in targets:
            meta = tmap.get(tname)
            if meta is None:
                lines.append(f"### {tname}: ABSENT in {label}")
                rec.append(f"{label} {tname} ABSENT")
                continue
            gtype = meta[2]
            bb, bv = BLOCK[gtype] if gtype in BLOCK else ((4, 1) if gtype == TID["F32"] else (2, 1))
            payload_bpv = 8 * bb / bv
            t0 = time.perf_counter()
            raw, take, ne_full = read_tensor_prefix(path, ds, meta, TAKE_CODES * L)
            vals = dequant(raw, gtype, take)
            t_deq = time.perf_counter() - t0
            amax = float(np.abs(vals).max())
            s = A_AMP / amax if amax > 0 else 1.0
            nc = take // L
            w = np.clip(np.rint(vals[:nc * L] * s), -A_AMP, A_AMP).astype(np.int32).reshape(nc, L)
            wave = np.zeros((nc, L, 2), dtype=np.int32)
            wave[:, :, 0] = w
            lines.append(f"### {label} :: {tname} (type={type_name(gtype)}, ne={ne_full}, sample={take} vals/{nc} codes, payload={payload_bpv:.4f} bits/val, dequant={t_deq:.2f}s)")
            lines.append("")
            lines.append("| config | bits/code | bits/val | xpayload | corr | MAE_g (norm) | dup-extra |")
            lines.append("|---|---|---|---|---|---|---|")
            for (sname, freqs) in SETS.items():
                corr, mae_g, meanabs, dupx, dt = metrics(wave, base, freqs)
                bits = 6 * len(freqs)
                bpv = bits / L
                lines.append(f"| {sname} | {bits} | {bpv:.3f} | {bpv / payload_bpv:.3f} | {corr:.4f} | {mae_g:.1f} ({mae_g / meanabs:.4f}) | {dupx} |")
                rec.append(f"FID {label} {tname} {type_name(gtype)} set={sname} bits={bits} xpay={bpv / payload_bpv:.3f} corr={corr:.4f} MAEg={mae_g:.1f} norm={mae_g / meanabs:.4f} dup={dupx} sec={dt:.2f}")
                print(rec[-1], flush=True)
            corr_s, mae_s, meanabs_s = slide_q4(wave, base)
            bits = 18 + 3 * 4
            bpv = bits / L
            lines.append(f"| 123+slideq4 | {bits} | {bpv:.3f} | {bpv / payload_bpv:.3f} | {corr_s:.4f} | {mae_s:.1f} ({mae_s / meanabs_s:.4f}) | - |")
            rec.append(f"FID {label} {tname} {type_name(gtype)} set=123+slideq4 bits={bits} xpay={bpv / payload_bpv:.3f} corr={corr_s:.4f} MAE={mae_s:.1f} norm={mae_s / meanabs_s:.4f}")
            print(rec[-1], flush=True)
            rec.append(f"TIME {label} {tname} dequant_vals={take} sec={t_deq:.3f} vals_per_sec={take / max(t_deq, 1e-9):.0f}")
            lines.append("")
            lines.append(f"dequant throughput this sample: {take / max(t_deq, 1e-9):.0f} vals/s")
            lines.append("")
    lines += [
        "## Reading (decisions by results)",
        "- Oracle PASS (maxdiff ~0) clears the Q4_K_M blocker: dequant port is correct on real blocks.",
        "- Config passes ceiling iff bits/val / payload bits/val <= 1.20 (EXPECT tier < 1.00).",
        "  Q4_K payload = 4.5 bits/val, so 48-bit sets (6 bits/val) exceed the ceiling on Q4_K tensors.",
        "- Waveform-as-storage (int32 = 64 bits/val) cannot meet any Q4_K_M payload; codes/render path only remains.",
        "- Probe only; sample = first values of each tensor; full-model write-back arbiter still pending.",
    ]
    with open(os.path.join(HERE, "Q4K-BIGMODEL-LEDGER.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    rec_dir = os.path.join(HERE, "receipts")
    os.makedirs(rec_dir, exist_ok=True)
    with open(os.path.join(HERE, "receipts", "q4k_bigmodel.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(rec) + "\n")
    print("Q4K-BIGMODEL-LEDGER.md written; receipt: receipts/q4k_bigmodel.txt", flush=True)
    print(f"TOTALS {totals}", flush=True)


if __name__ == "__main__":
    main()
