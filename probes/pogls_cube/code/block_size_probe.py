# ขนาดก้อน G มีผลต่อ memory แค่ไหน: G = 16, 32, 64, 128, 256, 512
# (โครง cube บังคับ G=64 ช่อง/ก้อน - วัดว่าถ้าเลือกขนาดอื่นจะได้/เสียเท่าไร)
# ใช้: python block_size_probe.py ไฟล์.safetensors [pattern]
import sys, heapq, numpy as np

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

KEY, MASK, OFF, FLAG = 123, 15, 32, 1   # metadata ต่อก้อน (คีย์+mask+offset+flag)

def run(name, u16):
    e = ((u16 >> 7) & 0xFF).astype(np.int64)
    L = np.array(huff_len(np.bincount(e, minlength=256).tolist()), np.int64)
    print(f"\n== {name}  n={len(u16):,}")
    print("   G   | ค่า/ก้อน exp เฉลี่ย | memory (ไม่มี metadata) | +คีย์+mask+offset")
    for G in (16, 32, 64, 128, 256, 512):
        n = (len(u16) // G) * G
        eb = L[e[:n].reshape(-1, G)].sum(1).astype(np.float64)
        per_val = (512 * G / 64 + eb) / G                      # 512 sign+mant ต่อ 64 ค่า
        meta = (KEY + MASK + OFF + FLAG) / G
        print(f"   {G:4d} | {eb.mean()/G:6.3f}          | {100*per_val.mean()/16:6.2f}%                | {100*(per_val.mean()+meta)/16:6.2f}%")

if sys.argv[1:2] == ["--synthetic"]:
    rng = np.random.default_rng(0)
    run("synthetic", bf16_bits((rng.standard_normal(500_000) * 0.03).astype(np.float32)))
else:
    from safetensors import safe_open
    path = sys.argv[1]; pat = sys.argv[2] if len(sys.argv) > 2 else "q_proj"
    with safe_open(path, "pt") as f:
        k = next(k for k in f.keys() if pat in k and k.endswith("weight"))
        t = f.get_tensor(k).float().flatten().numpy()[:500_000]
    run(k, bf16_bits(t))
