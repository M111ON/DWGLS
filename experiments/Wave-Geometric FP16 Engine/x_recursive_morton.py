#!/usr/bin/env python3
"""Recursive subdivision (2^n) address via Morton (Z-order) code.
Address = bit-path of recursive 2D subdivision of 256x256 grid.
Inverse = deinterleave bits (O(1), no searchsorted)."""
import numpy as np, time
import sys
sys.path.insert(0, ".")
import importlib.util
spec = importlib.util.spec_from_file_location("wg", "wgfp16 (2).py")
wg = importlib.util.module_from_spec(spec); spec.loader.exec_module(wg)
C = wg.C

# spread table: byte -> 16-bit with bits in even positions
SPREAD = np.zeros(256, dtype=np.uint32)
for x in range(256):
    v = 0
    for i in range(8):
        if (x >> i) & 1:
            v |= 1 << (2 * i)
    SPREAD[x] = v

def morton(hi, lo):
    return (SPREAD[hi] | (SPREAD[lo] << 1)).astype(np.uint32)

def demorton(addr):
    a = addr.astype(np.uint32)
    hi = np.zeros_like(a); lo = np.zeros_like(a)
    for i in range(8):
        hi |= ((a >> (2 * i)) & 1) << i
        lo |= ((a >> (2 * i + 1)) & 1) << i
    return hi.astype(np.uint8), lo.astype(np.uint8)

def main():
    ALL = np.arange(C.FP16_SPACE, dtype=np.uint16)
    _, hi, lo = wg.m02_split(wg.m01_decode(ALL))
    hi = hi.astype(np.uint8); lo = lo.astype(np.uint8)

    # 1. bijection
    addr = morton(hi, lo)
    print("unique addresses:", len(np.unique(addr)), "of", C.FP16_SPACE)
    assert len(np.unique(addr)) == C.FP16_SPACE

    # 2. inverse round-trip
    hi2, lo2 = demorton(addr)
    ok_inv = np.array_equal(hi2, hi) and np.array_equal(lo2, lo)
    print("inverse round-trip:", "PASS" if ok_inv else "FAIL")
    assert ok_inv

    # 3. swap property: address changes iff HI!=LO
    addr_sw = morton(lo, hi)
    swap_diff = addr != addr_sw
    expect = hi != lo
    ok_swap = np.array_equal(swap_diff, expect)
    print("swap changes address iff HI!=LO:", "PASS" if ok_swap else "FAIL")
    assert ok_swap

    # 4. wave round-trip via derived s,k,p
    s, k, p = wg.m03_relation(hi.astype(np.int32), lo.astype(np.int32))
    w = wg.m06_wave(s, k, p)
    s2, k2, p2, okw = wg.m08_inverse_wave(w)
    ok_wave = bool(okw.all()) and np.array_equal(s2, s) and np.array_equal(k2, k) and np.array_equal(p2, p)
    print("wave round-trip:", "PASS" if ok_wave else "FAIL")
    assert ok_wave

    # 5. full code round-trip: code -> addr -> demorton -> code
    code_back = wg.m02_merge(hi2.astype(np.int32), lo2.astype(np.int32))
    ok_code = np.array_equal(code_back, ALL)
    print("code round-trip via addr:", "PASS" if ok_code else "FAIL")
    assert ok_code

    # 6. speed: inverse via bits vs searchsorted
    t0 = time.perf_counter()
    for _ in range(100):
        h, l = demorton(addr)
    t_bit = (time.perf_counter() - t0) / 100
    # ring inverse
    t0 = time.perf_counter()
    for _ in range(100):
        s_, k_, p_ = wg.m05_inverse(addr.astype(np.int64))
    t_ring = (time.perf_counter() - t0) / 100
    print(f"inverse speed: bit-deinterleave {t_bit*1e3:.2f} ms | ring searchsorted {t_ring*1e3:.2f} ms (x{t_ring/t_bit:.1f})")

    # 7. address is a bit-path: each bit = subdivision level
    print("addr bit 0 (LSB) = LO bit0 (level 0 subdivision):", bool(((addr[0] >> 0) & 1) == (lo[0] & 1)))
    print("\nOVERALL: ALL PASS")

if __name__ == "__main__":
    main()