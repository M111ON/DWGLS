# WP3 — CPU file-backed resolver (experiment)

`box_resolver.c` reads a WP1 registry + descriptor + byte store from disk,
resolves every descriptor box, then reads **only the located ranges**
(seek + read per box; the store is never loaded whole) and verifies each
range against the locator `content_checksum` (CRC-64/ECMA-182, tess params).
Encoded boxes return their raw located bytes with CRC verified; decoding
them (wavelet/timeline) is Engine work (WP6+), not WP3.

## Build & run (repo root)

```powershell
gcc -std=c11 -Wall -Wextra -Wpedantic -Werror `
  -Iexperiments/shortref-2027-01-01/contract `
  experiments/shortref-2027-01-01/resolver/box_resolver.c `
  -o build/box_resolver.exe

# synthetic fixtures must exist first (contract test --write-fixtures mode)
python experiments/shortref-2027-01-01/resolver/test_resolver.py
```

`test_resolver.py` covers: hit / multi-hit / EMPTY / NOT_FOUND / RANGE on the
synthetic store, one flipped store byte -> `CRC_MISMATCH` + nonzero exit, and
the real-pack slice below. Receipt: `receipts/test_resolver.txt` (12 checks).

## Real-pack slice (AC8 first measurement)

`make_real_registry.py` parses the TPAK index of a real `.tesspack`
(format per `tess_capo_open_pack` in `core/geo_tess_container.h`) and emits a
SHORTREF registry whose records point **into the pack file itself** — nothing
is copied; the resolver reads capo ranges straight from the pack.

Measured on `build/tiny_diff.tesspack` (1,033,561 B, 22 capos):

| quantity | value |
|---|---:|
| registry (22 records) | 2,184 B |
| descriptor (22 boxes) | 164 B |
| control / pack | 2,348 / 1,033,561 = **0.227%** |
| payload touched | 867,232 B |
| resolve-only | **0.94 µs/box** (in-memory registry, linear scan) |
| resolve+read+CRC | 1,285 µs/box (bitwise CRC over ~39 KB capo, warm cache) |

Notes/limits:
- Resolve is a linear scan over the canonical registry (WP9 may bin by
  short_ref later); 0.94 µs/box is already small vs the CRC pass.
- Bitwise CRC-64 dominates read+verify; a table-driven CRC is a later
  optimization only if WP3 cold-path measurements demand it.
- `expected_len`/`expected_checksum` in the descriptor remain diagnostic
  (trace) fields in v1; the integrity anchor verified here is the locator
  `content_checksum` against the actual store bytes.
