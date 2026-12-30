"""Extract real weight tensors from a GGUF file as bf16 bit patterns (.npy uint16).

Only F32 / F16 / BF16 tensors are read (a lossless codec never sees quantized
blocks). F16 / F32 values are rounded to bf16 with round-to-nearest-even, which
is what a bf16 store would hold.

usage: gguf_bf16_extract.py FILE.gguf OUTDIR [name-substring ...]
"""
import os
import sys

import numpy as np
import torch

GGML_F32, GGML_F16, GGML_BF16 = 0, 1, 30
SZ = {GGML_F32: 4, GGML_F16: 2, GGML_BF16: 2}
ALIGN = 32


class Reader:
    def __init__(self, b):
        self.b, self.o = b, 0

    def take(self, n):
        v = self.b[self.o:self.o + n]
        self.o += n
        return v

    def u32(self):
        return int(np.frombuffer(self.take(4), np.uint32)[0])

    def u64(self):
        return int(np.frombuffer(self.take(8), np.uint64)[0])

    def s(self):
        n = self.u64()
        return self.take(n).decode("utf-8", "replace")

    def skip(self, t):
        if t == 8:
            self.s()
        elif t == 9:
            et, cnt = self.u32(), self.u64()
            for _ in range(cnt):
                self.skip(et)
        else:
            self.take({0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1,
                       10: 8, 11: 8, 12: 8}[t])


def main():
    path, outdir = sys.argv[1], sys.argv[2]
    pats = sys.argv[3:]
    buf = open(path, "rb").read()
    r = Reader(buf)
    assert r.take(4) == b"GGUF"
    ver, nt, nkv = r.u32(), r.u64(), r.u64()
    print(f"GGUF v{ver} tensors {nt} kv {nkv}")
    meta = {}
    for _ in range(nkv):
        key = r.s()
        t = r.u32()
        if t == 8:
            meta[key] = r.s()
        else:
            r.skip(t)
    infos = []
    for _ in range(nt):
        name = r.s()
        nd = r.u32()
        ne = [r.u64() for _ in range(nd)]
        typ, off = r.u32(), r.u64()
        infos.append((name, ne, typ, off))
    data0 = (r.o + ALIGN - 1) // ALIGN * ALIGN
    os.makedirs(outdir, exist_ok=True)
    n_out = 0
    for name, ne, typ, off in infos:
        if typ not in SZ:
            continue
        if pats and not any(p in name for p in pats):
            continue
        n = int(np.prod(ne))
        raw = buf[data0 + off: data0 + off + n * SZ[typ]]
        if typ == GGML_F32:
            x = np.frombuffer(raw, np.float32)
        elif typ == GGML_F16:
            x = np.frombuffer(raw, np.float16).astype(np.float32)
        else:
            bits = np.frombuffer(raw, np.uint16)
            fn = os.path.join(outdir, name.replace("/", "_") + ".npy")
            np.save(fn, bits)
            print(f"  {name:50s} {n:9d} bf16 (native) -> {fn}")
            n_out += 1
            continue
        bits = torch.from_numpy(np.ascontiguousarray(x)).to(torch.bfloat16).view(torch.uint16).numpy()
        fn = os.path.join(outdir, name.replace("/", "_") + ".npy")
        np.save(fn, bits)
        print(f"  {name:50s} {n:9d} type {typ} -> bf16 -> {fn}")
        n_out += 1
    print(f"saved {n_out} tensors to {outdir}")


main()
