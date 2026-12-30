# S2 codec: variable-length block (512 sign+mantissa | Huffman exp จริง | คีย์ 123 | scratch 120) + offset u32/ก้อน
# ตรวจ bit-exact บนน้ำหนักจริง: encode -> decode สุ่มลำดับ -> เขียน scratch ใหม่ -> decode ซ้ำ
# ใช้: python var_codec_verify.py ไฟล์.safetensors [pattern]   |   --synthetic
import sys, heapq, random, time, numpy as np
G = 64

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

class VarCodec:
    def __init__(s, u16):
        e = ((u16 >> 7) & 0xFF).astype(np.int64)
        s.L = huff_len(np.bincount(e, minlength=256).tolist()); s.enc, s.dec = canon(s.L)
    def pack_keys(s, cards, lets):
        r = 0
        for i, c in enumerate(cards): r |= c << (4 * i)
        for i, l in enumerate(lets): r |= l << (48 + 5 * i)
        return r
    def pack_scr(s, scr):
        r = 0
        for i, x in enumerate(scr): r |= x << (8 * i)
        return r
    def encode(s, blk, keys, scr):
        sm = 0; es = 0; nb = 0
        for i, v in enumerate(blk.tolist()):
            sm |= (((v >> 15) << 7) | (v & 0x7F)) << (8 * i)
            c, l = s.enc[(v >> 7) & 0xFF]; es = (es << l) | c; nb += l
        body = sm | (es << 512) | (s.pack_keys(*keys) << (512 + nb)) | (s.pack_scr(scr) << (512 + nb + 123))
        return body, 512 + nb + 123 + 120
    def decode(s, body, ln):
        nb = ln - 512 - 123 - 120                 # ความยาว exp stream รู้จาก offset table
        sm = body & ((1 << 512) - 1); E = body >> 512
        pos = nb - 1; out = []
        for i in range(G):
            cur = 0; l = 0
            while True:
                cur = (cur << 1) | ((E >> pos) & 1); pos -= 1; l += 1
                if (l, cur) in s.dec: break
            b = (sm >> (8 * i)) & 0xFF
            out.append(((b >> 7) << 15) | (s.dec[(l, cur)] << 7) | (b & 0x7F))
        return out
    def keys(s, body, ln):
        R = body >> (512 + ln - 512 - 243)
        return [(R >> (4 * i)) & 0xF for i in range(12)], [(R >> (48 + 5 * i)) & 0x1F for i in range(15)]
    def scratch(s, body, ln):
        R = body >> (512 + ln - 512 - 243 + 123)
        return [(R >> (8 * i)) & 0xFF for i in range(15)]
    def set_scratch(s, body, ln, i, v):
        off = 512 + ln - 512 - 243 + 123 + 8 * i
        return (body & ~(0xFF << off)) | (v << off)

def run(name, u16):
    t0 = time.time(); n = (len(u16) // G) * G; u16 = u16[:n]; nbk = n // G; C = VarCodec(u16)
    rnd = random.Random(1); store = []
    for k in range(nbk):
        cards = rnd.sample(range(1, 14), 12); lets = rnd.sample(range(26), 15); scr = [rnd.randrange(256) for _ in range(15)]
        body, ln = C.encode(u16[k * G:(k + 1) * G], (cards, lets), scr)
        store.append((body, ln, (cards, lets), scr))
    order = list(range(nbk)); rnd.shuffle(order)
    w_ok = k_ok = s_ok = 0
    for k in order:
        body, ln, keys, scr = store[k]
        w_ok += C.decode(body, ln) == u16[k * G:(k + 1) * G].tolist()
        k_ok += C.keys(body, ln) == keys
        s_ok += C.scratch(body, ln) == scr
    w2 = s2 = 0
    for k in range(nbk):
        body, ln, _, _ = store[k]; new = [rnd.randrange(256) for _ in range(15)]
        for i, v in enumerate(new): body = C.set_scratch(body, ln, i, v)
        w2 += C.decode(body, ln) == u16[k * G:(k + 1) * G].tolist(); s2 += C.scratch(body, ln) == new
    tot = sum(ln for _, ln, _, _ in store) + 32 * nbk + nbk
    print(f"\n== {name}  n={n:,} ({nbk:,} ก้อน) [{time.time()-t0:.1f}s]")
    print(f"   decode สุ่มลำดับ: น้ำหนัก {w_ok}/{nbk} | คีย์ {k_ok}/{nbk} | scratch {s_ok}/{nbk}")
    print(f"   เขียน scratch ใหม่: น้ำหนัก {w2}/{nbk} | scratch ใหม่ {s2}/{nbk}")
    print(f"   memory จริง (block+offset+flag) = {tot/(n*16)*100:.2f}% ของ bf16  |  เฉลี่ย {tot/n:.2f} bit/ค่า")

if sys.argv[1:2] == ["--synthetic"]:
    rng = np.random.default_rng(0); n = 200_000
    sc = np.exp(rng.normal(0, 0.6, n // G)).repeat(G)
    run("synthetic heavy-tail", bf16_bits((rng.standard_normal(n) * 0.03 * sc).astype(np.float32)))
else:
    from safetensors import safe_open
    path = sys.argv[1]; pat = sys.argv[2] if len(sys.argv) > 2 else "q_proj"
    with safe_open(path, "pt") as f:
        k = next(k for k in f.keys() if pat in k and k.endswith("weight"))
        t = f.get_tensor(k).float().flatten().numpy()[:200_000]
    run(k, bf16_bits(t))
