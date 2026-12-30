"""split_compare_probe.py -- does a 128x162 split beat 144x144 on REAL Qwen tensors?

Same 20736 values, different axis split. For a 2-axis split n1 x n2:
    projection kernel dim = n1 + n2 - 1
    interaction (hidden) dim = (n1-1)(n2-1)
so the two metrics move in OPPOSITE directions as the split gets lopsided.
This probe measures both on real weights, plus the practical test: how many
bits survive f16 rounding when written into the interaction space.

Metrics per split
  1. kernel dim / interaction dim (pure algebra)
  2. energy fraction in the interaction component (real data)
  3. structure: top-10 singular energy of the interaction component
  4. capacity: embed random bits, cast to f16, read back, report BER / SNR

Read-only on the GGUF.
"""
import mmap
import sys

import numpy as np

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0] + "/probes")
from kernel_structure_probe import F16, F32, Q8_0, read_gguf_index, read_rows

GGUF_PATH = sys.argv[1] if len(sys.argv) > 1 else r"I:/model/Qwen3-0.6B-Q8_0.gguf"
SPLITS = [(144, 144), (128, 162), (81, 256), (108, 192), (64, 324)]
N = 20736
RNG = np.random.default_rng(11)


def P2(a):
    return a - a.mean(axis=1, keepdims=True) - a.mean(axis=0, keepdims=True) + a.mean()


def top_energy(a, k=10):
    s = np.linalg.svd(a, compute_uv=False)
    return float((s[:k] ** 2).sum() / (s ** 2).sum())


def main():
    f, tensors, data_start = read_gguf_index(GGUF_PATH)
    mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    window = None
    label = None
    for name, dims, ttype, off in tensors:
        shape = tuple(reversed(dims))
        if ttype in (F16, F32, Q8_0) and len(shape) >= 2 and shape[-1] >= 324:
            nrows = int(np.ceil(N / shape[-1]))
            rows = read_rows(mm, shape, ttype, off, data_start, nrows)
            if rows is not None and rows.size >= N:
                window = rows.ravel()[:N].astype(np.float64)
                label = "%s %s" % (name, "x".join(map(str, shape)))
                break
    if window is None:
        raise SystemExit("no tensor wide enough")
    print("carrier: %s   %d values" % (label, window.size))
    sigma = window.std()
    print("value std %.5f\n" % sigma)

    print("%-10s %8s %8s %8s %8s %8s %8s %8s"
          % ("split", "kernel", "hidden", "hid%", "energy%", "top10", "BER", "SNR dB"))
    for s in SPLITS:
        if s[0] * s[1] != N:
            continue
        a = window.reshape(s)
        k = P2(a)
        hid = (s[0] - 1) * (s[1] - 1)
        tot = float((a ** 2).sum())
        e = float((k ** 2).sum())
        # capacity: BPSK bits over the interaction space, then f16 rounding
        bits = RNG.integers(0, 2, hid)
        target = np.zeros(s[0] * s[1])
        target[:hid] = np.where(bits > 0, 1.0, -1.0) * sigma
        t = P2(target.reshape(s))
        carrier = (a + (t - P2(a))).astype(np.float16).astype(np.float64)
        rec = P2(carrier).ravel()[:hid]
        got = (rec > 0).astype(int)
        ber = float((got != bits).mean())
        noise = (P2(carrier - (a + (t - P2(a))))).ravel()[:hid].std()
        snr = 20 * np.log10(sigma / noise) if noise else float("inf")
        print("%-10s %8d %8d %7.2f%% %7.2f%% %8.3f %8.4f %8.1f"
              % ("%dx%d" % s, s[0] + s[1] - 1, hid, 100 * hid / N, 100 * e / tot,
                 top_energy(k), ber, snr))

    # multi-level: how many bits per cell before f16 rounding breaks each split?
    print("\nbits per cell sweep (BER, mean over 3 seeds)")
    print("%-10s %10s" % ("split", "  ".join("%2db" % b for b in (2, 3, 4, 5, 6, 7, 8))))
    for s in SPLITS:
        if s[0] * s[1] != N:
            continue
        a = window.reshape(s)
        hid = (s[0] - 1) * (s[1] - 1)
        cells = np.zeros(s)
        cells.ravel()[:hid] = 1.0
        sel = P2(cells).ravel()[:hid] > 0.5      # interaction coordinates
        row = []
        for bpc in (2, 3, 4, 5, 6, 7, 8):
            bers = []
            for seed in range(3):
                r = np.random.default_rng(seed)
                levels = 2 ** bpc
                sym = r.integers(0, levels, hid)
                amp = np.linspace(-2, 2, levels)[sym] * sigma
                target = np.zeros(s[0] * s[1])
                target[:hid] = amp
                t = P2(target.reshape(s))
                carrier = (a + (t - P2(a))).astype(np.float16).astype(np.float64)
                rec = P2(carrier).ravel()[:hid]
                # nearest level
                idx = np.clip(np.round((rec / sigma + 2) / 4 * (levels - 1)), 0, levels - 1).astype(int)
                bers.append(float((idx != sym).mean()))
            row.append("%.3f" % np.mean(bers))
        print("%-10s %s" % ("%dx%d" % s, "  ".join(row)))


if __name__ == "__main__":
    main()
