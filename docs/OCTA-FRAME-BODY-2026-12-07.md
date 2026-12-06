# OCTA-FRAME BODY — 2026-12-07

ประกอบร่างชั้น "ทิศ" ของ L-block ให้ครบ: octahedron ตัวเดียวเป็นแหล่งทิศ (owner §788
"octa อันเดียวก็จบแล้ว") + ต่อเข้ากับ L-block 6 ทิศเดิม + inverse ของ stride-37 เป็น O(1).

## 1. คำตัดสิน: octahedron เท่านั้น

| ชุด | ค่า | ที่มา |
|---|---|---|
| 14 directions | 6 vertices `(±1,0,0),(0,±1,0),(0,0,±1)` + 8 faces `(±1,±1,±1)` | octahedron: V=6, F=8, E=12 |
| 24 orientations | 6 × 4 (หน้ารอบยอด) = 8 × 3 (หมุนในระนาบหน้า) | = อันดับกลุ่มสมมาตร octahedral = เท่า `FG_RING` |
| Euler | V − E + F = 6 − 12 + 8 = 2 | ✓ |

**ไม่ต้อง tetrakis hexahedron**: 14 ยอดของมัน = 6 ยอด octa (จุดกลางหน้า cube, dual)
+ 8 ทิศหน้า octa (= มุม cube) → octa มี 14 ครบแล้ว

**ไม่ใช่ 20**: 6 ∪ 8 = 14 · ถ้าบวก 6 "ทิศหน้า cube" ซ้ำอีกจะได้ 20 ซึ่งนับซ้ำ 6 ตัว
(20 ที่ distinct จริง = vertex ของ dodecahedron) — `ICO_SLOTS 20` ใน `kis_layer.h` เป็นคนละเรื่อง

**ray kind บอกโหมดเอง**: vertex ray → 4 หน้า (junction) · face ray → 1 หน้า (clean)

## 2. ของที่เพิ่ม

| ไฟล์ | อะไร |
|---|---|
| `core/geo_octa_frame.h` | ตาราง origin 14 แถว (fix แล้ว), `of_dir_of`, `of_dir_kind`, `of_vertex_faces`, `of_orient` (24), `of_ray_faces`, `of_face_vertices`, `of_dir_mw6` |
| `tests/test_octa_frame.c` | T1 ชุด 14 · T2 24 incidence ไม่ซ้ำ/ทุกหน้า 3 ครั้ง · T3 double-count guard (14 ไม่ใช่ 20) · T4 ray decode + สมมาตร · T5 ต่อกับ lblock6/mw6 |

ตาราง origin (fix ครั้งเดียว): pos 0..5 = vertices เรียงตรง `MW6_DIR_*`
(0=+X,1=-X,2=+Y,3=-Y,4=+Z,5=-Z) · pos 6..13 = faces เรียง binary 000..111 (0=+, 1=−)

## 3. inverse stride-37 เป็น O(1)

`core/tess_resolver.h`: `tess_cell_to_slot` เดิมเป็น linear scan 20,736 รอบ →
`(cell * 16813) % 20736` เพราะ `37 × 16813 ≡ 1 (mod 20736)` (ยืนยันด้วยเลขคณิต: 622081 mod 20736 = 1)

ผล: "อ่านตาม cell ตรง ๆ (sequential IO) แล้ว permute คืนด้วย inverse ในหน่วยความจำ"
ทำได้จริงต่อ block — **ไม่ต้อง rebake ไม่แตะฟอร์แมต** (V6_STRIDE ยังเป็น 37 ตาม #8085)

## 4. Receipts

```
build/test_octa_frame                    284 PASS / 0 FAIL
test_geo_lblock                          17 PASS / 0 FAIL
test_lblock6                             5 passed / 0 failed
test_cube_micro                          25 PASS / 0 FAIL
test_tess_full_cycle                     12/12 PASS
test_tess_belt                           10/10 PASS
test_tess_torus                          16/16 PASS
make test-geo-fast                       66 PASS / 0 FAIL
make test-tess                           29 PASS / 2 FAIL  ← pre-existing
```

**test_tess (2 fail) เป็นของเดิม ไม่ใช่ regression**: `test_tess_stream`, `test_tess_moe_bridge`
fail ด้วยจำนวนเท่ากันเมื่อ `git stash` เอา resolver change ออก (วัดแล้ว) · ทั้งคู่ไม่เรียก
`tess_cell_to_slot`/`TESS_STRIDE` และ fail เงียบก่อนพิมพ์อะไร (เขียนไฟล์ temp ใน CWD)

## 5. L-Block 3D (ต่อจากข้อ 2) — `core/geo_lblock3d.h`

ประกอบทิศ (octa frame) เข้ากับรูป (geo_lblock 2D) — ไม่ได้ประดิษฐ์รูปใหม่:

| ของ | ที่มา |
|---|---|
| รูป L 4 ช่อง | `geo_lb_shape` (2D, test แล้ว) ตาม rot 0..3 |
| วางบนหน้า cube | `cell = center + x·u + y·v` ลงระนาบของหน้านั้น |
| 24 placements | 6 face normals × 4 in-plane rotations = `of_orient` (0..23) |
| ระนาบของหน้า | integer ล้วน: `a = normal/2`, `s = (normal&1)?-1:+1`, `u = e_(a+1)`, `v = s·e_(a+2)` ⇒ `u×v = normal` |
| สะพาน 2D→3D | `of_lb_rot_vertex(rot)` = swap 2 บิต: R→+X, D→+Y, L→−X, U→−Y |

Receipt: `test_lblock3d` **450 PASS / 0 FAIL** — u×v = normal ครบ 6 · coplanar 24×4 ·
หน้า +Z เท่ากับ `geo_lb_shape` 2D เป๊ะ · 4 rot ไม่ collapse (เทียบเป็น set) ·
curve n=8 ใช้ทั้ง 4 rot และ map ไป frame vertex ตรงกันทุก step

## 6. Moore closed-loop curve — `core/geo_moore.h`

ทำไม Moore ไม่ใช่ Hilbert: field เป็น torus + seam-free → ต้องเดินที่ **ปิดวง**

| curve | ก้าว `n²−1 → 0` | วัดจริง (n=2,4,8,16,32) |
|---|---|---|
| Hilbert (เปิด) | `n−1` ช่อง = seam jump | 1, 3, 7, 15, 31 |
| Moore (ปิด) | **1 ช่อง** (unit) | 1 ทุก n |

**ที่มา (ไม่เดา)**: `experiments/moore-derive-2026-12-07/moore_derive.py` ค้นหา
(quad order × rotations) ที่ทำให้ 4 × Hilbert(n/2) เป็นวงจริง → **(0,2,3,1) · (1,1,3,3)**
ใช้ได้ทุก power of 2 · โครงสร้าง reuse `geo_lb_d2xy` (ไม่เขียน Hilbert ซ้ำ)

Receipt: `test_moore` **720 PASS / 0 FAIL** — coverage n² · ทุกก้าว unit+axial รวมปิดวง ·
2 รอบติดกันยัง unit · ทิศทุกก้าว map เข้า frame ได้ + ใช้ 4 rot ครบ ·
pin first=(n/2−1,0) last=(n/2,0) ตรงกับ derivation

## 7. ที่ยังไม่ต่อ (ขั้นถัดไป ไม่ใช่ของ session นี้)

- curve เป็น closed-loop (Moore มาตรฐาน) แล้ว แต่ยังไม่ใช่ **Moore-through-centroids**
  ตามที่ owner ระบุ (ต้องดูรูป reference ก่อนตัดสิน) — structural properties ที่พิสูจน์แล้ว
  (closed / coverage / unit / axial) ใช้ได้ทั้งสองแบบ
- placement 3D/24 พร้อมใช้ แต่ยังไม่ wire เข้า BAKE-2 / serve
- serve path ยัง memcpy แบน ไม่เดิน field — ตัวช้าจริงคือ `init_from_user` ข้าม Q4_K repack (#8537)