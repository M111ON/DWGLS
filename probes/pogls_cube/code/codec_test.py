# Codec ก้อน 64 ค่า bf16 ขนาดสล็อตคงที่ 1024 bit:  [A: น้ำหนักบีบ 64*B bit][R: คีย์ 123 bit + scratch 15x8 bit + ว่าง]
# ก้อนที่บีบไม่ลง A -> flag=1: เก็บดิบ 1024 bit, คีย์+scratch ไปอยู่ใน spill
# ใช้:  python codec_test.py --synthetic   |   python codec_test.py ไฟล์.safetensors [pattern ชื่อ tensor]
import sys, heapq, random, time, numpy as np
G = 64
def bf16_bits(w):
    u = w.astype(np.float32).view(np.uint32); return (((u + 0x7FFF + ((u >> 16) & 1)) >> 16) & 0xFFFF).astype(np.uint16)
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

class Codec:
    def __init__(s, u16, B):
        s.B = B; s.Abits = G * B; s.Ebits = s.Abits - G * 8; s.Rbase = s.Abits
        s.Rbits = 1024 - s.Abits; assert s.Rbits >= 243
        e = ((u16 >> 7) & 0xFF).astype(np.int64)
        s.L = huff_len(np.bincount(e, minlength=256).tolist()); s.enc, s.dec = canon(s.L)
    def encode(s, blk, keys, scr):                      # blk: 64 x uint16 -> (flag, int1024, spill)
        sm = 0; es = 0; nb = 0
        for i, v in enumerate(blk.tolist()):
            sm |= (((v >> 15) << 7) | (v & 0x7F)) << (8 * i)
            c, l = s.enc[(v >> 7) & 0xFF]; es = (es << l) | c; nb += l
        if nb > s.Ebits:                                 # ล้น -> ดิบ
            raw = 0
            for i, v in enumerate(blk.tolist()): raw |= v << (16 * i)
            return 1, raw, (keys, list(scr))
        A = sm | ((es << (s.Ebits - nb)) << (G * 8))
        R = 0
        cards, lets = keys
        for i, c in enumerate(cards): R |= c << (4 * i)
        for i, l in enumerate(lets): R |= l << (48 + 5 * i)
        for i, x in enumerate(scr): R |= x << (123 + 8 * i)
        return 0, A | (R << s.Rbase), None
    def decode(s, flag, blk):                            # อ่านเฉพาะ A เมื่อบีบ
        if flag: return [(blk >> (16 * i)) & 0xFFFF for i in range(G)]
        A = blk & ((1 << s.Abits) - 1); sm = A & ((1 << 512) - 1); E = A >> 512
        out = []; pos = s.Ebits - 1
        for i in range(G):
            cur = 0; l = 0
            while True:
                cur = (cur << 1) | ((E >> pos) & 1); pos -= 1; l += 1
                if (l, cur) in s.dec: break
            b = (sm >> (8 * i)) & 0xFF; out.append(((b >> 7) << 15) | (s.dec[(l, cur)] << 7) | (b & 0x7F))
        return out
    def keys(s, flag, blk, spill):
        if flag: return spill[0]
        R = blk >> s.Rbase
        return ([(R >> (4 * i)) & 0xF for i in range(12)], [(R >> (48 + 5 * i)) & 0x1F for i in range(15)])
    def scratch(s, flag, blk, spill):
        if flag: return list(spill[1])
        R = blk >> s.Rbase; return [(R >> (123 + 8 * i)) & 0xFF for i in range(15)]
    def set_scratch(s, flag, blk, spill, i, v):
        if flag: spill[1][i] = v; return blk
        off = s.Rbase + 123 + 8 * i; return (blk & ~(0xFF << off)) | (v << off)

def run(name, u16, B):
    t0 = time.time(); n = (len(u16) // G) * G; u16 = u16[:n]; C = Codec(u16, B); nbk = n // G
    rnd = random.Random(1); store = []
    for k in range(nbk):
        cards = rnd.sample(range(1, 14), 12); lets = rnd.sample(range(26), 15); scr = [rnd.randrange(256) for _ in range(15)]
        store.append((C.encode(u16[k * G:(k + 1) * G], (cards, lets), scr), (cards, lets), scr))
    ov = sum(1 for (f, _, _), _, _ in store if f)
    order = list(range(nbk)); rnd.shuffle(order)             # สุ่มลำดับอ่าน = random access
    w_ok = k_ok = s_ok = sp_ok = 0
    for k in order:
        (f, blk, sp), keys, scr = store[k]
        w_ok += C.decode(f, blk) == u16[k * G:(k + 1) * G].tolist()
        kk = C.keys(f, blk, sp); k_ok += (kk == keys)
        sp_ok += ((set(range(1, 14)) - set(kk[0])) and len(set(range(1, 14)) - set(kk[0])) == 1)
        s_ok += C.scratch(f, blk, sp) == scr
    # เขียน scratch ใหม่ทุกช่องทุกก้อน แล้วตรวจน้ำหนักเดิมและ scratch ใหม่
    w2 = s2 = 0
    for k in range(nbk):
        (f, blk, sp), _, _ = store[k]; new = [rnd.randrange(256) for _ in range(15)]
        for i, v in enumerate(new): blk = C.set_scratch(f, blk, sp, i, v)
        w2 += C.decode(f, blk) == u16[k * G:(k + 1) * G].tolist(); s2 += C.scratch(f, blk, sp) == new
    mem = (nbk * 1024 + ov * 256 + nbk + 256 * 8) / (n * 16); base = (1024 + 243) / 1024
    print(f"\n== {name}  B={B} bit/ค่า  n={n:,} ({nbk:,} ก้อน)  [{time.time()-t0:.1f}s]")
    print(f"   ก้อนล้น (flag=1): {ov} ({100*ov/nbk:.2f}%)")
    print(f"   อ่านแบบสุ่มลำดับ: น้ำหนัก bit-exact {w_ok}/{nbk} | คีย์ {k_ok}/{nbk} | การ์ดที่เหลือ derive ได้ {sp_ok}/{nbk} | scratch {s_ok}/{nbk}")
    print(f"   เขียน scratch ใหม่ทุกก้อน: น้ำหนักยัง bit-exact {w2}/{nbk} | scratch ใหม่อ่านกลับถูก {s2}/{nbk}")
    print(f"   memory: codec+คีย์+scratch = {100*mem:.1f}% ของ bf16 ดิบ  (เทียบ bf16 ดิบ + คีย์/scratch แยก = {100*base:.1f}%)")

def odd_patterns(u16, rate, rng):                         # ฝัง bit pattern แปลกๆ: NaN, inf, subnormal, -0
    u = u16.copy(); idx = rng.choice(len(u), int(len(u) * rate), replace=False)
    pats = np.array([0x7FC0, 0x7F80, 0xFF80, 0x0001, 0x8000, 0x007F, 0xFFFF, 0x7F81], np.uint16)
    u[idx] = rng.choice(pats, len(idx)); return u

if sys.argv[1:2] == ["--synthetic"]:
    rng = np.random.default_rng(0); n = 500_032
    g = rng.standard_normal(n).astype(np.float32) * 0.03
    sc = np.exp(rng.normal(0, 0.6, n // G)).repeat(G); h = (rng.standard_normal(n) * 0.03 * sc).astype(np.float32); h[::997] *= 30
    for B in (12, 11):
        run("gaussian", bf16_bits(g), B)
        run("heavy-tail + odd patterns", odd_patterns(bf16_bits(h), 2e-4, rng), B)
else:
    import torch
    from safetensors import safe_open
    pat = sys.argv[3] if len(sys.argv) > 3 else "q_proj"
    with safe_open(sys.argv[1], "pt") as f:
        k = next(k for k in f.keys() if pat in k and k.endswith("weight")); t = f.get_tensor(k).float().flatten().numpy()[:500_000]
    for B in (12, 11): run(k, bf16_bits(t), B)
