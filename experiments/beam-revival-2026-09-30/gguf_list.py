"""list tensor names/dims of one GGUF, filtered by a substring - header only."""
import struct
import sys

PATH = sys.argv[1]
FILTER = sys.argv[2] if len(sys.argv) > 2 else "exp"
TYPES = {0: "F32", 1: "F16", 2: "Q4_0", 8: "Q8_0", 12: "Q4_K", 14: "Q6_K"}


def rd(f, fmt):
    return struct.unpack(fmt, f.read(struct.calcsize(fmt)))


def string(f):
    (n,) = rd(f, "<Q")
    return f.read(n)


SZ = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}


def value(f, t):
    if t == 8:
        return string(f)
    if t == 9:
        (it,) = rd(f, "<I")
        (n,) = rd(f, "<Q")
        for _ in range(n):
            value(f, it)
        return None
    f.read(SZ[t])
    return None


f = open(PATH, "rb")
magic, _ = rd(f, "<II")
assert magic == 0x46554747
n_t, n_kv = rd(f, "<QQ")
for _ in range(n_kv):
    string(f)
    (t,) = rd(f, "<I")
    value(f, t)
n_all = n_hit = 0
for _ in range(n_t):
    name = string(f).decode()
    (nd,) = rd(f, "<I")
    dims = [rd(f, "<Q")[0] for _ in range(nd)]
    (tt,) = rd(f, "<I")
    rd(f, "<Q")
    n_all += 1
    if FILTER in name:
        n_hit += 1
        if n_hit <= 12:
            print(name, dims, TYPES.get(tt, tt))
print(f"total {n_all} tensors, {n_hit} match '{FILTER}'")
