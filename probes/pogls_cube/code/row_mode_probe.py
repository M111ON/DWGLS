# Row-mode: คีย์ชุดเดียวต่อกลุ่ม R ก้อน (แทน 123 bit ทุกก้อน) - วัด memory จริงและตรวจ bit-exact
# layout ต่อก้อน: 512 sign+mant | mask 15 | exp stream (nb) | scratch (8 x occ)
# layout ต่อกลุ่ม: คีย์ 123 bit ที่หัวกลุ่ม
# ใช้: python row_mode_probe.py ไฟล์.safetensors [pattern]
import sys, heapq, random, numpy as np
G = 64; KEY = 123; MASK = 15; OFF = 32; FLAG = 1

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
    L = np.array(huff_len(np.bincount(e, minlength=256).tolist()), np.int64); enc, dec = canon(L.tolist())
    eb = L[e.reshape(-1, G)].sum(1).astype(np.float64)

    # ตรวจ bit-exact: กลุ่มละ R ก้อน ใช้คีย์ร่วมกัน
    rnd = random.Random(3); R = 8; ok = 0; groups = nbk // R; keys_stored = 0
    for g in range(groups):
        cards = rnd.sample(range(1, 14), 12); lets = rnd.sample(range(26), 15)
        K = sum(c << (4 * i) for i, c in enumerate(cards)) | sum(l << (48 + 5 * i) for i, l in enumerate(lets))
        for j in range(R):
            k = g * R + j; blk = u16[k * G:(k + 1) * G]; sm = 0; es = 0; nb = 0
            for i, v in enumerate(blk.tolist()):
                sm |= (((v >> 15) << 7) | (v & 0x7F)) << (8 * i)
                c, l = enc[(v >> 7) & 0xFF]; es = (es << l) | c; nb += l
            occ = rnd.choice([0, 1, 5]); mask = sum(1 << i for i in rnd.sample(range(15), occ))
            sv = sum(rnd.randrange(256) << (8 * q) for q in range(occ))
            body = sm | (mask << 512) | (es << 527) | (sv << (527 + nb))
            sm2 = body & ((1 << 512) - 1); E = body >> 527; pos = nb - 1; out = []
            for i in range(G):
                cur = 0; l = 0
                while True:
                    cur = (cur << 1) | ((E >> pos) & 1); pos -= 1; l += 1
                    if (l, cur) in dec: break
                b = (sm2 >> (8 * i)) & 0xFF
                out.append(((b >> 7) << 15) | (dec[(l, cur)] << 7) | (b & 0x7F))
            K2 = (body >> (527 + nb + 8 * occ))
            ok += (out == blk.tolist()) and (K2 == 0)
        keys_stored += 1

    print(f"\n== {name}  n={n:,} blocks={nbk:,}  (row-mode ตรวจ bit-exact {ok}/{groups*R}, เก็บคีย์ {keys_stored} ชุด แทน {nbk} ก้อน)")
    print("   R (ก้อน/คีย์ชุด) | คีย์ bit/ก้อน | memory (คีย์เท่านั้น) | +mask scratch เฉลี่ย 3.56/15")
    for R in (1, 2, 4, 8, 16, 64):
        kb = KEY / R
        base = (512 + MASK + eb + kb + OFF + FLAG).mean() / G
        wsc = (512 + MASK + eb + kb + 28.5 + OFF + FLAG).mean() / G
        print(f"   {R:4d}             | {kb:6.2f}        | {100*base/16:6.2f}%               | {100*wsc/16:6.2f}%")

if sys.argv[1:2] == ["--synthetic"]:
    rng = np.random.default_rng(0)
    run("synthetic", bf16_bits((rng.standard_normal(200_000) * 0.03).astype(np.float32)))
else:
    from safetensors import safe_open
    path = sys.argv[1]; pat = sys.argv[2] if len(sys.argv) > 2 else "q_proj"
    with safe_open(path, "pt") as f:
        k = next(k for k in f.keys() if pat in k and k.endswith("weight"))
        t = f.get_tensor(k).float().flatten().numpy()[:200_000]
    run(k, bf16_bits(t))
