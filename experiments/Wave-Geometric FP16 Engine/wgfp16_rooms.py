#!/usr/bin/env python3
"""WGFP16 PoC v1.4 - "empty rooms" field: occupancy only, values live elsewhere. numpy only.

Field geometry: 6 layers of 4 (nibble per created node) + a 16-slot leaf room  ->  4^6 * 16 = 65,536 rooms.
RULE of the field (value <-> room), shifts only:
    room(v) = (d0..d5, slot)   d_l = (v >> (14-2l)) & 3 ,  slot = v & 15
A room is only ON/OFF. Nodes that are not on an occupied path are NEVER CREATED (brackets in your drawing).
Created cost = 4 bits per created upper node + 16 bits per created leaf room.
Payload is a plain array in ascending-room order; payload of a room = array[rank(room)]."""
import math
import numpy as np

DEPTH = 6
rng = np.random.default_rng(0)


def room(v):
    return tuple((v >> (14 - 2 * l)) & 3 for l in range(DEPTH)) + (v & 15,)

def unroom(r):
    v = 0
    for d in r[:DEPTH]: v = (v << 2) | d
    return (v << 4) | r[DEPTH]

def build(S):
    leaves = {}
    for v in S: leaves[v >> 4] = leaves.get(v >> 4, 0) | (1 << (v & 15))
    up = [None] * DEPTH; cur = set(leaves)
    for l in range(DEPTH - 1, -1, -1):
        d = {}
        for c in cur: d[c >> 2] = d.get(c >> 2, 0) | (1 << (c & 3))
        up[l] = d; cur = set(d)
    return up, leaves

def decode(up, leaves):
    """walk down ONLY through created nodes; returns values and the number of nibbles read"""
    nodes, reads = [0], 0
    for l in range(DEPTH):
        nxt = []
        for n in nodes:
            m = up[l][n]; reads += 1
            nxt += [n * 4 + c for c in range(4) if m >> c & 1]
        nodes = nxt
    out = []
    for b in nodes:
        m = leaves[b]; reads += 1
        out += [(b << 4) | s for s in range(16) if m >> s & 1]
    return out, reads, set(nodes) == set(leaves)

def bits(up, leaves):
    return 4 * sum(len(d) for d in up) + 16 * len(leaves)

def make_rank(leaves):
    ids = np.array(sorted(leaves)); pc = np.array([bin(leaves[i]).count("1") for i in ids]); cs = np.concatenate([[0], np.cumsum(pc)])
    def rank(v):
        b, s = v >> 4, v & 15; k = int(np.searchsorted(ids, b))
        return int(cs[k]) + bin(leaves[b] & ((1 << s) - 1)).count("1")
    return rank

def log2_comb(n, k):
    return (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)) / math.log(2)

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}"); return bool(cond)


def main():
    ok = True
    print("T1 the field rule: value -> room -> value for all 65,536 values; one value alone")
    ok &= P("room() is a bijection onto 65,536 rooms", all(unroom(room(v)) == v for v in range(1 << 16)) and len({room(v) for v in range(1 << 16)}) == 1 << 16)
    good = 0
    for v in range(1 << 16):
        up, lv = build({v}); out, _, c = decode(up, lv); good += (out == [v]) and c
    ok &= P("single value: build -> decode exact for every value", good == 1 << 16, f"{good}/65536")
    up, lv = build({0x1234}); print(f"   0x1234 -> room {room(0x1234)}; created bits = {bits(up, lv)} (6 nibbles x 4 + one 16-slot room) vs 16 for the plain address")

    print("T2 many occupants: set of values -> structure -> same set (walk only created nodes)")
    for k in (2, 8, 64, 512, 4096, 32768):
        S = set(rng.choice(1 << 16, k, replace=False).tolist()); up, lv = build(S); out, _, c = decode(up, lv)
        ok &= P(f"k={k}: decode == sorted set, walk reaches exactly the created leaf rooms", out == sorted(S) and c)

    print("T3 payload lives elsewhere: array in room order, found by rank")
    S = sorted(rng.choice(1 << 16, 1000, replace=False).tolist()); pay = {v: rng.integers(0, 2 ** 32) for v in S}
    arr = [pay[v] for v in S]; up, lv = build(set(S)); rank = make_rank(lv)
    ok &= P("payload[rank(room)] returns the right value for all 1000 rooms", all(arr[rank(v)] == pay[v] for v in S))

    print("T4 'remember only the last room' for a SET")
    last = 115; sets = [build({x, last}) for x in range(last)]
    keys = {tuple(sorted(l.items())) for _, l in sets}
    ok &= P(f"{last} different 2-sets all end in the same last room {last} and all differ", len(keys) == last, "-> last room alone cannot tell them apart")
    up, lv = build([5, 5, 9]); out, _, _ = decode(up, lv)
    ok &= P("duplicates are lost: a room is ON/OFF, [5,5,9] decodes to 2 items", out == [5, 9])

    print("T5 size in bits. created = 4 b per created upper node + 16 b per created leaf room")
    print(f"   {'k':>6} {'pattern':>10} | {'created':>8} {'raw list':>9} {'bitmap':>7} {'ideal*':>8} | {'created/raw':>11} {'1111 uppers':>11}")
    for pat in ("uniform", "clustered"):
        for k in (1, 2, 8, 64, 512, 4096, 32768):
            if pat == "uniform": S = set(rng.choice(1 << 16, k, replace=False).tolist())
            else:
                w = min(1 << 16, 2 * k + 16); st = int(rng.integers(0, (1 << 16) - w + 1)); S = set((st + rng.choice(w, k, replace=False)).tolist())
            up, lv = build(S); nb = bits(up, lv); tot = sum(len(d) for d in up); f = sum(1 for d in up for m in d.values() if m == 15)
            print(f"   {k:6d} {pat:>10} | {nb:8d} {16*k:9d} {65536:7d} {log2_comb(65536, k):8.0f} | {nb/(16*k):11.2f} {f/tot*100:10.0f}%")
    print("   *ideal = log2 C(65536,k): lower bound for an UNSTRUCTURED set; clustered sets carry less information, so they can beat it")
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__":
    main()
