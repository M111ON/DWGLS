"""code entropy of one Q8_0 tensor - the honest floor the beam scheme must beat."""
import struct
import math
import collections
import sys

sys.path.insert(0, r"experiments\beam-revival-2026-09-30")
srctext = open(r"experiments\beam-revival-2026-09-30\beam_roundtrip.py").read().split("total_bits = 0")[0]
ns = {}
exec(srctext, ns)
codes = ns["codes"]
cnt = collections.Counter(codes)
H = -sum(c / len(codes) * math.log2(c / len(codes)) for c in cnt.values())
print(f"weights: {len(codes)}  code entropy: {H:.2f} bits/weight (raw 8)")
