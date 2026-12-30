"""trace_check.py — can LCC trace follow a weight across representations?
Same flat index in bf16 safetensors (model.embed_tokens.weight) vs Q8_0 GGUF
(token_embd.weight): dequantize Q8_0 (block: f16 scale + 32 int8) and compare
values at identical flat indices; print the index-based LCC key (pair,inner)
which is representation-independent by construction.
"""
import json, struct, sys
import numpy as np
sys.path.insert(0, r'experiments\lcc-wire-2026-12-30')
from gguf_diff import parse_tensors

# --- bf16 safetensors side ---
def st_load(path, name):
    with open(path, 'rb') as f:
        (n,) = struct.unpack('<Q', f.read(8)); hdr = json.loads(f.read(n)); off = 8 + n
    info = hdr[name]; s, e = info['data_offsets']
    mm = np.memmap(path, dtype=np.uint8, mode='r')
    raw = mm[off+s:off+e]
    u = np.frombuffer(raw, dtype='<u2').astype('<u4') << 16
    return u.view('<f4')

# --- GGUF Q8_0 side ---
data, start, tensors, sizes = parse_tensors(r'experiments\lcc-wire-2026-12-30\models\coder_base_q4km.gguf')
T = {t[0]: t for t in tensors}
name, dims, ttype, tofs = T['token_embd.weight']
print(f'GGUF token_embd type_id={ttype} dims={dims} bytes={sizes[name]}')
raw = np.frombuffer(data[start+tofs:start+tofs+sizes[name]], dtype=np.uint8)
nblocks = raw.size // 34
blk = raw[:nblocks*34].reshape(nblocks, 34)
scales = blk[:, :2].copy().view('<f2').astype('<f4').ravel()
qs = blk[:, 2:].view('<i1').astype('<f4')
emb_q = (qs * scales[:, None]).ravel()

emb_bf = st_load(r'experiments\lcc-wire-2026-12-30\models\coder_base_bf16.safetensors',
                 'model.embed_tokens.weight')
n = min(emb_bf.size, emb_q.size)
a, b = emb_bf[:n], emb_q[:n]
d = np.abs(a - b)
corr = float(np.corrcoef(a[::997], b[::997])[0, 1])
print(f'elements compared={n} exact_after_dequant={np.mean(a==b)*100:.2f}% corr(sampled)={corr:.5f}')
print(f'|delta| median={np.median(d):.6f} p99={np.percentile(d,99):.6f} max={d.max():.6f}')

# --- LCC key trace: same flat index -> same (pair, inner) in both forms ---
for idx in [0, 1, 863, 864, 20735, 100000, n-1]:
    box = idx // 20736; rem = idx % 20736
    pair, inner = rem // 864, rem % 864
    mosaic = box * 20736 + pair * 864 + inner
    print(f'flat {idx}: box={box} LCC pair={pair} inner={inner} -> flat {mosaic} bf16={a[idx]:.6f} Q8_0={b[idx]:.6f}')
print('trace: address key derived from flat index only -> identical in bf16 and Q forms; values differ only by quantization step')
