"""list tensor types per GGUF - pick which files the beam probe can read."""
import struct
import sys
from collections import Counter

TYPES = {0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 8: "Q8_0", 10: "Q2_K", 11: "Q3_K",
         12: "Q4_K", 13: "Q5_K", 14: "Q6_K", 15: "Q8_K", 28: "IQ4_NL", 39: "BF16"}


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


for path in sys.argv[1:]:
    try:
        f = open(path, "rb")
        magic, _ = rd(f, "<II")
        if magic != 0x46554747:
            print(f"{path}: not GGUF")
            continue
        n_t, n_kv = rd(f, "<QQ")
        for _ in range(n_kv):
            string(f)
            (t,) = rd(f, "<I")
            value(f, t)
        c = Counter()
        for _ in range(n_t):
            string(f)
            (nd,) = rd(f, "<I")
            for _ in range(nd):
                rd(f, "<Q")
            (tt,) = rd(f, "<I")
            rd(f, "<Q")
            c[TYPES.get(tt, str(tt))] += 1
        print(f"{path.split(chr(92))[-1]}: {dict(c)}")
        f.close()
    except Exception as e:  # noqa: BLE001
        print(f"{path}: error {e}")
