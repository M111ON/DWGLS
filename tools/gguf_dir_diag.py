#!/usr/bin/env python3
"""Tensor direction health check on the 20736 epic-sphere address.

Flags a tensor whose direction set is clumped: chi2/df ~ 1 is uniform over S^2,
>> 1 is clumped. The mean over random rotations separates a frame artifact
(axis-aligned sparsity) from real structure.

The address and the statistics live in
  experiments/epic-sphere-2026-12-13/epic_sphere_diag.py
and this tool reuses them instead of keeping a second copy.

Usage:
  python tools/gguf_dir_diag.py MODEL.gguf [name-substring] [samples]
  python tools/gguf_dir_diag.py MODEL.gguf --json
  python tools/gguf_dir_diag.py --selftest
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXP = ROOT / "experiments" / "epic-sphere-2026-12-13"
sys.path.insert(0, str(EXP))

from epic_sphere_diag import (  # noqa: E402
    MAX_CELL, random_rotation, rot_stats, stats, verdict,
)


def sample_directions(a, n, rng):
    import numpy as np
    f = np.asarray(a, dtype=np.float64).ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    if len(f) > n:
        f = f[rng.choice(len(f), n, replace=False)]
    nrm = np.linalg.norm(f, axis=1)
    return f[nrm > 1e-12] / nrm[nrm > 1e-12, None]


def run(path, pattern="", samples=200_000, limit=16):
    import numpy as np
    from gguf import GGUFReader
    from epic_sphere_tensor import tensor_array

    reader = GGUFReader(path)
    tensors = [t for t in reader.tensors if pattern in t.name]
    tensors.sort(key=lambda t: -int(np.prod(t.shape)))
    rng = np.random.default_rng(5)
    rows = []
    for t in tensors[:limit]:
        v = sample_directions(tensor_array(t), samples, rng)
        if len(v) < 1000:
            continue
        b, h, mx, hit = stats(v)
        r = rot_stats(v, rng)
        rows.append({
            "tensor": t.name,
            "type": getattr(t.tensor_type, "name", str(t.tensor_type)),
            "shape": [int(x) for x in t.shape],
            "n": int(len(v)),
            "chi2_df": round(float(b), 4),
            "rot_mean": round(float(r), 4),
            "entropy_bits": round(float(h), 4),
            "max_cell": int(mx),
            "cells_hit": int(hit),
            "verdict": verdict(b, r),
        })
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", nargs="?")
    ap.add_argument("pattern", nargs="?", default="")
    ap.add_argument("samples", nargs="?", type=int, default=200_000)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--limit", type=int, default=16)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest or not a.model:
        from epic_sphere_diag import selftest
        return selftest()

    rows = run(a.model, a.pattern, a.samples, a.limit)
    if a.json:
        print(json.dumps(rows, indent=2))
        return 0
    import math
    print(f"{pathlib.Path(a.model).name} · address {MAX_CELL} cells "
          f"({math.log2(MAX_CELL):.2f} bits max)")
    print(f"  {'tensor':>34} {'type':>6} {'chi2/df':>8} {'rot-mean':>8} {'H bits':>7} "
          f"{'max':>5} {'hit':>6}  verdict")
    for r in rows:
        print(f"  {r['tensor'][:34]:>34} {r['type']:>6} {r['chi2_df']:>8.3f} {r['rot_mean']:>8.3f} "
              f"{r['entropy_bits']:>7.2f} {r['max_cell']:>5} {r['cells_hit']:>6}  "
              f"{r['verdict']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
