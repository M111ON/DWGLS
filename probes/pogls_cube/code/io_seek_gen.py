# สร้างไฟล์ stream ขนาดใหญ่จริงบนดิสก์ สำหรับวัด I/O seek
# header: magic | nb u32 | n u32 | L[256] | offsets[nb+1] u32 | stream (bit-packed)
# ใช้: python io_seek_gen.py ไฟล์.safetensors [จำนวนค่าสูงสุด]
import sys, heapq, struct, numpy as np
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
    order = sorted((l, s) for s, l in enumerate(L) if l > 0); enc = {}; code = 0; prev = order[0][0]
    for l, s in order:
        code <<= (l - prev); prev = l; enc[s] = (code, l); code += 1
    return enc

path = sys.argv[1]; cap = int(sys.argv[2]) if len(sys.argv) > 2 else 32_000_000
from safetensors import safe_open
chunks = []
with safe_open(path, "pt") as f:
    for k in f.keys():
        if not k.endswith("weight"): continue
        t = f.get_tensor(k).float().flatten().numpy()
        chunks.append(t)
        if sum(len(c) for c in chunks) >= cap: break
u16 = bf16_bits(np.concatenate(chunks)[:cap])
n = (len(u16) // G) * G; u16 = u16[:n]; nbk = n // G
e = ((u16 >> 7) & 0xFF).astype(np.int64)
L = huff_len(np.bincount(e, minlength=256).tolist()); enc = canon(L)

acc = 0; accbits = 0; out = bytearray(); bitpos = 0; offs = [0]
for k in range(nbk):
    blk = u16[k * G:(k + 1) * G]; sm = 0; es = 0; nb = 0
    for i, v in enumerate(blk.tolist()):
        sm |= (((v >> 15) << 7) | (v & 0x7F)) << (8 * i)
        c, l = enc[(v >> 7) & 0xFF]; es = (es << l) | c; nb += l
    body = sm | (es << 512)
    ln = 512 + nb
    acc |= body << accbits; accbits += ln; bitpos += ln; offs.append(bitpos)
    while accbits >= 8: out.append(acc & 0xFF); acc >>= 8; accbits -= 8
if accbits: out.append(acc & 0xFF)

with open("ioseek.bin", "wb") as f:
    f.write(b"IO01"); f.write(struct.pack("<II", nbk, n)); f.write(bytes(L))
    f.write(struct.pack(f"<{nbk+1}I", *offs)); f.write(bytes(out))
import os
print(f"ioseek.bin = {os.path.getsize('ioseek.bin'):,} bytes  (n={n:,} blocks={nbk:,})")
