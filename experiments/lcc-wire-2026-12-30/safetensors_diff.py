"""safetensors_diff.py — accurate per-tensor diff at bf16 element level.
Parses safetensors headers, memmaps both files, converts per tensor to f32,
reports changed elements %, max/mean abs delta, grouped by layer and role.
Usage: python safetensors_diff.py base.safetensors ft.safetensors
"""
import json, os, struct, sys
from collections import defaultdict
try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:  # pure-python fallback: only the ops this script needs
    HAS_NUMPY = False
    class _Arr:
        """Minimal 1-D numeric array over bytes, covering the ops used here."""
        def __init__(self, raw, dt='f4'):
            self.raw = raw
            self.dt = dt
        @property
        def size(self):
            return len(self.raw) // (4 if self.dt == 'f4' else 2)
        def __len__(self):
            return self.size
        def __getitem__(self, i):
            n = 4 if self.dt == 'f4' else (2 if self.dt == 'f2' else 1)
            if isinstance(i, slice):
                return _Arr(self.raw[(i.start or 0)*n:i.stop*n if i.stop is not None else None], self.dt)
            import struct as _s
            if self.dt == 'u8':
                return self.raw[i]
            if self.dt == 'f4':
                return _s.unpack('<f', self.raw[i*n:(i+1)*n])[0]
            return _s.unpack('<H' if self.dt == 'f2' else '<B', self.raw[i*n:(i+1)*n])[0]
        def view(self, dt):
            return _Arr(self.raw, dt)
        def astype(self, dt):
            return _Arr(self.raw, dt)
        def reshape(self, shape):
            return _Arr(self.raw, self.dt)
        def _shift_u16(self, k, left):
            import struct as _s
            n = len(self.raw) // 2
            out = []
            for i in range(n):
                seg = self.raw[i*2:i*2+2]
                if isinstance(seg, _Arr):
                    seg = seg.raw
                v = _s.unpack('<H', seg)[0]
                out.append(v << k if left else v >> k)
            return _Arr(b''.join(_s.pack('<I', v) for v in out), 'u8')
        def __lshift__(self, k):
            return self._shift_u16(k, True)
        def __rshift__(self, k):
            return self._shift_u16(k, False)
        def __array__(self, *a, **k):
            raise NotImplementedError('no numpy available; use _Arr ops only')
        def __sub__(self, other):
            import struct as _s
            n = min(self.size, other.size)
            return _Arr(b''.join(_s.pack('<f', self[i] - other[i]) for i in range(n)), 'f4')
        def max(self):
            return max((self[i] for i in range(self.size)), default=0.0)
        def mean(self):
            return (sum(self[i] for i in range(self.size)) / self.size) if self.size else 0.0

    def _nonzero_count(a):
        import struct as _s
        n = len(a.raw) // (4 if a.dt == 'f4' else 2)
        return sum(1 for i in range(n) if a[i] != 0.0)

    def _abs_max(a):
        import struct as _s
        n = len(a.raw) // (4 if a.dt == 'f4' else 2)
        best = 0.0
        for i in range(n):
            v = abs(a[i])
            if v > best:
                best = v
        return best

    def _abs_mean(a):
        import struct as _s
        n = len(a.raw) // (4 if a.dt == 'f4' else 2)
        return sum(abs(a[i]) for i in range(n)) / max(n, 1)

    def _neq(a, b):
        n = min(a.size, b.size)
        return sum(1 for i in range(n) if a[i] != b[i])

    class _NP:
        @staticmethod
        def frombuffer(raw, dtype=None):
            if isinstance(raw, _Arr):
                return raw
            return _Arr(raw, 'u8')

        uint8 = 'u8'
        float32 = 'f4'

        @staticmethod
        def memmap(path, dtype, mode='r'):
            f = open(path, 'rb')
            return _MemMap(f, dtype)
        @staticmethod
        def count_nonzero(a):
            if isinstance(a, bool) or isinstance(a, int):
                return 1 if a else 0
            return _nonzero_count(a)
        @staticmethod
        def array(seq, dtype=None):
            return _Arr(struct_pack(seq), 'f4')
        @staticmethod
        def abs(a):
            import struct as _s
            if isinstance(a, _Arr):
                raw = b''.join(_s.pack('<f', abs(a[i])) for i in range(a.size))
                return _Arr(raw, 'f4')
            raise TypeError('abs on non-array')
        @staticmethod
        def frombuffer(raw, dtype=None):
            return _Arr(raw, 'f4')

    class _MemMap:
        def __init__(self, f, dtype):
            self._f = f
            self.dt = {'f4': 'f4', '<f4': 'f4', '<f2': 'f2', '<u1': 'u8', 'u8': 'u8'}.get(dtype if isinstance(dtype, str) else '<f4', 'u8')
            self.nbytes = os.path.getsize(f.name)
        def __getitem__(self, sl):
            if isinstance(sl, slice):
                start = sl.start or 0
                stop = sl.stop if sl.stop is not None else self.nbytes
                step = sl.step or 1
                if step == 1:
                    return _Arr(_seek(self._f, start, stop), self.dt)
                return _Arr(b''.join(_seek(self._f, i, i+1)[0:1] for i in range(start, stop, step)), self.dt)
            n = 4 if self.dt == 'f4' else 2
            return _Arr(_seek(self._f, int(i)*n, int(i)*n+n), self.dt)
        def __enter__(self):
            return self
        def __exit__(self, *a):
            self._f.close()
        def close(self):
            self._f.close()

    def _seek(f, start, stop):
        f.seek(start)
        return f.read(max(0, stop - start))

    def struct_pack(seq):
        import struct as _s
        return b''.join(_s.pack('<f', v) for v in seq)

    np = _NP()
    globals()['_Arr'] = _Arr
    globals()['_MemMap'] = _MemMap
    globals()['_seek'] = _seek

def _neq(a, b):
    if HAS_NUMPY:
        return a != b
    n = min(a.size, b.size)
    return sum(1 for i in range(n) if a[i] != b[i])

def load_header(path):
    with open(path, 'rb') as f:
        (n,) = struct.unpack('<Q', f.read(8))
        hdr = json.loads(f.read(n))
    return hdr, 8 + n

DT = {'BF16': 'bf16', 'F16': 'f16', 'F32': 'f32', 'F64': 'f64',
      'I64': 'i64', 'I32': 'i32', 'I16': 'i16', 'I8': 'i8', 'U8': 'u8'}

def _f2(raw):
    """bf16/f16 -> list of f32 values, pure python (no numpy)."""
    import struct as _s
    out = []
    for i in range(0, len(raw) - 1, 2):
        v = _s.unpack('<H', raw[i:i+2])[0]
        if dt_is_bf16:
            v = v << 16
        out.append(_s.unpack('<f', _s.pack('<I', v))[0])
    return out

dt_is_bf16 = False

def to_f32(mm, base_off, info):
    dt = info['dtype']; s, e = info['data_offsets']
    raw = mm[base_off + s: base_off + e]
    if not HAS_NUMPY:
        rawb = raw.raw if hasattr(raw, 'raw') else bytes(raw)
        if dt == 'F32':
            return _Arr(rawb, 'f4')
        if dt == 'BF16':
            import struct as _s
            vals = [_s.unpack('<f', _s.pack('<I', _s.unpack('<H', rawb[i:i+2])[0] << 16))[0] for i in range(0, len(rawb) - 1, 2)]
            return _Arr(b''.join(struct.pack('<f', v) for v in vals), 'f4')
        if dt == 'F16':
            import struct as _s
            vals = _s.unpack(f'<{len(rawb)//2}e', rawb[:len(rawb)//2*2])
            return _Arr(b''.join(struct.pack('<f', v) for v in vals), 'f4')
        if dt == 'F64':
            import struct as _s
            vals = _s.unpack(f'<{len(rawb)//8}d', rawb[:len(rawb)//8*8])
            return _Arr(b''.join(struct.pack('<f', v) for v in vals), 'f4')
        # integer dtypes: 8 bytes/value fallback (matches old numpy i8 path)
        import struct as _s
        vals = _s.unpack(f'<{len(rawb)//8}q', rawb[:len(rawb)//8*8])
        return _Arr(b''.join(struct.pack('<f', float(v)) for v in vals), 'f4')
    if dt == 'BF16':
        global dt_is_bf16
        dt_is_bf16 = True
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
        changed = int(np.count_nonzero(_neq(a, b)))
        d = np.abs(a - b) if n else np.array([0.0])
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
