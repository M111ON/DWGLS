#!/usr/bin/env python3
"""WGFP16 PoC v0.6 - how many bits of Minkowski 'tag' guard a 16-bit code? numpy only.
Tags: parity (baseline), conic class (2 bit), class+parity (3 bit), A=HI^2-LO^2 mod 2^r.
Error models: 1-bit flip, 2-bit flip, HI/LO byte swap, nibble transposition (order errors)."""
import itertools
import numpy as np

# ---------- CONFIG ----------
ALL = np.arange(1 << 16, dtype=np.int64)
A_BITS = (4, 8, 16)                          # r values for A mod 2^r


def parts(x): return x >> 8, x & 0xFF

def t_parity(x):
    v = x ^ (x >> 8); v ^= v >> 4; v ^= v >> 2; v ^= v >> 1
    return v & 1

def t_class(x):                              # 0 circle 1 ellipse 2 parabola 3 hyperbola
    hi, lo = parts(x)
    return np.where(hi == lo, 2, np.where(hi > lo, np.where(lo == 0, 0, 1), 3))

def t_a(r):
    def f(x):
        hi, lo = parts(x); return (hi * hi - lo * lo) & ((1 << r) - 1)
    return f

TAGS = {"parity (1b)": (t_parity, 1), "class (2b)": (t_class, 2),
        "class+parity (3b)": (lambda x: t_class(x) * 2 + t_parity(x), 3)}
for r in A_BITS:
    TAGS[f"A mod 2^{r} ({r}b)"] = (t_a(r), r)

def swap_nib(x, i, j):
    ni, nj = (x >> (4 * i)) & 0xF, (x >> (4 * j)) & 0xF
    return (x & ~((0xF << (4 * i)) | (0xF << (4 * j)))) | (nj << (4 * i)) | (ni << (4 * j))

MODELS = {
    "1-bit flip": [lambda x, b=b: x ^ (1 << b) for b in range(16)],
    "2-bit flip": [lambda x, a=a, b=b: x ^ (1 << a) ^ (1 << b) for a, b in itertools.combinations(range(16), 2)],
    "byte swap HI<->LO": [lambda x: ((x & 0xFF) << 8) | (x >> 8)],
    "nibble swap (any 2)": [lambda x, i=i, j=j: swap_nib(x, i, j) for i, j in itertools.combinations(range(4), 2)],
}

def main():
    print(f"{'tag':20}" + "".join(f"{m:>22}" for m in MODELS) + "   ideal-hash(1-2^-b)")
    for name, (f, bits) in TAGS.items():
        base = f(ALL); row = f"{name:20}"
        for m, fns in MODELS.items():
            det = tot = 0
            for fn in fns:
                y = fn(ALL); ch = y != ALL
                det += int(np.sum((f(y) != base)[ch])); tot += int(ch.sum())
            row += f"{det / tot * 100:21.2f}%"
        print(row + f"   {(1 - 2 ** -bits) * 100:6.2f}%")

if __name__ == "__main__":
    main()
