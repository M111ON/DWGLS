"""gguf_diff.py — per-tensor byte diff between a base GGUF and a fine-tuned GGUF.
Parses GGUF v3 header (tensor table), maps each tensor name to its byte range,
and reports changed bytes per tensor, grouped by layer and role.
Question: can we SEE which addresses the fine-tune tweaked?
"""
import struct, sys
from collections import defaultdict

def read_str(b, off):
    (n,) = struct.unpack_from('<Q', b, off); off += 8
    s = b[off:off+n].decode('utf-8', 'replace'); off += n
    return s, off

def skip_value(b, off, t):
    # GGUF metadata types: 0 u8,1 i8,2 u16,3 i16,4 u32,5 i32,6 f32,7 bool,8 string,9 array,10 u64,11 i64,12 f64
    sizes = {0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}
    if t in sizes: return b[off:off+sizes[t]], off + sizes[t]
    if t == 8: return read_str(b, off)
    if t == 9:
        (et,) = struct.unpack_from('<I', b, off); off += 4
        (n,) = struct.unpack_from('<Q', b, off); off += 8
        vals = []
        for _ in range(n):
            v, off = skip_value(b, off, et); vals.append(v)
        return vals, off
    raise ValueError(f'bad meta type {t}')

def parse_tensors(path):
    with open(path, 'rb') as f: data = f.read()
    assert data[:4] == b'GGUF', 'bad magic'
    version, = struct.unpack_from('<I', data, 4)
    ntensor, = struct.unpack_from('<Q', data, 8)
    nkv, = struct.unpack_from('<Q', data, 16)
    off = 24
    align = 32
    for _ in range(nkv):
        key, off = read_str(data, off)
        (t,) = struct.unpack_from('<I', data, off); off += 4
        v, off = skip_value(data, off, t)
        if key == 'general.alignment':
            align = struct.unpack('<I', v)[0] if isinstance(v, bytes) else int(v)
    tensors = []
    for _ in range(ntensor):
        name, off = read_str(data, off)
        (nd,) = struct.unpack_from('<I', data, off); off += 4
        dims = struct.unpack_from('<%dQ' % nd, data, off); off += 8 * nd
        (ttype,) = struct.unpack_from('<I', data, off); off += 4
        (tofs,) = struct.unpack_from('<Q', data, off); off += 8
        tensors.append((name, dims, ttype, tofs))
    data_start = (off + align - 1) // align * align
    # byte size per tensor type (elements * block bytes) — use next offset deltas instead:
    offs = sorted(t[3] for t in tensors)
    sizes = {}
    for name, dims, ttype, tofs in tensors:
        nxt = min([o for o in offs if o > tofs] + [len(data) - data_start])
        sizes[name] = nxt - tofs
    return data, data_start, tensors, sizes

def main():
    pa, pb = sys.argv[1], sys.argv[2]
    da, sa, ta, sza = parse_tensors(pa)
    db, sb, tb, szb = parse_tensors(pb)
    A = {t[0]: t for t in ta}; B = {t[0]: t for t in tb}
    print(f'base tensors={len(ta)} ft tensors={len(tb)} common={len(set(A)&set(B))} only_base={len(set(A)-set(B))} only_ft={len(set(B)-set(A))}')
    rows = []
    for name in sorted(set(A) & set(B)):
        na, _, _, oa = A[name]; nb, _, _, ob = B[name]
        za, zb = sza[name], szb[name]
        n = min(za, zb)
        ba = da[sa+oa:sa+oa+n]; bb = db[sb+ob:sb+ob+n]
        changed = sum(1 for x, y in zip(ba, bb) if x != y)
        rows.append((name, za, zb, changed))
    total_changed = sum(r[3] for r in rows); total_bytes = sum(min(r[1], r[2]) for r in rows)
    print(f'total changed bytes {total_changed} / {total_bytes} ({100*total_changed/max(total_bytes,1):.2f}%)')
    bylayer = defaultdict(lambda: [0,0])
    byrole = defaultdict(lambda: [0,0])
    for name, za, zb, ch in rows:
        n = min(za, zb)
        layer = name.split('.')[1] if name.startswith('blk.') and len(name.split('.')) > 1 else 'embed/out'
        bylayer[layer][0] += ch; bylayer[layer][1] += n
        role = 'attn' if 'attn' in name else 'ffn' if 'ffn' in name else 'other'
        byrole[role][0] += ch; byrole[role][1] += n
    print('\nchanged %% by layer (top 8):')
    for k, (c, t) in sorted(bylayer.items(), key=lambda kv: -kv[1][0]/max(kv[1][1],1))[:8]:
        print(f'  {k}: {c}/{t} = {100*c/max(t,1):.2f}%')
    print('changed % by role:')
    for k, (c, t) in sorted(byrole.items()):
        print(f'  {k}: {c}/{t} = {100*c/max(t,1):.2f}%')
    print('\nmost-changed tensors (top 6):')
    for name, za, zb, ch in sorted(rows, key=lambda r: -r[3]/max(min(r[1],r[2]),1))[:6]:
        print(f'  {name}: {ch}/{min(za,zb)} = {100*ch/max(min(za,zb),1):.2f}%')
    print('least-changed tensors (bottom 6):')
    for name, za, zb, ch in sorted(rows, key=lambda r: r[3]/max(min(r[1],r[2]),1))[:6]:
        print(f'  {name}: {ch}/{min(za,zb)} = {100*ch/max(min(za,zb),1):.2f}%')

if __name__ == '__main__':
    main()
