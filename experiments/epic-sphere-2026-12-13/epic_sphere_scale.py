#!/usr/bin/env python3
"""Scale law: (128s)(162s) = (144s)^2 = 20736 s^2.

Checks how the address map behaves as the scale grows:
  capacity  = n^2 with n = 144 s
  max error = angular radius of the pole cap  ~ sqrt(2/n)  (NOT 1/n)
  prime basis of s must stay inside {2,3}.
"""
import math
import numpy as np

from epic_sphere_addr import encode, decode

rng = np.random.default_rng(7)
p = rng.normal(size=(200000, 3))
p /= np.linalg.norm(p, axis=1, keepdims=True)


def primes_of(s):
    out, f = [], s
    for q in (2, 3, 5, 7, 11, 13):
        while f % q == 0:
            out.append(q)
            f //= q
    if f > 1:
        out.append(f)
    return out


print(f"{'s':>3} {'n=144s':>7} {'cells':>11} {'mean_err':>9} {'max_err':>8} "
      f"{'sqrt(2/n)':>10}  prime basis")
for s in (1, 2, 3, 4, 6, 8, 10, 12):
    n = 144 * s
    idx = encode(p, n=n)
    c = decode(idx, n=n)
    ang = np.degrees(np.arccos(np.clip(np.sum(p * c, axis=1), -1, 1)))
    pr = primes_of(s)
    fence = "" if set(pr) <= {2, 3} else "  <- FENCE (5 or 7 appears)"
    print(f"{s:>3} {n:>7} {n * n:>11} {ang.mean():>9.4f} {ang.max():>8.4f} "
          f"{math.degrees(math.sqrt(2 / n)):>10.4f}  {pr}{fence}")

# hybrid cost: how many bits per direction does an address buy?
print()
for s in (1, 10):
    n = 144 * s
    print(f"s={s:>2}: one direction costs log2(n^2) = {math.log2(n * n):.2f} bits "
          f"(quantisation error ~ {math.degrees(math.sqrt(2 / n)):.3f} deg at the pole)")
