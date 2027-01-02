"""Spot-check epicycle measurements on other models (probe).

Per model: header sizes (analytic Engine2/Engine1 formulas validated
on Qwen0.5B), plus a 262144-code sample from one large tensor:
projection fidelity (circle) + global/per-code gain MAE + line-2
causal variants B/C at k=2.25. Unsupported tensor types fail loud
per model and are recorded (no guessing). Scale uses sample amax.
Writes SPOTCHECK-MODELS-LEDGER.md + receipts/spotcheck_models.txt.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import epicycle_engine as ee  # noqa: E402
from run_fullmodel_probe import parse_gguf, TYPE_NAMES  # noqa: E402
from line2_variants_probe import variant_b, variant_c  # noqa: E402

sf = ee.sf
MODELS = [
    r"D:\models\embeddinggemma-2-Q8_0.gguf",
    r"D:\models\nomic-embed-text-v2-moe.Q8_0.gguf",
    r"D:\models\nomic-embed-text-v2-moe.f16.gguf",
    r"D:\models\LFM2.5-8B-A1B-Q4_K_M.gguf",
]
TYPE_SIZES = {0: 4, 1: 2, 30: 2}  # per element; Q8_0 handled separately
SUPPORTED = {0, 1, 8, 30}
TAKE_CODES = 262144
L = sf.L


def e2_bytes(codes_total):
    total, n = 0, codes_total
    while n > 0:
        c = min(n, 262144)
        total += 56 + (c * 18 + 7) // 8
        n -= c
    return total


def dequant_partial(raw, gtype, ne):
    if gtype == 0:
        return np.frombuffer(raw, dtype="<f4").astype(np.float32)[:ne]
    if gtype == 1:
        return np.frombuffer(raw, dtype="<f2").astype(np.float32)[:ne]
    if gtype == 30:
        u = np.frombuffer(raw, dtype="<u2").astype(np.uint32) << 16
        return u.view(np.float32).astype(np.float32)[:ne]
    if gtype == 8:
        nb = ne // 32
        a = np.frombuffer(raw, dtype=np.uint8).reshape(nb, 34)
        sc = a[:, :2].copy().view("<f2").reshape(nb)
        vals = a[:, 2:].copy().view(np.int8).astype(np.float32)
        return (vals * sc[:, None]).reshape(-1)[:ne]
    raise ValueError(f"unsupported type {gtype}")


def payload_bytes(gtype, ne):
    if gtype == 8:
        return (ne // 32) * 34
    return TYPE_SIZES[gtype] * ne


def main():
    shapes = sf.make_shape_set("circle")
    A = 16384
    rows = []
    for path in MODELS:
        base = os.path.basename(path)
        try:
            _al, tensors, ds = parse_gguf(path)
        except Exception as e:  # noqa: BLE001
            print(f"{base}: HEADER FAIL {e}", flush=True)
            rows.append((base, "HEADER-FAIL", "", "", ""))
            continue
        types = sorted({t[2] for t in tensors})
        names = {0: "F32", 1: "F16", 8: "Q8_0", 30: "BF16"}
        tdesc = [names.get(t, f"T{t}") for t in types]
        if not set(types) <= SUPPORTED:
            print(f"{base}: UNSUPPORTED types={tdesc} (fail loud, sizes skipped)", flush=True)
            rows.append((base, ",".join(tdesc), "UNSUPPORTED", "", ""))
            continue
        elements = 0
        payload = 0
        codes_total = 0
        largest = None
        for (name, dims, gtype, off) in tensors:
            ne = 1
            for d in dims:
                ne *= int(d)
            elements += ne
            payload += payload_bytes(gtype, ne)
            codes_total += (ne + L - 1) // L
            if largest is None or ne > largest[1]:
                largest = (name, ne, gtype, off)
        e2 = e2_bytes(codes_total)
        # sample from largest tensor (first TAKE_CODES*L values)
        name, ne_full, gtype, off = largest
        take_elems = min(TAKE_CODES * L, ne_full)
        if gtype == 8:
            take_elems = (take_elems // 32) * 32
            nb = (take_elems // 32) * 34
        elif gtype == 0:
            nb = 4 * take_elems
        else:
            nb = 2 * take_elems
        mm = np.memmap(path, dtype=np.uint8, mode="r")
        raw = bytes(mm[ds + off: ds + off + nb])
        vals = dequant_partial(raw, gtype, take_elems)
        amax = float(np.abs(vals).max())
        s = A / amax if amax > 0 else 1.0
        nc = take_elems // L
        w = np.clip(np.rint(vals[:nc * L] * s), -A, A).astype(np.int32).reshape(nc, L)
        wave = np.zeros((nc, L, 2), dtype=np.int32)
        wave[:, :, 0] = w
        codes, _, _ = sf.decode(wave, shapes)
        rend = sf.encode(codes, shapes)
        wf = wave.astype(np.float64)
        rf = rend.astype(np.float64)
        mae = float(np.abs(rf - wf).mean())
        ag = float((rf * wf).sum() / (rf * rf).sum())
        mae_g = float(np.abs(rf * ag - wf).mean())
        num = (rf * wf).sum(axis=(1, 2))
        den = (rf * rf).sum(axis=(1, 2))
        alpha = num / np.where(den > 0, den, 1.0)
        mae_pc = float(np.abs(rf * alpha[:, None, None] - wf).mean())
        x0 = wf[:, :, 0].ravel()
        y0 = rf[:, :, 0].ravel()
        corr = float(np.corrcoef(x0, y0)[0, 1])
        S = rend.reshape(-1).astype(np.int64)
        rec_b, trig_b, side_b = variant_b(S, 2.25)
        mae_b = float(np.abs(rec_b - S.astype(np.float64)).mean())
        rec_c, trig_c, side_c = variant_c(S, 2.25)
        mae_c = float(np.abs(rec_c - S.astype(np.float64)).mean())
        line = (f"{base}: types={tdesc} elements={elements} codes={codes_total} "
                f"payload={payload} E2={e2} ratio={e2 / payload:.4f} | sample={name} "
                f"corr={corr:.4f} MAE={mae:.1f} MAE_global={mae_g:.1f} MAE_percode={mae_pc:.1f} | "
                f"B trig={100.0 * trig_b.mean():.2f}% MAE={mae_b:.3f} | "
                f"C trig={100.0 * trig_c.mean():.2f}% MAE={mae_c:.3f}")
        print(line, flush=True)
        rows.append((base, ",".join(tdesc),
                     f"{elements}/{codes_total}/{payload}/{e2}/{e2 / payload:.4f}",
                     f"{name} corr={corr:.4f} MAE={mae:.1f} g={mae_g:.1f} pc={mae_pc:.1f}",
                     f"B {100.0 * trig_b.mean():.2f}%/{mae_b:.3f} C {100.0 * trig_c.mean():.2f}%/{mae_c:.3f}"))
    lines = [
        "# Spot-check other models (generated by spotcheck_models_probe.py)",
        "",
        "Per model: analytic sizes from real header + 262144-code sample",
        "from largest tensor (projection fidelity + line-2 B/C k=2.25).",
        "Scale from sample amax. Unsupported types fail loud per model.",
        "",
        "| model | types | elements/codes/payload/E2/ratio | sample fidelity | line2 B/C |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |")
    lines += [
        "",
        "## Reading",
        "- Compare vs Qwen2.5-0.5B reference: E2/payload 0.2647 (Q8_0),",
        "  sample corr 0.74, MAE 16260 -> global-alpha ~202.",
        "- Unsupported types are recorded, not guessed.",
        "- Probe only; no production consumer.",
    ]
    with open(os.path.join(HERE, "SPOTCHECK-MODELS-LEDGER.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    rec_dir = os.path.join(HERE, "receipts")
    os.makedirs(rec_dir, exist_ok=True)
    with open(os.path.join(rec_dir, "spotcheck_models.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join("|".join(r) for r in rows) + "\n")
    print("SPOTCHECK-MODELS-LEDGER.md written; receipt: receipts/spotcheck_models.txt", flush=True)


if __name__ == "__main__":
    main()
