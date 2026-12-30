# สรุปหลาย tensor: entropy/slack, memory ของ S0 (fixed slot) vs S2 (variable exact)
# ใช้: python multi_tensor_summary.py ไฟล์.safetensors [pattern1 pattern2 ...]
import sys, heapq, numpy as np
G = 64
KEY, SCR = 12 * 4 + 15 * 5, 15 * 8

def bf16_bits(w):
    u = w.astype(np.float32).view(np.uint32)
    return (((u + 0x7FFF + ((u >> 16) & 1)) >> 16) & 0xFFFF).astype(np.uint16)

def huff_len(counts):
    h = [(c, i, (i,)) for i, c in enumerate(counts) if c > 0]; heapq.heapify(h); L = [0] * len(counts)
    if len(h) == 1: L[h[0][2][0]] = 1; return L
    n = len(counts)
    while len(h) > 1:
        a = heapq.heappop(h); b = heapq.heappop(h)
        for s in a[2] + b[2]: L[s] += 1
        heapq.heappush(h, (a[0] + b[0], n, a[2] + b[2])); n += 1
    return L

def H(x, bins):
    c = np.bincount(x, minlength=bins).astype(np.float64); p = c[c > 0] / c.sum()
    return float(-(p * np.log2(p)).sum())

def row(name, u16):
    n = (len(u16) // G) * G; u16 = u16[:n]
    e = ((u16 >> 7) & 0xFF).astype(np.int64)
    L = np.array(huff_len(np.bincount(e, minlength=256).tolist()), np.int64)
    eb = L[e.reshape(-1, G)].sum(1).astype(np.float64)
    ent = H((u16 >> 15).astype(np.int64), 2) + H(e, 256) + H((u16 & 0x7F).astype(np.int64), 128)
    s0 = np.where((eb <= 256) & (KEY + SCR <= 256), 1024, 1024 + KEY + SCR).mean() / G
    s2n = (512 + eb + 33).mean() / G; s2k = (512 + eb + KEY + 33).mean() / G; s2b = (512 + eb + KEY + SCR + 33).mean() / G
    print(f"{name[:44]:44s} ent {ent:5.2f}/16 | S0 {100*s0/16:5.1f}% | S2 none {100*s2n/16:5.1f}% +key {100*s2k/16:5.1f}% +key+scr {100*s2b/16:5.1f}%")

if sys.argv[1:2] == ["--synthetic"]:
    rng = np.random.default_rng(0); n = 500_032
    row("synthetic gaussian", bf16_bits((rng.standard_normal(n) * 0.03).astype(np.float32)))
else:
    from safetensors import safe_open
    path = sys.argv[1]; pats = sys.argv[2:] or ["q_proj"]
    with safe_open(path, "pt") as f:
        for p in pats:
            k = next((k for k in f.keys() if p in k and k.endswith("weight")), None)
            if k is None: print("ไม่พบ", p); continue
            row(k, bf16_bits(f.get_tensor(k).float().flatten().numpy()))
