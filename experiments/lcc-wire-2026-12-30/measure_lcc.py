"""measure_lcc.py — what does the index-based LCC key let us measure?
Same flat index -> same (box, pair, inner) in every representation.
Measures, per LCC pair (24 pairs x 864/box):
  A) quant error: bf16 safetensors (base, real weights) vs dequantized GGUF
  B) fine-tune touch: base GGUF vs FT GGUF (dequantized), and bf16 pair
Uses gguf-py dequantize for Q types. GGUF->safetensors name/shape mapping
is checked by correlation, so a flat-order mismatch shows up loud.
"""
import json, struct, sys
import numpy as np
sys.path.insert(0, r'experiments\lcc-wire-2026-12-30')
from gguf_diff import parse_tensors
import gguf.quants as gq

BOX = 20736; PAIRS = 24; INNER = 864

def st_load(path, name):
    with open(path, 'rb') as f:
        (n,) = struct.unpack('<Q', f.read(8)); hdr = json.loads(f.read(n)); off = 8 + n
    info = hdr[name]; s, e = info['data_offsets']
    mm = np.memmap(path, dtype=np.uint8, mode='r')
    raw = mm[off+s:off+e]
    u = np.frombuffer(raw, dtype='<u2').astype('<u4') << 16
    return u.view('<f4'), tuple(info['shape'])

def gguf_dequant(path, tname):
    data, start, tensors, sizes = parse_tensors(path)
    T = {t[0]: t for t in tensors}
    name, dims, ttype, tofs = T[tname]
    raw = np.frombuffer(data[start+tofs:start+tofs+sizes[tname]], dtype=np.uint8)
    qtype = gq.GGMLQuantizationType(ttype)
    bs, ts = gq.GGML_QUANT_SIZES[qtype]
    blocks = raw.reshape(-1, ts)
    out = gq.dequantize(blocks, qtype)
    return np.asarray(out, dtype=np.float32).ravel(), dims, ttype

def per_pair(a, b, label):
    n = (min(a.size, b.size) // BOX) * BOX
    A = a[:n].reshape(-1, BOX); B = b[:n].reshape(-1, BOX)
    print(f'  {label}: n={n} boxes={n//BOX}')
    med_all = []
    for p in range(PAIRS):
        sl = slice(p*INNER, (p+1)*INNER)
        d = np.abs(A[:, sl].ravel() - B[:, sl].ravel())
        med_all.append(float(np.median(d)))
    med_all = np.array(med_all)
    print(f'    median|delta| per pair: min={med_all.min():.2e} max={med_all.max():.2e} '
          f'ratio={med_all.max()/max(med_all.min(),1e-300):.2f}x mean={med_all.mean():.2e}')
    print(f'    per-pair medians: ' + ' '.join(f'{m:.1e}' for m in med_all))

def corr(a, b):
    n = min(a.size, b.size)
    return float(np.corrcoef(a[:n:997].astype(np.float64), b[:n:997].astype(np.float64))[0, 1])

BASE_Q = r'experiments\lcc-wire-2026-12-30\models\coder_base_q4km.gguf'
FT_Q   = r'experiments\lcc-wire-2026-12-30\models\coder_ft_q4km.gguf'
BASE_B = r'experiments\lcc-wire-2026-12-30\models\coder_base_bf16.safetensors'
FT_B   = r'experiments\lcc-wire-2026-12-30\models\coder_ablit_bf16.safetensors'

cases = [
    # (gguf tensor, safetensors tensor, label)
    ('token_embd.weight',   'model.embed_tokens.weight',          'embed Q8_0'),
    ('blk.11.ffn_down.weight', 'model.layers.11.mlp.down_proj.weight', 'blk11 ffn_down Q6_K'),
    ('blk.0.attn_q.weight', 'model.layers.0.self_attn.q_proj.weight',   'blk0 attn_q Q5_0'),
]
for gname, sname, label in cases:
    q, dims, ttype = gguf_dequant(BASE_Q, gname)
    bf, shape = st_load(BASE_B, sname)
    print(f'{label}: gguf type={ttype} dims={dims} deq={q.size} bf16 shape={shape} bf={bf.size}')
    c = corr(bf, q)
    if c < 0.9:  # try transposed flat order (ggml ne[0] contiguous)
        rows, cols = shape
        qt = q.reshape(rows, cols).T.ravel() if q.size == rows*cols else q
        print(f'  corr raw-flat={c:.5f}  corr transposed={corr(bf, qt):.5f}')
        if corr(bf, qt) > c: q = qt
    else:
        print(f'  corr(raw flat)={c:.5f}')
    per_pair(bf, q, 'bf16 vs Q (quant error)')
    # FT touch, same representation (Q): base-Q deq vs FT-Q deq
    qft, _, _ = gguf_dequant(FT_Q, gname)
    if q.shape == qft.shape:
        d = (q != qft)
        n = (d.size // BOX) * BOX
        D = d[:n].reshape(-1, BOX)
        frac = [float(D[:, p*INNER:(p+1)*INNER].mean()) for p in range(PAIRS)]
        print(f'  FT touch (Q base vs FT, elem diff%): overall={d.mean()*100:.2f}% '
              f'per-pair min={min(frac)*100:.2f}% max={max(frac)*100:.2f}%')
    # FT touch bf16 (different lineage — distribution only, see README correction)
    bft, _ = st_load(FT_B, sname) if sname != 'model.embed_tokens.weight' else (None, None)
    if bft is not None and bft.size == bf.size:
        per_pair(bf, bft, 'bf16 base vs ablit bf16 (diff lineage)')
print('done')
