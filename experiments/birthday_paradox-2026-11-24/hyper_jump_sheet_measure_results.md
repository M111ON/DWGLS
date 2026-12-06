# hyper_jump_sheet_measure results (2026-11-28)

Workspace search: NO code for new_jump exists in I:\DWGLS-native-fs (only my own experiment files + HANDOFF mention it; new_jump_poc.py was chat-only). Real rules found: core/geo_hyper_jump.h (hj_jump_span: next tower + mirror local), core/tess_jump.h (JumpContext.side = +1/-1 already two-sided), core/geo_jump_container.h (role law: HILBERT/PEANO/GROUND/PENTAGON are walls, only bijective jumps place).

new_jump candidate = hj_jump_span(span=48, towers=2) = 96 cells (tower {pos,neg} minus 0). Measured, field 20736, 34 B cell, 4 KB page.

## Real rule structure
| shape | cells | bijection | involution | cycles |
|---|---|---|---|---|
| 48 x 2 (new_96) | 96 | yes | YES | 48 cycles of length 2 |
| 48 x 3 (hj3) | 144 | yes | no | 24 cycles of length 6 |
| 36 x 4 (hj4) | 144 | yes | no | 36 cycles of length 4 |
| 96 x 3 | 288 | yes | no | 48 cycles of length 6 |
No fixed points anywhere. With 2 towers the jump is its own inverse: every cell has exactly one partner (other sign, mirrored local = 47-l). Knowing a cell fixes its partner with zero ambiguity.

## Pages (sheet = n cells, 20736/n sheets)
| n | layout | sheets | file bytes | pages/sheet read | pages per column read |
|---|---|---|---|---|---|
| 96 | packed | 216 | 705,024 | mean 1.78, max 2 | ~172 |
| 96 | padded to 4 KB | 216 | 884,736 (+25%) | 1.0 | 216 |
| 128 | packed/padded | 162 | 705,024 / 1,327,104 | 2.0 | 162 |
| 144 | packed / padded | 144 | 705,024 / 1,179,648 | 2.19 (max 3) / 2.0 | 144 |
Max 120 cells fit one page (4096/34). 20736 = 216 x 96 exactly.
Pair read (cell + its jump partner): 1 page if pos/neg share a sheet, 2 if signs are split into separate sheets.

## Caveats
- Page-count model, not mmap timing. Padding costs +25% file size for 1 page/sheet.
- Column read is not improved by sheets (still ~one page per sheet).
- Whether new_jump = this rule (span 48, towers 2) is my candidate, not confirmed by code.
