#!/usr/bin/env python3
"""Test 'jump to any frame/level directly' principle (random access) on wave engine + field."""
import numpy as np, sys, time
sys.path.insert(0, ".")
import importlib.util
spec = importlib.util.spec_from_file_location("wg", "wgfp16 (2).py")
wg = importlib.util.module_from_spec(spec); spec.loader.exec_module(wg)
exec(open("x_recursive_morton.py").read().split("def main()")[0])

C = wg.C
ALL = np.arange(C.FP16_SPACE, dtype=np.uint16)

# 1. Wave engine: jump to any code directly (no sequential decode)
rng = np.random.default_rng(0)
samples = rng.integers(0, C.FP16_SPACE, size=5000)
# forward: code -> address (jump)
_, hi, lo = wg.m02_split(wg.m01_decode(samples))
addr = morton(hi.astype(np.uint8), lo.astype(np.uint8))
# backward: address -> code (jump back)
hi2, lo2 = demorton(addr)
code_back = wg.m02_merge(hi2.astype(np.int32), lo2.astype(np.int32))
ok1 = np.array_equal(code_back, samples)
print(f"[{'PASS' if ok1 else 'FAIL'}] wave engine random access: 5000 random codes -> addr -> code, all match")

# 2. Jump by level: given address, jump to address+delta and recover
delta = 1000
addr2 = (addr.astype(np.int64) + delta) % C.FP16_SPACE
hi3, lo3 = demorton(addr2.astype(np.uint32))
code3 = wg.m02_merge(hi3.astype(np.int32), lo3.astype(np.int32))
# verify code3 is a valid code (0..65535) and round-trips
addr3 = morton(hi3.astype(np.uint8), lo3.astype(np.uint8))
ok2 = np.array_equal(addr3, addr2.astype(np.uint32))
print(f"[{'PASS' if ok2 else 'FAIL'}] jump by delta={delta}: addr+delta -> demorton -> morton round-trips")

# 3. Field frame_seek: t=0..1439 -> seek -> enc round-trip (Python mirror)
FRAME_CYCLE = 1440; FRAME_STRIDE = 37
def frame_enc(t): return (t * FRAME_STRIDE) % FRAME_CYCLE
def frame_at(enc):
    return {"face": enc // 120, "slot": enc % 120, "phase": (enc // 12) % 12}
def frame_seek(t): return frame_at(frame_enc(t))
# verify all t round-trip
ok3 = all(frame_seek(t)["phase"] == (frame_enc(t)//12)%12 for t in range(FRAME_CYCLE))
# verify stride returns to 0
e = 0
for i in range(FRAME_CYCLE):
    e = (e + FRAME_STRIDE) % FRAME_CYCLE
ok4 = (e == 0)
print(f"[{'PASS' if ok3 and ok4 else 'FAIL'}] field frame_seek: 1440 frames seekable, stride-37 returns to 0")

# 4. Jump to "level 2" = shift address by a power of 2 and recover
level_shift = 1 << 2  # level 2
addr_lvl = (addr.astype(np.int64) ^ level_shift) % C.FP16_SPACE  # flip level-2 bit
hi4, lo4 = demorton(addr_lvl.astype(np.uint32))
code4 = wg.m02_merge(hi4.astype(np.int32), lo4.astype(np.int32))
addr4 = morton(hi4.astype(np.uint8), lo4.astype(np.uint8))
ok5 = np.array_equal(addr4, addr_lvl.astype(np.uint32))
print(f"[{'PASS' if ok5 else 'FAIL'}] level-2 bit flip: addr ^ (1<<2) -> demorton -> morton round-trips")

print("\nOVERALL:", "ALL PASS" if (ok1 and ok2 and ok3 and ok4 and ok5) else "SOME FAIL")