# ปรับใช้ codec ของ handoff: เทียบ 3 scheme บนน้ำหนักจริง
#   S0 fixed 1024-bit slot  (ของเดิม: A=64*B + คีย์ 123 + scratch 120)
#   S1 adaptive B ต่อก้อน (B=11 ถ้า exponent + คีย์ + scratch ลง, ไม่งั้น B=12)
#   S2 variable-length ตรงเป๊ะ (512 sign+mantissa + Huffman exp จริง + payload) + offset table
# ใช้: python adaptive_codec_probe.py ไฟล์.safetensors [pattern]   |   --synthetic
import sys, heapq, random, time, numpy as np
G = 64
CARD_BITS, LET_BITS, SCR_BITS = 12 * 4, 15 * 5, 15 * 8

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

def analyse(name, u16):
    n = (len(u16) // G) * G; u16 = u16[:n]; nbk = n // G
    e = ((u16 >> 7) & 0xFF).astype(np.int64)
    L = np.array(huff_len(np.bincount(e, minlength=256).tolist()), np.int64)
    eb = L[e.reshape(-1, G)].sum(1)                          # bit ของ exponent stream ต่อก้อน
    keys, scr = CARD_BITS + LET_BITS, SCR_BITS
    t0 = time.time()

    # S0: fixed slot 1024, keys+scratch อยู่ในช่อง
    raw = 1024
    s0 = []
    for B in (12, 11):
        A = G * B; R = 1024 - A
        fit = (eb <= A - G * 8) & (keys + scr <= R)
        mem = np.where(fit, 1024, raw + keys + scr)          # ก้อนล้น: ดิบ + spill
        s0.append((B, 100 * (~fit).mean(), mem.mean() / G, 100 * mem.mean() / (G * 16)))
    # S1: adaptive B ต่อก้อน (1 bit flag) - เลือก B เล็กสุดที่ลง พร้อม payload
    A11, A12 = G * 11, G * 12
    f11 = eb <= A11 - G * 8
    f12 = (eb <= A12 - G * 8) & ~f11
    spill = ~(f11 | f12)
    mem1 = np.where(f11, A11 + keys + scr + 1, np.where(f12, A12 + keys + scr + 1, raw + keys + scr + 1))
    # S2: variable-length ตรง + offset u32 ต่อก้อน
    def s2(payload, off=32, flag=1):
        mem = np.where(eb <= 256, 512 + eb + payload + off + flag, raw + payload + off + flag)
        return mem.mean() / G, 100 * mem.mean() / (G * 16)
    s2_none = s2(0); s2_keys = s2(keys); s2_both = s2(keys + scr)

    print(f"\n== {name}  n={n:,} ({nbk:,} ก้อน)  [{time.time()-t0:.1f}s]")
    print(f"   exponent stream: เฉลี่ย {eb.mean():.1f} bit/ก้อน (p50 {np.percentile(eb,50):.0f} p99 {np.percentile(eb,99):.0f} max {eb.max()}) | ช่อง E ที่ B=12: 256")
    print("   scheme                          | ล้น%   | bit/ค่า | memory% ของ bf16")
    for B, f, bpv, mp in s0:
        print(f"   S0 fixed slot B={B:2d} (คีย์+scratch)  | {f:6.2f} | {bpv:6.2f}  | {mp:6.1f}")
    print(f"   S1 adaptive B (คีย์+scratch)      | {100*spill.mean():6.2f} | {mem1.mean()/G:6.2f}  | {100*mem1.mean()/(G*16):6.1f}")
    for tag, (bpv, mp) in (("S2 var exp, ไม่มี payload", s2_none), ("S2 var exp + คีย์", s2_keys), ("S2 var exp + คีย์ + scratch", s2_both)):
        print(f"   {tag:34s} | {0:6.2f} | {bpv:6.2f}  | {mp:6.1f}")
    pad = (256 - eb)
    print(f"   ที่ว่างในช่อง E (B=12) ที่ใส่ scratch 120 bit ได้: {(pad >= scr).mean()*100:.2f}% ของก้อน | เฉลี่ยเหลือ {pad.mean():.1f} bit")
    print(f"   (เทียบขอบเขตล่างเชิงทฤษฎี: entropy 10.62 bit/ค่า = 66.4%)")
    return u16, L

def speed(u16, L):
    import codec_test as CT
    n = (len(u16) // G) * G; u16 = u16[:n]; nbk = n // G
    C = CT.Codec(u16, 12); rnd = random.Random(1); blocks = [u16[k * G:(k + 1) * G] for k in range(nbk)]
    payload = [(rnd.sample(range(1, 14), 12), rnd.sample(range(26), 15), [rnd.randrange(256) for _ in range(15)]) for _ in range(nbk)]
    t0 = time.perf_counter(); enc = [C.encode(b, (p[0], p[1]), p[2]) for b, p in zip(blocks, payload)]; t1 = time.perf_counter()
    dec = [C.decode(f, blk) for f, blk, sp in enc]; t2 = time.perf_counter()
    ok = sum(d == b.tolist() for d, b in zip(dec, blocks))
    print(f"   speed (Python): encode {n/(t1-t0)/1e3:.0f}k ค่า/s · decode {n/(t2-t1)/1e3:.0f}k ค่า/s · bit-exact {ok}/{nbk}")

if sys.argv[1:2] == ["--synthetic"]:
    rng = np.random.default_rng(0); n = 500_032
    g = rng.standard_normal(n).astype(np.float32) * 0.03
    sc = np.exp(rng.normal(0, 0.6, n // G)).repeat(G); h = (rng.standard_normal(n) * 0.03 * sc).astype(np.float32); h[::997] *= 30
    u, _ = analyse("synthetic gaussian", bf16_bits(g)); speed(u, None)
    u, _ = analyse("synthetic heavy-tail", bf16_bits(h)); speed(u, None)
else:
    from safetensors import safe_open
    path = sys.argv[1]; pat = sys.argv[2] if len(sys.argv) > 2 else "q_proj"
    with safe_open(path, "pt") as f:
        k = next(k for k in f.keys() if pat in k and k.endswith("weight"))
        t = f.get_tensor(k).float().flatten().numpy()[:500_000]
    u, L = analyse(k, bf16_bits(t)); speed(u, L)
