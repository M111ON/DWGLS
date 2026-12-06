#!/usr/bin/env python3
"""WGFP16 PoC v1.1 - chunk container (chunk = 2^N values) indexed by the bottom-up binary tree. numpy only.

An ACTIVE CHUNK = one leaf of the BUB tree: address = (d digits of node index, selected quarter c) -> bit-path.
Payload: active chunks packed back-to-back in DFS (= lexicographic path) order, each followed by CRC16 guard.
Index formats compared:
  TABLE : sorted (key u32, offset u32) per active chunk = 8 B each  (ordinary sparse offset table)
  BUB   : compact BFS serialisation, per present node 4-bit nibble + 1 leaf-flag bit.
          (the flag is REQUIRED: a one-hot leaf nibble and an internal node with one child are the same
           4 bits; in the fixed-width layout the physical child row disambiguates, in a compact layout it can't)
  FLAT  : fixed-width BUB rows (all rows, 4 bits/slot) - the layout of bub2/bub3 (reference)."""
import zlib
import numpy as np
from wgfp16_bub3 import gen, derive, valid_L, paths, from_paths, empty, FAN, rng

# ---------- CONFIG ----------
CHUNK_BITS = 10                    # 2^10 = 1024 FP16 values per chunk
CHUNK_VALS = 1 << CHUNK_BITS
D = 6
TRIALS = 200


def crc16(b: bytes) -> int:
    return zlib.crc32(b) & 0xFFFF

# ---------- compact BUB index ----------
def bub_encode(L):
    """-> (nibbles list, leafflags list) in BFS order, only present nodes"""
    M = derive(L); nib, flag = [], []
    present = [0]                                   # node indices present in row 0
    for d in range(len(L)):
        nxt = []
        for i in present:
            leaf = L[d][i] != 0
            nib.append(int(M[d][i])); flag.append(1 if leaf else 0)
            if not leaf:
                nxt += [(i << 2) | c for c in range(4) if (M[d][i] >> c) & 1]
        present = nxt
        if not present: break
    return nib, flag

def bub_decode(nib, flag, depth):
    L = empty(depth); k = 0; present = [0]
    for d in range(depth + 1):
        nxt = []
        for i in present:
            n, f = nib[k], flag[k]; k += 1
            if f: L[d][i] = n
            else: nxt += [(i << 2) | c for c in range(4) if (n >> c) & 1]
        present = nxt
        if not present: break
    assert k == len(nib)
    return L

def pack_bits(nib, flag):
    bits = []
    for n, f in zip(nib, flag): bits += [(n >> j) & 1 for j in range(4)] + [f]
    pad = (-len(bits)) % 8; bits += [0] * pad
    return np.packbits(np.array(bits, np.uint8)).tobytes(), len(nib)

def unpack_bits(b, count):
    bits = np.unpackbits(np.frombuffer(b, np.uint8))[:count * 5].reshape(count, 5)
    return [int(r[0] | r[1] << 1 | r[2] << 2 | r[3] << 3) for r in bits], [int(r[4]) for r in bits]

# ---------- container ----------
def key_of(p, depth):                              # path tuple -> u32 key (len in top bits)
    k = 0
    for x in p: k = (k << 2) | x
    return (len(p) << 24) | k

def build(L, payload):
    """payload: dict path->bytes (len CHUNK_VALS*2). returns dict with index bytes + data blob"""
    ps = sorted(paths(L))                          # lexicographic == DFS order (prefix-free)
    blob = bytearray(); offs = {}
    for p in ps:
        offs[p] = len(blob); blob += payload[p] + crc16(payload[p]).to_bytes(2, "little")
    nib, flag = bub_encode(L); bub_bytes, cnt = pack_bits(nib, flag)
    table = b"".join(key_of(p, len(L) - 1).to_bytes(4, "little") + offs[p].to_bytes(4, "little")
                     for p in sorted(ps, key=lambda q: key_of(q, len(L) - 1)))   # binary search needs KEY order
    return dict(ps=ps, blob=bytes(blob), offs=offs, bub=bub_bytes, bub_count=cnt, table=table, depth=len(L) - 1)

def get(cont, path, via="bub"):
    """fetch chunk by bit-path; via='bub' decodes the BUB index, 'table' binary-searches the table"""
    if via == "table":
        t = cont["table"]; k = key_of(path, cont["depth"]); lo, hi = 0, len(t) // 8
        while lo < hi:
            mid = (lo + hi) // 2; mk = int.from_bytes(t[mid*8:mid*8+4], "little")
            if mk < k: lo = mid + 1
            else: hi = mid
        if lo == len(t) // 8 or int.from_bytes(t[lo*8:lo*8+4], "little") != k: return None
        off = int.from_bytes(t[lo*8+4:lo*8+8], "little")
    else:
        nib, flag = unpack_bits(cont["bub"], cont["bub_count"])
        ps = sorted(paths(bub_decode(nib, flag, cont["depth"])))
        if path not in ps: return None
        off = ps.index(path) * (CHUNK_VALS * 2 + 2)             # fixed-width chunks -> ordinal*stride
    rec = cont["blob"][off:off + CHUNK_VALS * 2 + 2]
    data, c = rec[:-2], int.from_bytes(rec[-2:], "little")
    if crc16(data) != c: raise ValueError("CRC mismatch")
    return data

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}"); return bool(cond)


def main():
    ok = True
    print(f"T1 round-trip: compact BUB index <-> tree, chunks fetched by address (chunk = {CHUNK_VALS} values)")
    good = 0; fetched = 0; total = 0
    for _ in range(40):
        L = gen(D, p_leaf=0.4)
        nib, flag = bub_encode(L); b, c = pack_bits(nib, flag); nib2, flag2 = unpack_bits(b, c)
        R = bub_decode(nib2, flag2, D)
        good += all(np.array_equal(a, x) for a, x in zip(L, R)) and valid_L(R)
        pay = {p: rng.integers(0, 256, CHUNK_VALS * 2, dtype=np.uint8).tobytes() for p in paths(L)}
        cont = build(L, pay)
        for p in cont["ps"][:8]:
            total += 1; fetched += (get(cont, p, "bub") == pay[p]) and (get(cont, p, "table") == pay[p])
    ok &= P("index decodes to identical tree and passes validity", good == 40, f"{good}/40")
    ok &= P("BUB path and TABLE path return identical payload", fetched == total, f"{fetched}/{total}")
    ok &= P("absent address returns None", get(cont, (0, 0, 0, 0, 0, 0, 0, 0), "bub") is None and get(cont, (3, 3, 3, 3, 3, 3, 3, 0), "table") is None)

    print("T2 guard: CRC16 per chunk catches corruption")
    L = gen(4, p_leaf=0.3); pay = {p: rng.integers(0, 256, CHUNK_VALS * 2, dtype=np.uint8).tobytes() for p in paths(L)}
    cont = build(L, pay); det = 0; N = 300
    for _ in range(N):
        b = bytearray(cont["blob"]); pos = int(rng.integers(len(b))); b[pos] ^= 1 << int(rng.integers(8))
        c2 = dict(cont, blob=bytes(b)); hit = False
        for p in cont["ps"]:
            try: get(c2, p, "table")
            except ValueError: hit = True; break
        det += hit
    ok &= P("single bit flip anywhere in payload detected", det == N, f"{det}/{N}")

    print("T3 index size per active chunk (bits). payload ~ %d bits/chunk, so index is the overhead" % ((CHUNK_VALS * 2 + 2) * 8))
    print(f"   {'p_leaf':>6} {'chunks':>7} {'nodes':>6} {'TABLE b/chunk':>14} {'BUB b/chunk':>12} {'FLAT b/chunk':>13}  BUB/TABLE")
    flat = 4 * (FAN ** (D + 1) - 1) // 3
    for pl in (0.1, 0.4, 0.8):
        r = []
        for _ in range(TRIALS):
            L = gen(D, p_leaf=pl); nib, flag = bub_encode(L); n = len(paths(L))
            r.append((n, len(nib), 64 * n, 5 * len(nib)))
        n, nodes, tb, bb = np.mean(r, 0)
        print(f"   {pl:6.1f} {n:7.1f} {nodes:6.1f} {tb/n:14.1f} {bb/n:12.1f} {flat/n:13.0f}  {bb/tb:7.2f}x")
    print(f"   FLAT = fixed-width rows ({flat} bits at D={D}) - includes all empty slots, only wins when the tree is dense")

    print("T4 overhead vs payload (p_leaf=0.4)")
    L = gen(D, p_leaf=0.4); n = len(paths(L)); nib, flag = bub_encode(L); pb = n * (CHUNK_VALS * 2 + 2)
    print(f"   chunks {n}, payload {pb} B, BUB index {len(pack_bits(nib, flag)[0])} B ({len(pack_bits(nib, flag)[0])/pb*100:.4f}%), TABLE {8*n} B ({8*n/pb*100:.4f}%), CRC {2*n} B ({2*n/pb*100:.4f}%)")

    print("T5 random access cost (honest): BUB compact needs a sequential decode; TABLE is O(log n) probes")
    print("   BUB lookup here = decode whole index; to be O(depth) it needs rank checkpoints (not built).")
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__":
    main()
