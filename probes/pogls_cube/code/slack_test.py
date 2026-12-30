# วัด 2 อย่างบนน้ำหนักจริง:  (1) ที่ว่างแบบ lossless ใน bf16 (เอนโทรปี exponent)  (2) nested precision: ตัด bit สูง int8 -> int4 -> int2
# ใช้:  pip install safetensors numpy torch   แล้วรัน  python slack_test.py model.safetensors
#       ทดสอบตัวคำนวณโดยไม่มีไฟล์:  python slack_test.py --synthetic
import sys, numpy as np

def H(x, bins):
    c = np.bincount(x, minlength=bins).astype(np.float64); p = c[c > 0] / c.sum()
    return float(-(p * np.log2(p)).sum())

def bf16_bits(w32):                       # float32 -> bf16 (ปัดเศษ) -> uint16
    u = w32.astype(np.float32).view(np.uint32)
    return (((u + 0x7FFF + ((u >> 16) & 1)) >> 16) & 0xFFFF).astype(np.uint16)

def slack(u16):
    sign = (u16 >> 15) & 1; exp = (u16 >> 7) & 0xFF; man = u16 & 0x7F
    hs, he, hm = H(sign.astype(np.int64), 2), H(exp.astype(np.int64), 256), H(man.astype(np.int64), 128)
    tot = hs + he + hm
    return hs, he, hm, tot, 100 * (1 - tot / 16)

def group_q(w, bits, g=64):               # สมมาตร, scale ต่อกลุ่ม 64 (absmax)
    n = (len(w) // g) * g; x = w[:n].reshape(-1, g)
    qmax = 2 ** (bits - 1) - 1
    s = np.abs(x).max(1, keepdims=True) / qmax + 1e-30
    q = np.clip(np.round(x / s), -qmax - 1, qmax)
    return x, q, s

def sqnr(x, y): return 10 * np.log10((x ** 2).sum() / ((x - y) ** 2).sum())

def nested(w):
    x, q8, s8 = group_q(w, 8)
    out = {"int8": sqnr(x, q8 * s8)}
    for b in (4, 2):
        sh = 8 - b
        qs = np.floor(q8 / 2 ** sh)                   # ตัดเหลือ bit สูง b bit (arith shift)
        out[f"int{b} sliced"] = sqnr(x, (qs * 2 ** sh + 2 ** (sh - 1)) * s8)   # ซ่อมกลางช่วง
        _, qd, sd = group_q(w, b)
        out[f"int{b} direct"] = sqnr(x, qd * sd)
    return out

def report(name, w32):
    u = bf16_bits(w32); hs, he, hm, tot, free = slack(u)
    nq = nested(w32)
    print(f"{name[:46]:46s} n={len(w32):>9,d} | H sign {hs:.2f} exp {he:.2f} man {hm:.2f} = {tot:.2f}/16 bit -> ที่ว่าง {free:4.1f}% | "
          f"dB int8 {nq['int8']:.1f}  int4 sliced {nq['int4 sliced']:.1f} / direct {nq['int4 direct']:.1f}  int2 sliced {nq['int2 sliced']:.1f} / direct {nq['int2 direct']:.1f}")

if sys.argv[1:] == ["--synthetic"]:
    rng = np.random.default_rng(0)
    report("synthetic gaussian std=0.03", rng.standard_normal(1_000_000).astype(np.float32) * 0.03)
    report("synthetic with outlier channels", (rng.standard_normal(1_000_000) * 0.03 * np.where(rng.random(1_000_000) < 0.01, 20, 1)).astype(np.float32))
else:
    import torch
    from safetensors import safe_open
    path = sys.argv[1]
    pats = ["embed_tokens", "layers.0.self_attn.q_proj", "layers.0.mlp.down_proj", "layers.14.self_attn.q_proj", "layers.14.mlp.down_proj", "layers.14.mlp.gate_proj", "layers.27.mlp.down_proj"]
    with safe_open(path, "pt") as f:
        keys = list(f.keys())
        for p in pats:
            k = next((k for k in keys if p in k and k.endswith("weight")), None)
            if k is None: print("ไม่พบ", p); continue
            t = f.get_tensor(k).float().flatten().numpy()
            if len(t) > 4_000_000: t = t[:4_000_000]
            report(k, t)
