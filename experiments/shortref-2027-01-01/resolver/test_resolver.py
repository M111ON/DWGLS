#!/usr/bin/env python3
"""WP3 resolver end-to-end test: synthetic fixtures + real .tesspack slice.

Run from repo root after building build/box_resolver.exe and generating
contract fixtures (test_contract --write-fixtures):
  python experiments/shortref-2027-01-01/resolver/test_resolver.py
Builds the real-pack registry into build/shortref_real/ (git-ignored).
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "shortref-2027-01-01"
FIX = EXP / "contract" / "fixtures"
BIN = ROOT / "build" / "box_resolver.exe"
PACK = ROOT / "build" / "tiny_diff.tesspack"
OUT = ROOT / "build" / "shortref_real"

FAILURES = []
CHECKS = 0


def check(cond, msg):
    global CHECKS
    CHECKS += 1
    print(("  PASS " if cond else "  FAIL ") + msg)
    if not cond:
        FAILURES.append(msg)


def run_resolver(reg, store, desc, loops=20):
    r = subprocess.run([str(BIN), str(reg), str(store), str(desc), str(loops)],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def statuses(out):
    d = {}
    for line in out.splitlines():
        if line.startswith("BOX "):
            parts = line.split()
            idx = int(parts[1])
            d[idx] = [p.split("=", 1)[1] for p in parts if p.startswith("status=")][0]
    return d


def main():
    check(BIN.exists(), "resolver binary built at build/box_resolver.exe")
    check((FIX / "registry.srefreg").exists(), "contract fixtures present")
    check(PACK.exists(), f"real pack present: {PACK}")

    print("== synthetic store ==")
    rc, out = run_resolver(FIX / "registry.srefreg", FIX / "box_store.bin", FIX / "hit.srefd")
    check(rc == 0 and statuses(out).get(0) == "OK", "hit box resolves + CRC ok")

    rc, out = run_resolver(FIX / "registry.srefreg", FIX / "box_store.bin", FIX / "multi_hit.srefd")
    st = statuses(out)
    check(rc == 0 and st.get(0) == "OK" and st.get(1) == "OK",
          "multi hit (raw+wavelet bytes) CRC ok")
    check("LEDGER" in out and "TIMING" in out, "ledger + timing lines present")

    rc, out = run_resolver(FIX / "registry.srefreg", FIX / "box_store.bin", FIX / "miss_empty.srefd")
    check(statuses(out).get(0) == "EMPTY", "empty box -> EMPTY")
    rc, out = run_resolver(FIX / "registry.srefreg", FIX / "box_store.bin", FIX / "miss_unknown_ref.srefd")
    check(statuses(out).get(0) == "NOT_FOUND", "unknown ref -> NOT_FOUND")
    rc, out = run_resolver(FIX / "registry.srefreg", FIX / "box_store.bin", FIX / "out_of_range.srefd")
    check(statuses(out).get(0) == "RANGE", "out-of-range -> RANGE")

    print("== corrupted store ==")
    bad_store = ROOT / "build" / "shortref_bad_store.bin"
    data = bytearray((FIX / "box_store.bin").read_bytes())
    data[4096] ^= 0xFF  # first byte of box10 range
    bad_store.write_bytes(bytes(data))
    rc, out = run_resolver(FIX / "registry.srefreg", bad_store, FIX / "hit.srefd")
    check(rc != 0 and statuses(out).get(0) == "CRC_MISMATCH",
          "one flipped store byte -> CRC_MISMATCH + nonzero exit")

    print("== real .tesspack slice ==")
    gen = subprocess.run([sys.executable, str(EXP / "resolver" / "make_real_registry.py"),
                          str(PACK), str(OUT), "512"], capture_output=True, text=True)
    check(gen.returncode == 0, "real registry generated: " + (gen.stdout + gen.stderr).strip().splitlines()[-1] if (gen.stdout + gen.stderr).strip() else "real registry generated")
    reg = OUT / "real_registry.srefreg"
    desc = OUT / "real_hit.srefd"
    rc, out = run_resolver(reg, PACK, desc, loops=5)
    st = statuses(out)
    n_ok = sum(1 for v in st.values() if v == "OK")
    check(rc == 0 and n_ok == len(st) and n_ok > 0,
          f"all {len(st)} real capos resolve from pack + CRC ok (ok={n_ok})")
    print("  " + "\n  ".join(l for l in out.splitlines()
                             if l.startswith(("LEDGER", "TIMING"))))

    print(f"\n{'PASS' if not FAILURES else 'FAIL'}: {CHECKS} checks, {len(FAILURES)} failures")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
