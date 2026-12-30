# scratch แบบ on-demand: occupancy mask 15 bit + ค่าเฉพาะช่องที่ใช้ (8 bit/ช่อง)
# วัด memory จริงบนน้ำหนักจริงที่อัตราการใช้ scratch ต่างๆ และตรวจ bit-exact
# ใช้: python ondemand_scratch_probe.py ไฟล์.safetensors [pattern]
import sys, heapq, random, numpy as np
G = 64; KEY = 12 * 4 + 15 * 5; MASK = 15; OFF = 32; FLAG = 1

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

def canon(L):
    order = sorted((l, s) for s, l in enumerate(L) if l > 0); enc, dec = {}, {}; code = 0; prev = order[0][0]
    for l, s in order:
        code <<= (l - prev); prev = l; enc[s] = (code, l); dec[(l, code)] = s; code += 1
    return enc, dec

def run(name, u16):
    n = (len(u16) // G) * G; u16 = u16[:n]; nbk = n // G
    e = ((u16 >> 7) & 0xFF).astype(np.int64)
    L = np.array(huff_len(np.bincount(e, minlength=256).tolist()), np.int64)
    enc, dec = canon(L.tolist())
    eb = L[e.reshape(-1, G)].sum(1).astype(np.float64)

    # ตรวจ bit-exact: mask + ค่าเฉพาะช่องที่ใช้
    rnd = random.Random(2); base = 512 + MASK
    ok = 0
    for k in range(nbk):
        blk = u16[k * G:(k + 1) * G]; occ = rnd.sample(range(15), rnd.choice([0, 1, 5, 15]))
        vals = {i: rnd.randrange(256) for i in occ}
        mask = sum(1 << i for i in occ); es = 0; nb = 0; sm = 0
        for i, v in enumerate(blk.tolist()):
            sm |= (((v >> 15) << 7) | (v & 0x7F)) << (8 * i)
            c, l = enc[(v >> 7) & 0xFF]; es = (es << l) | c; nb += l
        sv = 0
        for j, i in enumerate(sorted(vals)): sv |= vals[i] << (8 * j)
        body = sm | (mask << 512) | (es << base) | (sv << (base + nb + KEY))
        ln = base + nb + KEY + 8 * len(occ)
        # decode
        sm2 = body & ((1 << 512) - 1); E = body >> base
        pos = nb - 1; out = []
        for i in range(G):
            cur = 0; l = 0
            while True:
                cur = (cur << 1) | ((E >> pos) & 1); pos -= 1; l += 1
                if (l, cur) in dec: break
            b = (sm2 >> (8 * i)) & 0xFF
            out.append(((b >> 7) << 15) | (dec[(l, cur)] << 7) | (b & 0x7F))
        m2 = (body >> 512) & 0x7FFF
        sv2 = body >> (base + nb + KEY)
        vals2 = {i: (sv2 >> (8 * j)) & 0xFF for j, i in enumerate(i for i in range(15) if (m2 >> i) & 1)}
        ok += (out == blk.tolist()) and (vals2 == vals)

    print(f"\n== {name}  n={n:,} blocks={nbk:,}  (ตรวจ mask-scratch bit-exact {ok}/{nbk})")
    print("   occupancy | mask scratch (bit) | memory +keys  | memory คีย์อย่างเดียว")
    fixed = (512 + eb + KEY + 15 * 8 + OFF + FLAG).mean() / G
    for p in (0.0, 0.1, 0.25, 0.5, 1.0):
        m = (512 + MASK + eb + KEY + 120 * p + OFF + FLAG).mean() / G
        m0 = (512 + MASK + eb + OFF + FLAG).mean() / G
        print(f"   {p*100:5.0f}%     | {MASK + 120*p:5.1f}           | {100*m/16:6.1f}%        | {100*m0/16:6.1f}%")
    print(f"   (fixed scratch 120 bit ทุกก้อน = {100*fixed/16:.1f}% - on-demand ชนะเสมอเว้นแต่ใช้ครบทุกช่อง)")

if sys.argv[1:2] == ["--synthetic"]:
    rng = np.random.default_rng(0); n = 200_000
    run("synthetic", bf16_bits((rng.standard_normal(n) * 0.03).astype(np.float32)))
else:
    from safetensors import safe_open
    path = sys.argv[1]; pat = sys.argv[2] if len(sys.argv) > 2 else "q_proj"
    with safe_open(path, "pt") as f:
        k = next(k for k in f.keys() if pat in k and k.endswith("weight"))
        t = f.get_tensor(k).float().flatten().numpy()[:200_000]
    run(k, bf16_bits(t))
