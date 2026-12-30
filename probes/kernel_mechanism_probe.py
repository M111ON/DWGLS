"""kernel_mechanism_probe.py -- can we reverse-engineer the kernel mechanism by writing known data?

Method: take a real 144x144 block, embed a KNOWN message into its kernel,
read it back, and measure what the mechanism preserves, distorts or loses.

The mechanism is the axis-averaging projection
    P(A) = A - rowmean(A) - colmean(A) + grandmean(A)
Properties this probe tests:
  1. exactness   : P is idempotent, so P(A + K) = P(A) + K for kernel-valued K
  2. blindness   : two blocks with the same kernel are indistinguishable to P
  3. capacity    : how many bits survive f16 rounding of the carrier
  4. naive write : what happens when someone writes into cells without knowing P

Read-only on the GGUF.
"""
import mmap
import struct
import sys

import numpy as np

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0] + "/probes")
from kernel_structure_probe import (F16, F32, Q8_0, SIDE, read_gguf_index, read_rows)

GGUF_PATH = sys.argv[1] if len(sys.argv) > 1 else r"I:/models/nomic-embed-text-v2-moe.f16.gguf"
RNG = np.random.default_rng(7)


def P(a):
    return a - a.mean(axis=1, keepdims=True) - a.mean(axis=0, keepdims=True) + a.mean()


def bits_to_msg(bits):
    """BPSK: bit 0 -> -1, bit 1 -> +1, laid row-major over the grid."""
    m = np.zeros(SIDE * SIDE, dtype=np.float64)
    m[:len(bits)] = np.where(np.asarray(bits) > 0, 1.0, -1.0)
    return m.reshape(SIDE, SIDE)


def msg_to_bits(k, n):
    return (k.ravel()[:n] > 0).astype(np.uint8)


def embed(a, target, amp):
    """A' = A + (target - P(A))/amp  ... solve for the carrier so P(A') == target."""
    return a + (target - P(a)) * 1.0


def main():
    f, tensors, data_start = read_gguf_index(GGUF_PATH)
    mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    base = None
    for name, dims, ttype, off in tensors:
        shape = tuple(reversed(dims))
        if ttype in (F16, F32, Q8_0) and len(shape) >= 2 and shape[-1] >= SIDE:
            rows = read_rows(mm, shape, ttype, off, data_start, SIDE)
            if rows is not None and rows.shape[0] >= SIDE:
                base = rows[:SIDE, :SIDE].astype(np.float64)
                print("carrier block: %s %s" % (name, "x".join(map(str, shape))))
                break
    if base is None:
        raise SystemExit("no carrier")
    sigma = base.std()
    print("carrier std %.5f  kernel dim %d" % (sigma, (SIDE - 1) ** 2))

    # 1) exactness: is P(a + K) == P(a) + K for kernel-valued K?
    K = P(RNG.standard_normal((SIDE, SIDE)))
    err = np.abs(P(base + K) - (P(base) + K)).max()
    print("\n1) exactness  max|P(A+K) - (P(A)+K)| = %.2e  (K kernel-valued: %.2e)"
          % (err, np.abs(P(K) - K).max()))

    # 2) blindness: same kernel, different blocks -> P cannot tell them apart
    other = base + RNG.standard_normal((SIDE, SIDE)) * 0.0
    other = base.copy()
    other[0, :] += 3.0            # change a whole row ...
    other[:, 0] -= 3.0            # ... and a whole column the same amount
    other += 1.5                 # global shift
    print("2) blindness  max|P(other) - P(base)| = %.2e  while max|other-base| = %.3f"
          % (np.abs(P(other) - P(base)).max(), np.abs(other - base).max()))

    # 3) capacity through f16 rounding
    print("\n3) capacity - random bits embedded, cast to f16, read back")
    print("%8s %10s %10s %10s" % ("bits", "bit err", "BER", "SNR dB"))
    for nbits in (16, 64, 256, 1024, 4096, 8192, 16384):
        bits = RNG.integers(0, 2, nbits)
        target = bits_to_msg(bits) * sigma
        a2 = embed(base, target, 1.0)
        a16 = a2.astype(np.float16).astype(np.float64)   # the carrier is f16
        back = msg_to_bits(P(a16), nbits)
        ber = float((back != bits).mean())
        noise = np.abs(P(a16) - target).ravel()[:nbits].std()
        snr = 20 * np.log10(sigma / noise) if noise else float("inf")
        print("%8d %10d %10.4f %10.1f" % (nbits, int((back != bits).sum()), ber, snr))

    # 4) naive write vs exact write: the message must live in kernel coordinates
    print("\n4) write strategies - message placed, then read with P")
    raw = bits_to_msg(RNG.integers(0, 2, 1024)) * sigma
    balanced = P(raw)                       # kernel-valued version of the same message

    naive = base.copy()
    naive += raw                           # straight into the cells, unbalanced
    rec_naive = msg_to_bits(P(naive) - P(base), 1024)
    print("   naive  (unbalanced) BER = %.4f" % float((rec_naive != (raw.ravel()[:1024] > 0)).mean()))

    exact = base + (balanced - P(base))     # solve for the carrier
    rec_exact = msg_to_bits(P(exact), 1024)  # the carrier already holds `balanced`
    print("   solved (kernel-valued) BER = %.4f  exact fit %.2e"
          % (float((rec_exact != (balanced.ravel()[:1024] > 0)).mean()),
             np.abs(P(exact) - balanced).max()))

    # 5) push capacity to the full kernel
    print("\n5) capacity limit - full kernel size %d cells" % ((SIDE - 1) ** 2))
    print("%8s %10s %10s" % ("bits", "bit err", "BER"))
    for nbits in (16384, 20000, 20449):
        bits = RNG.integers(0, 2, nbits)
        target = P(bits_to_msg(bits) * sigma)
        a16 = (base + (target - P(base))).astype(np.float16).astype(np.float64)
        back = msg_to_bits(P(a16), nbits)
        print("%8d %10d %10.4f" % (nbits, int((back != bits).sum()), float((back != bits).mean())))


if __name__ == "__main__":
    main()
