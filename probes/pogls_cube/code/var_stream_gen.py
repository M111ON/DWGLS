# สร้าง stream สำหรับ C decoder: S2 block = 512 sign+mantissa | Huffman exp จริง | คีย์ 123 | scratch 120
# ไฟล์ออก: stream.bin (header + offset ตารางเป็น byte offset + ข้อมูล) และ raw.bin (u16 เดิมไว้ตรวจ)
# ใช้: python var_stream_gen.py ไฟล์.safetensors [pattern] [n_values]
import sys, heapq, random, struct, numpy as np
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

path = sys.argv[1]; pat = sys.argv[2] if len(sys.argv) > 2 else "q_proj"; nv = int(sys.argv[3]) if len(sys.argv) > 3 else 500_000
from safetensors import safe_open
with safe_open(path, "pt") as f:
    k = next(k for k in f.keys() if pat in k and k.endswith("weight"))
    u16 = bf16_bits(f.get_tensor(k).float().flatten().numpy()[:nv])
n = (len(u16) // G) * G; u16 = u16[:n]; nbk = n // G
e = ((u16 >> 7) & 0xFF).astype(np.int64)
L = huff_len(np.bincount(e, minlength=256).tolist()); enc, dec = canon(L)

rnd = random.Random(1); acc = 0; accbits = 0; out = bytearray(); bitpos = 0; offs = [0]; nscr = 0
RG = 8                                        # row-mode: 1 คีย์ชุดต่อ 8 ก้อน
groups = []
for k in range(nbk):
    if k % RG == 0: groups.append((rnd.sample(range(1, 14), 12), rnd.sample(range(26), 15)))
    blk = u16[k * G:(k + 1) * G]; sm = 0; es = 0; nb = 0
    for i, v in enumerate(blk.tolist()):
        sm |= (((v >> 15) << 7) | (v & 0x7F)) << (8 * i)
        c, l = enc[(v >> 7) & 0xFF]; es = (es << l) | c; nb += l
    occ = rnd.choice([0, 0, 0, 1, 5, 15]); slots = rnd.sample(range(15), occ)
    mask = sum(1 << i for i in slots)
    S = sum(rnd.randrange(256) << (8 * j) for j in range(occ))
    body = sm | (mask << 512) | (es << (512 + 15)) | (S << (512 + 15 + nb))
    ln = 512 + 15 + nb + 8 * occ
    nscr += occ
    acc |= body << accbits; accbits += ln; bitpos += ln; offs.append(bitpos)
    while accbits >= 8: out.append(acc & 0xFF); acc >>= 8; accbits -= 8
if accbits: out.append(acc & 0xFF)
stream = bytes(out)
with open("stream.bin", "wb") as f:
    f.write(b"VC01"); f.write(struct.pack("<II", nbk, n)); f.write(bytes(L))
    f.write(struct.pack("<I", len(groups)))
    for cards, lets in groups:                 # คีย์ 123 bit ต่อกลุ่ม: k0 = cards 48 + letter 3 ตัว | k1 = letter 12 ตัว
        f.write(struct.pack("<QQ", sum(c << (4 * i) for i, c in enumerate(cards)) | sum(lets[i] << (48 + 5 * i) for i in range(3)),
                            sum(lets[3 + i] << (5 * i) for i in range(12))))
    f.write(struct.pack(f"<{nbk+1}I", *offs)); f.write(stream)
u16.tofile("raw.bin")
ktab = len(groups) * 16
print(f"tensor {k}  n={n:,}  blocks={nbk:,}  stream={len(stream):,} bytes  ({(len(stream)+4*(nbk+1)+nbk+ktab)/(n*2)*100:.2f}% ของ bf16 + offset+flag+keytable)")
print(f"exp bits/block avg = {sum(o2-o1 for o1,o2 in zip(offs,offs[1:]))/nbk - 527 - 8*nscr/nbk:.1f} | scratch slots เฉลี่ย {nscr/nbk:.2f}/15 | คีย์ {len(groups)} ชุด")
