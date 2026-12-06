# pyramid41_field_poc results (2026-11-28)

Real field 20736 cells = 705,024 B = 173 pages (34 B cell, 4 KB page, packed). 20736 = S x Z: S=256 -> 81 zones, 128 -> 162, 64 -> 324, 16 -> 1296 (1024/4096 do not divide 20736). Each zone is a 1:4 pyramid (S=256: 192/48/12/3/1). All four layouts verified bijective over 20736.
Layouts: A zone-major index order | B zone-major level-major | C global level-major, zone-major inside level | D global level-major, zone-minor inside level.
PATH = pages to read every 4-slot group along a descent inside one zone. SLOT = pages to read one slot index in every zone.

| S (zones) | metric | A | B | C | D |
|---|---|---|---|---|---|
| 256 (81) | PATH | 2.62 | **2.15** | 4.93 | 9.83 |
| 256 (81) | SLOT | 81.6 | 81.6 | 67.8 | **1.67** |
| 128 (162) | PATH | 1.72 | **1.64** | 4.09 | 11.08 |
| 128 (162) | SLOT | 163 | 163 | 103.6 | **2.34** |
| 64 (324) | PATH | 1.43 | **1.33** | 4.08 | 10.08 |
| 64 (324) | SLOT | 172 | 172 | 103.7 | **3.69** |
| 16 (1296) | PATH | 1.11 | **1.09** | 3.06 | 7.06 |
| 16 (1296) | SLOT | 173 | 173 | 104.6 | **11.75** |

## Reading
- B (zone-major, level-major inside) is the best for PATH at every size; at S=256 it beats index order (2.15 vs 2.62), so the level-major gain shows once a zone exceeds ~2 pages (8704 B).
- D (zone-minor) makes one slot across all zones nearly free (1.67 pages vs 81.6) but costs 4-5x on PATH (9.8 vs 2.15): a row/column trade-off, same as the earlier torus/shell results.
- C is dominated (middle on SLOT, worst-but-D on PATH).
- Larger zone (fewer zones) helps SLOT in D; smaller zone helps PATH. 256 x 81 matches the existing CRT split 256 x 81.
- Caveats: page-count model, not mmap timing; positions only (no weight values); packed, no padding.
