#!/usr/bin/env python3
"""Extended tests for recursive Morton address engine."""
import numpy as np, time, sys
sys.path.insert(0, ".")
import importlib.util
spec = importlib.util.spec_from_file_location("wg", "wgfp16 (2).py")
wg = importlib.util.module_from_spec(spec); spec.loader.exec_module(wg)
C = wg.C
exec(open("x_recursive_morton.py").read().split("def main()")[0])

ALL = np.arange(C.FP16_SPACE, dtype=np.uint16)
_, hi, lo = wg.m02_split(wg.m01_decode(ALL))
hi = hi.astype(np.uint8); lo = lo.astype(np.uint8)
addr = morton(hi, lo)
s, k, p = wg.m03_relation(hi.astype(np.int32), lo.astype(np.int32))
w = wg.m06_wave(s, k, p)

ok_all = True

# 1. Determinism
w2 = wg.m06_wave(s, k, p)
ok_all &= np.array_equal(w, w2)
print("[PASS]" if np.array_equal(w,w2) else "[FAIL]", "deterministic encode (2nd run identical)")

# 2. Waveform collisions = 0
uniq = len(np.unique(np.ascontiguousarray(w).reshape(len(w), -1).view(f"V{w.shape[1]*4}")))
print("[PASS]" if uniq == C.FP16_SPACE else "[FAIL]", f"waveform collisions = 0 (unique={uniq})")
ok_all &= uniq == C.FP16_SPACE

# 3. Tamper detection
wt = w.copy(); wt[1234, 5, 0] += 1
_, _, _, okt = wg.m08_inverse_wave(wt)
tamper_ok = (not okt[1234]) and okt.sum() == C.FP16_SPACE - 1
print("[PASS]" if tamper_ok else "[FAIL]", "tamper detected by validator")
ok_all &= tamper_ok

# 4. Address-only storage round-trip (2 bytes/code)
stored = addr.astype(np.uint16)  # 2 bytes
hi_r, lo_r = demorton(stored.astype(np.uint32))
code_back = wg.m02_merge(hi_r.astype(np.int32), lo_r.astype(np.int32))
addr_only_ok = np.array_equal(code_back, ALL)
print("[PASS]" if addr_only_ok else "[FAIL]", "address-only storage round-trip 65536/65536")
ok_all &= addr_only_ok

# 5. Noise tolerance (first 4096 codes)
rng = np.random.default_rng(0)
sub = ALL[:4096]
_, hi_s, lo_s = wg.m02_split(wg.m01_decode(sub))
hi_s = hi_s.astype(np.uint8); lo_s = lo_s.astype(np.uint8)
s_s, k_s, p_s = wg.m03_relation(hi_s.astype(np.int32), lo_s.astype(np.int32))
ws = wg.m06_wave(s_s, k_s, p_s)
for amp in (0, 128, 512, 1024):
    noisy = ws + (rng.integers(-amp, amp+1, ws.shape) if amp else 0)
    s_n, k_n, p_n, ok_n = wg.m08_inverse_wave(noisy)
    hi_n, lo_n = wg.m03_inverse(s_n, k_n, p_n)
    dec_n = wg.m02_merge(hi_n, lo_n)
    ok_dec = np.array_equal(dec_n, sub)
    print(f"   noise +-{amp:5d}: {'PASS' if ok_dec else 'FAIL'} ({np.mean(dec_n==sub)*100:.1f}% success)")

# 6. Full encode/decode timing
t0 = time.perf_counter()
for _ in range(5):
    a = morton(hi, lo)
t_enc = (time.perf_counter()-t0)/5
t0 = time.perf_counter()
for _ in range(5):
    h2, l2 = demorton(a)
t_dec = (time.perf_counter()-t0)/5
print(f"   encode {t_enc*1e3:.2f} ms | decode {t_dec*1e3:.2f} ms (65536 codes)")

print("\nOVERALL:", "ALL PASS" if ok_all else "SOME FAIL")