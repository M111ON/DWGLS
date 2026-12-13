#!/usr/bin/env python3
"""Sweep the direction diagnostic over every GGUF we have.

Question: is the chi2/df-by-quant-type law a property of one model or of the
quant format? Each model contributes up to `limit` tensors; results are grouped
by GGUF tensor type.

Run: python epic_sphere_sweep.py [max_mb] [samples] [limit]
"""
import glob
import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "experiments" / "epic-sphere-2026-12-13"))

from gguf import GGUFReader                      # noqa: E402
from gguf_dir_diag import run                     # noqa: E402

MODELS = pathlib.Path(r"F:\model")
MAX_MB = float(sys.argv[1]) if len(sys.argv) > 1 else 1100
SAMPLES = int(sys.argv[2]) if len(sys.argv) > 2 else 100_000
LIMIT = int(sys.argv[3]) if len(sys.argv) > 3 else 6


def main():
    files = sorted(glob.glob(str(MODELS / "**" / "*.gguf"), recursive=True))
    files = [f for f in files if pathlib.Path(f).stat().st_size < MAX_MB * 1e6]
    by_type = {}
    print(f"{len(files)} models under {MAX_MB:.0f} MB · {SAMPLES} directions · "
          f"{LIMIT} tensors each")
    print(f"  {'model':>40} {'tensors':>7} {'chi2 range':>16} {'types':>18}")
    for f in files:
        try:
            rows = run(f, "", SAMPLES, LIMIT)
        except Exception as e:                    # noqa: BLE001
            print(f"  {pathlib.Path(f).name[:40]:>40}  SKIP {type(e).__name__}: {e}")
            continue
        if not rows:
            continue
        c = [r["chi2_df"] for r in rows]
        for r in rows:
            by_type.setdefault(r["type"], []).append(r["chi2_df"])
        types = sorted({r["type"] for r in rows})
        print(f"  {pathlib.Path(f).name[:40]:>40} {len(rows):>7} "
              f"{min(c):>7.2f}..{max(c):<7.2f} {','.join(types):>18}")
    print()
    print(f"  {'type':>6} {'n':>4} {'mean':>8} {'min':>8} {'max':>8} {'sd':>7}")
    for t in sorted(by_type, key=lambda t: np.mean(by_type[t])):
        a = np.array(by_type[t])
        print(f"  {t:>6} {len(a):>4} {a.mean():>8.2f} {a.min():>8.2f} "
              f"{a.max():>8.2f} {a.std():>7.2f}")


if __name__ == "__main__":
    main()
