"""safetensors_diff.py — accurate per-tensor diff at bf16 element level.
Parses safetensors headers, memmaps both files, converts per tensor to f32,
reports changed elements %, max/mean abs delta, grouped by layer and role.
Usage: python safetensors_diff.py base.safetensors ft.safetensors
"""
import json, struct, sys
import numpy as np
from collections import defaultdict

def load_header(path):
    with open(path, 'rb') as f:
        (n,) = struct.unpack('<Q', f.read(8))
        hdr = json.loads(f.read(n))
    return hdr, 8 + n

DT = {'BF16': 'bf16', 'F16': 'f16', 'F32': 'f32', 'F64': 'f64',
      'I64': 'i64', 'I32': 'i32', 'I16': 'i16', 'I8': 'i8', 'U8': 'u8'}

def to_f32(mm, base_off, info):
    dt = info['dtype']; s, e = info['data_offsets']
    raw = mm[base_off + s: base_off + e]
    if dt == 'BF16':
        u = np.frombuffer(raw, dtype='<u2').astype('<u4') << 16
        return u.view('<f4')
    if dt == 'F16': return np.frombuffer(raw, dtype='<f2').astype('<f4')
    if dt == 'F32': return np.frombuffer(raw, dtype='<f4').astype('<f4')
    if dt == 'F64': return np.frombuffer(raw, dtype='<f8').astype('<f4')
    return np.frombuffer(raw, dtype='<i8').astype('<f4')  # ints fallback

def role_of(name):
    if 'self_attn' in name: return 'attn'
    if 'mlp' in name: return 'ffn'
    return 'other'

def main():
    pa, pb = sys.argv[1], sys.argv[2]
    ha, oa = load_header(pa); hb, ob = load_header(pb)
    A = {k: v for k, v in ha.items() if k != '__metadata__'}
    B = {k: v for k, v in hb.items() if k != '__metadata__'}
    print(f'base tensors={len(A)} ft tensors={len(B)} common={len(set(A)&set(B))} only_base={sorted(set(A)-set(B))[:4]} only_ft={sorted(set(B)-set(A))[:4]}')
    mma = np.memmap(pa, dtype=np.uint8, mode='r')
    mmb = np.memmap(pb, dtype=np.uint8, mode='r')
    rows = []
    for name in sorted(set(A) & set(B)):
        a = to_f32(mma, oa, A[name]); b = to_f32(mmb, ob, B[name])
        n = min(a.size, b.size)
        a, b = a[:n], b[:n]
        changed = int(np.count_nonzero(a != b))
        d = np.abs(a - b) if n else np.array([0.0], dtype='<f4')
        rows.append((name, n, changed, float(d.max()), float(d.mean())))
    tot_c = sum(r[2] for r in rows); tot_n = sum(r[1] for r in rows)
    print(f'total changed elements {tot_c} / {tot_n} ({100*tot_c/max(tot_n,1):.2f}%)')
    bylayer = defaultdict(lambda: [0, 0]); byrole = defaultdict(lambda: [0, 0])
    for name, n, ch, mx, mn in rows:
        parts = name.split('.')
        layer = parts[2] if len(parts) > 2 and parts[1] == 'layers' else 'embed/out'
        bylayer[layer][0] += ch; bylayer[layer][1] += n
        r = role_of(name); byrole[r][0] += ch; byrole[r][1] += n
    print('\nchanged % by layer (top 8):')
    for k, (c, t) in sorted(bylayer.items(), key=lambda kv: -kv[1][0]/max(kv[1][1],1))[:8]:
        print(f'  layers.{k}: {c}/{t} = {100*c/max(t,1):.2f}%')
    print('changed % by role:')
    for k, (c, t) in sorted(byrole.items()):
        print(f'  {k}: {c}/{t} = {100*c/max(t,1):.2f}%')
    print('\nmost-changed tensors (top 6): name changed% max|d| mean|d|')
    for name, n, ch, mx, mn in sorted(rows, key=lambda r: -r[2]/max(r[1],1))[:6]:
        print(f'  {name}: {100*ch/max(n,1):.2f}% max={mx:.5f} mean={mn:.6f}')
    print('least-changed tensors (bottom 6):')
    for name, n, ch, mx, mn in sorted(rows, key=lambda r: r[2]/max(r[1],1))[:6]:
        print(f'  {name}: {100*ch/max(n,1):.2f}% max={mx:.5f} mean={mn:.6f}')

if __name__ == '__main__':
    main()
