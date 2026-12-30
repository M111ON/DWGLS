# v2: (1) ที่ว่าง lossless  (2) nested precision เทียบแฟร์  (3) ก้อน 64 ค่า งบ bit คงที่ + spill: ล้นกี่ %, ที่ว่างเหลือเท่าไหร่
# ใช้:  python slack_test2.py model.safetensors [ไฟล์อื่น.safetensors ...]   |   ทดสอบตัวคำนวณ: python slack_test2.py --synthetic
import sys, heapq, numpy as np
G = 64

def H(x, bins):
    c = np.bincount(x, minlength=bins).astype(np.float64); p = c[c > 0] / c.sum()
    return float(-(p * np.log2(p)).sum())

def bf16_bits(w32):
    u = w32.astype(np.float32).view(np.uint32)
    return (((u + 0x7FFF + ((u >> 16) & 1)) >> 16) & 0xFFFF).astype(np.uint16)

def huff_len(counts):                       # ความยาว Huffman ต่อ symbol (เฉพาะที่เจอ)
    h = [(c, i, (i,)) for i, c in enumerate(counts) if c > 0]; heapq.heapify(h)
    L = np.zeros(len(counts), np.int64)
    if len(h) == 1: L[h[0][2][0]] = 1; return L
    n = len(counts)
    while len(h) > 1:
        a = heapq.heappop(h); b = heapq.heappop(h)
        for s in a[2] + b[2]: L[s] += 1
        heapq.heappush(h, (a[0] + b[0], n, a[2] + b[2])); n += 1
    return L

def entropy_part(u):
    s, e, m = (u >> 15) & 1, (u >> 7) & 0xFF, u & 0x7F
    t = H(s.astype(np.int64), 2) + H(e.astype(np.int64), 256) + H(m.astype(np.int64), 128)
    return t, 100 * (1 - t / 16)

def block_budget(u):
    e = ((u >> 7) & 0xFF).astype(np.int64)
    L = huff_len(np.bincount(e, minlength=256))
    n = (len(u) // G) * G; eb = e[:n].reshape(-1, G)
    bits = (8 * G + L[eb].sum(1)).astype(np.float64) / G          # bit ต่อค่า ในแต่ละก้อน (sign1+man7+huffman exp)
    avg_huff = (L[e] .mean()) + 8
    out = []
    for B in (10.5, 11, 11.5, 12, 12.5, 13, 14):
        f = float((bits > B).mean())
        eff = B * (1 - f) + 16 * f                                 # ก้อนล้นเก็บดิบ 16 bit ใน spill (ไม่นับ pointer)
        out.append((B, 100 * f, eff, 100 * (16 - eff) / 16, 64 * (16 - B)))
    return bits, avg_huff, out

def sqnr(x, y): return 10 * np.log10((x ** 2).sum() / ((x - y) ** 2).sum())

def gq(w, bits, scale_div):
    n = (len(w) // G) * G; x = w[:n].reshape(-1, G)
    s = np.abs(x).max(1, keepdims=True) / scale_div + 1e-30
    lo, hi = -2 ** (bits - 1), 2 ** (bits - 1) - 1
    return x, np.clip(np.round(x / s), lo, hi), s

def nested(w):
    x, q8, s8 = gq(w, 8, 127); r = {"int8": sqnr(x, q8 * s8)}
    for b in (4, 2):
        sh = 8 - b
        r[f"int{b} direct(classic qmax)"] = sqnr(x, (lambda q, s: q * s)(*gq(w, b, 2 ** (b - 1) - 1)[1:]))
        r[f"int{b} direct(full 2^b levels)"] = sqnr(x, (lambda q, s: q * s)(*gq(w, b, 2 ** (b - 1))[1:]))
        r[f"int{b} slice floor+mid"] = sqnr(x, (np.floor(q8 / 2 ** sh) * 2 ** sh + 2 ** (sh - 1)) * s8)
        r[f"int{b} slice round"] = sqnr(x, np.clip(np.round(q8 / 2 ** sh), -2 ** (b - 1), 2 ** (b - 1) - 1) * 2 ** sh * s8)
    return r

def report(name, w):
    u = bf16_bits(w); t, free = entropy_part(u)
    print(f"\n== {name}  n={len(w):,}")
    print(f"  entropy {t:.2f}/16 bit -> ที่ว่างทางทฤษฎี {free:.1f}%")
    bits, ah, rows = block_budget(u)
    print(f"  Huffman exp (ตารางเดียวต่อ tensor): เฉลี่ย {ah:.2f} bit/ค่า | ก้อน 64: p50 {np.percentile(bits,50):.2f} p99 {np.percentile(bits,99):.2f} p99.9 {np.percentile(bits,99.9):.2f} max {bits.max():.2f}")
    print("  งบ B bit/ค่า | ก้อนล้น% | memory จริง(bit/ค่า, ล้น=ดิบ16) | ประหยัดสุทธิ% | ที่ว่างต่อก้อนที่ไม่ล้น (bit)")
    for B, f, eff, sav, room in rows: print(f"   {B:5.1f}        | {f:7.3f}  | {eff:6.2f}                          | {sav:5.1f}         | {room:6.0f}")
    nq = nested(w)
    print("  nested SQNR dB: " + " | ".join(f"{k} {v:.1f}" for k, v in nq.items()))

if sys.argv[1:] == ["--synthetic"]:
    rng = np.random.default_rng(0)
    report("synthetic gaussian 0.03", rng.standard_normal(1_000_000).astype(np.float32) * 0.03)
    w = (rng.standard_normal(1_000_000) * 0.03).astype(np.float32); w[::997] *= 30
    report("synthetic + sparse outliers", w)
else:
    import torch
    from safetensors import safe_open
    pats = ["embed_tokens", "layers.0.self_attn.q_proj", "layers.0.mlp.down_proj", "layers.14.self_attn.q_proj", "layers.14.mlp.down_proj", "layers.14.mlp.gate_proj", "layers.27.mlp.down_proj"]
    for path in sys.argv[1:]:
        with safe_open(path, "pt") as f:
            keys = list(f.keys()); sel = [k for p in pats for k in keys if p in k and k.endswith("weight")][:12] or [k for k in keys if k.endswith("weight")][:4]
            for k in dict.fromkeys(sel):
                t = f.get_tensor(k).float().flatten().numpy()
                report(f"{path.split(chr(92))[-1].split('/')[-1]}:{k}", t[:4_000_000])
