"""kernel_multilevel_probe.py -- the 2-axis kernel generalised to every level.

Level 1 (already measured): 144x144 axis averaging splits a block into
    row/col constants (287 dims)  +  residual (20449 = 143^2 dims).

Multi-level: reshape to 12^4 = 4x4x3x3 (the metatron/tower split) and do the
ANOVA (Moebius) decomposition over the 4 axes. The 16 components
    C_S = prod_{i in S}(I - M_i) prod_{i not in S} M_i   (M_i = mean over axis i)
are orthogonal, sum back to the block exactly, and each has dimension
    dim C_S = 11^|S|     (an axis with 12 levels contributes 11 when included)
so the split of 20736 is fixed by the axis split alone:
    1 + 4*11 + 6*121 + 4*1331 + 1*14641 = 20736
The 4-way term (14641) is invisible to every 1-, 2- and 3-axis marginal: it is
the multi-level analogue of the 2-axis residual.

Measured on real weights and on a random control: energy fraction and
structure (top-10 singular energy) per component.

Read-only on the GGUF.
"""
import mmap
import sys

import numpy as np

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0] + "/probes")
from kernel_structure_probe import F16, F32, Q8_0, SIDE, read_gguf_index, read_rows

GGUF_PATH = sys.argv[1] if len(sys.argv) > 1 else r"I:/models/nomic-embed-text-v2-moe.f16.gguf"
AXES = tuple(int(x) for x in sys.argv[2].split("x")) if len(sys.argv) > 2 else (12, 12, 12, 12)


def mean_axis(a, axis):
    return a.mean(axis=axis, keepdims=True)


def anova(a):
    """Return {subset bitmask: component} for an n-D array, exactly summing back.

    Components come back in compact (keepdims) form, so a component's squared
    norm in the full space is its compact norm times the number of cells it is
    broadcast over: mult = a.size // c.size.
    """
    comps = {}
    n_ax = a.ndim
    for mask in range(1 << n_ax):
        c = a
        for ax in range(n_ax):
            if mask >> ax & 1:
                c = c - mean_axis(c, ax)     # (I - M)
        for ax in range(n_ax):
            if not (mask >> ax & 1):
                c = mean_axis(c, ax)         # M
        comps[mask] = c
    return comps


def full_energy(c, total_size):
    return float((c ** 2).sum()) * (total_size // c.size)


def top_energy(a, k=10):
    m = a.reshape(a.shape[0], -1)
    if min(m.shape) < 2:
        return 0.0
    s = np.linalg.svd(m, compute_uv=False)
    return float((s[:k] ** 2).sum() / (s ** 2).sum())


def report(label, block, axes):
    a = block.reshape(axes)
    comps = anova(a)
    tot = float((a ** 2).sum())
    print("\n%s  (std %.5f)" % (label, block.std()))
    if len(axes) > 6:
        # too many subsets to print one by one: aggregate by order, then top subsets
        byorder = {}
        for mask, c in comps.items():
            byorder.setdefault(bin(mask).count("1"), []).append((full_energy(c, a.size), mask))
        print("%-8s %8s %10s %10s" % ("order", "dim", "energy%", "dim%"))
        for k in sorted(byorder):
            e = sum(x[0] for x in byorder[k])
            dims = sum(int(np.prod([(n - 1) if (m >> i & 1) else 1
                                   for i, n in enumerate(axes)])) for _, m in byorder[k])
            print("%-8d %8d %10.3f %10.3f" % (k, dims, 100 * e / tot, 100 * dims / a.size))
        top = sorted((x for x in comps.items()), key=lambda kv: -float((kv[1] ** 2).sum()))[:6]
        print("top subsets by energy:")
        for mask, c in top:
            dim = int(np.prod([(n - 1) if (mask >> i & 1) else 1 for i, n in enumerate(axes)]))
            name = "".join(str(axes[i]) for i in range(len(axes)) if mask >> i & 1) or "-"
            print("   %-24s dim %6d  energy %8.3f%%" % (name, dim, 100 * float((c ** 2).sum()) / tot))
        print("sum of components == block: %.2e" % abs(sum(comps.values()) - a).max())
    else:
        print("%-14s %6s %8s %10s %8s" % ("subset", "dim", "energy%", "top10", "std"))
        for mask in sorted(comps, key=lambda m: (bin(m).count("1"), m)):
            c = comps[mask]
            e = float((c ** 2).sum())
            name = "".join("wxyz"[i] for i in range(len(axes)) if mask >> i & 1) or "-"
            dim = 1
            for i, n in enumerate(axes):
                if mask >> i & 1:
                    dim *= n - 1
            print("%-14s %6d %8.3f %10.3f %8.4f"
                  % (name, dim, 100 * e / tot, top_energy(c), c.std()))
        print("sum of components == block: %.2e" % abs(sum(comps.values()) - a).max())

    full = (1 << len(axes)) - 1
    inter = comps[full]
    idim = 1
    for n in axes:
        idim *= n - 1
    print("%d-way interaction: dim %d (%.1f%% of space), energy %.2f%%"
          % (len(axes), idim, 100 * idim / a.size, 100 * float((inter ** 2).sum()) / tot))
    r = block - block.mean(1, keepdims=True) - block.mean(0, keepdims=True) + block.mean()
    print("2-axis (144x144) residual: dim %d (%.1f%%), energy %.2f%%"
          % (r.size, 100 * r.size / block.size, 100 * float((r ** 2).sum()) / tot))
    return comps


def main():
    f, tensors, data_start = read_gguf_index(GGUF_PATH)
    mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    rng = np.random.default_rng(0)
    blocks = []
    for name, dims, ttype, off in tensors:
        shape = tuple(reversed(dims))
        if ttype in (F16, F32, Q8_0) and len(shape) >= 2 and shape[-1] >= SIDE:
            rows = read_rows(mm, shape, ttype, off, data_start, SIDE)
            if rows is not None and rows.shape[0] >= SIDE:
                blocks.append(("%s %s" % (name, "x".join(map(str, shape))),
                               rows[:SIDE, :SIDE].astype(np.float64)))
            if len(blocks) == 3:
                break
    if not blocks:
        raise SystemExit("no carrier")
    print("axis split: %s = %d = 144x144" % ("x".join(map(str, AXES)), int(np.prod(AXES))))
    print("axes: %d, each axis contributes (n-1) when included" % len(AXES))

    for name, b in blocks:
        report(name, b, AXES)
    report("[control] gaussian random", rng.standard_normal((SIDE, SIDE)), AXES)


if __name__ == "__main__":
    main()
