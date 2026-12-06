# HANDOFF — 2026-12-07 · wiring phase (5th commit củaวัน)

**Repo:** `I:\DWGLS-native-fs` · branch `feat/geo-native-fs` · HEAD `931cdac` (local, ยังไม่ push)
**ที่มา:** session "จุดอื่นๆพวก bottomup ... ทำchecklist แล้วtrack"
**อ่านคู่กับ:** `docs/WIRING-CHECKLIST-2026-12-07.md` (sheet หลัก) · `docs/OCTA-FRAME-BODY-2026-12-07.md` · `docs/TO-PROVE-PLAN-2026-12-07.md` · `docs/HANDOFF-WIRE-ISLANDS-2026-11-18.md`

---

## 1. State in one line

เข้า **integration phase**: หยุดเพิ่ม geometry ใหม่ก่อน — เช็ค/ต่อของที่พิสูจน์แล้วให้มี consumer ก่อน
วัด 2026-12-07: `core/` **251 headers → serve-reachable 82 · non-test-not-serve 91 · ไม่มี consumer 78**

## 2. กฎใหม่ที่ตั้งไว้ (มีผลทุก session, ทั้งสอง root)

**WIRING GATE** — ก่อน implement อะไร ใน `I:\DWGLS-native-fs` และ `I:\tools`:
1. เช็ค `docs/WIRING-CHECKLIST-2026-12-07.md` + การ์ด `task-t2f01ba0c` (WIRE-0, pinned) ก่อน
   ถ้าของมีอยู่เป็น island → **ต่อสาย ไม่สร้างใหม่**
2. ตั้งชื่อ **consumer ก่อนเขียน** (tool/serve path ไหนจะ include เรียก + receipt อะไร)
   ไม่มี consumer = probe → เขียนบอกในหัวไฟล์ เก็บ `experiments/` ห้ามยกเข้า `core/`
3. ลำดับ **wire > promote > new**
4. กฎเดิมยังบังคับ (int-only, oracle อิสระ, mutation check)

เขียนไว้ที่: `I:\DWGLS-native-fs\.agents\rules.md` (`## Wiring gate`) และ `I:\tools\AGENTS.md` (`## 0. WIRING GATE`) · memory #8555

## 3. Done ใน session นี้ (commit local ทั้งหมด)

| commit | อะไร |
|---|---|
| `70b0823` | `core/geo_octa_frame.h` — octa = แหล่งทิศเดียว (14 dirs = 6 vertex + 8 face, 24 orientations, ตาราง origin, ray decode "vertex ray = junction 4 หน้า / face ray = 1 หน้า") + `tess_resolver.h` `cell_to_slot` O(1) ด้วย inverse 16813 |
| `ef9d8f3` | `core/geo_lblock3d.h` — ยก L-block ขึ้นหน้า cube: 24 placements = 6 normals × 4 rot, ระนาบ integer `u×v = normal` |
| `b534f52` | `core/geo_moore.h` — Moore **ปิดวง** (walk ที่เข้ากับ torus) + `experiments/moore-derive-2026-12-07/moore_derive.py` (derive ค่าคงที่ ไม่เดา) |
| `931cdac` | `core/geo_bub.h` + `tests/test_bub.c` (bottom-up container จาก wgfp16_bub3.py) + `docs/WIRING-CHECKLIST-2026-12-07.md` |

Receipts: `test_octa_frame` 284/0 · `test_lblock3d` 450/0 · `test_moore` 720/0 · `test_bub` 20/0
`make test-geo-fast` 68/0 · `make test-geo` 71/0 · `make test-walk` 17/0 · `make test-tess` 30/**2**

## 4. ตัวเลขที่วัดได้ (เหตุผล ไม่ใช่รสนิยม)

```
torus/seam:   Hilbert ก้าว n²−1 → 0 ห่าง n−1 ช่อง (seam jump: 1,3,7,15,31)
              Moore                          ห่าง 1 ช่อง ทุก n
bub:          900 trees → valid_L / path-rebuild / M→L / valid_M = 900/900 ทั้งหมด
              399 subdivide → แถวบนไม่ขยับ, address เดิมเป็น prefix, merge = inverse เป๊ะ
              rows 0..6 = 5,461 slots (1.33× ของ leaf row 4,096) ↔ skip-reads 98.5–99.9%
```

## 5. Next action (ทำตามลำดับ)

1. **REPO-1** `task-tc151486c` — เส้น serve ที่ช้า: `tesspack_server.c:93 VirtualAlloc` + `:552 aligned_alloc` + `:621 memcpy` + `:826 init_from_user`
   → ทำ pack ให้ llama โหลดเอง (`llama_model_load_from_file`) หรือยอมรับ penalty แล้วแต่วัดได้ · acceptance: logits เท่า baseline, CPU tps ต่าง ≤5%, GPU ngl99 ทำงานได้
2. **WIRE-A consumer** `task-tf35979ef` — `geo_bub.h` ยังไม่มีคนเรียก (gate 3)
3. **REPO-2** dramtile → **REPO-3** jet_select (`t52a70ee2`, ตอนนี้ 0 include) → **REPO-4** residency (`t3391ef59`)
4. **BAKE-1..5** — BAKE-1 `t3adb1bb8` เริ่มได้เลย (report-only) · **BAKE-2 `tf36e218b` BLOCKED รอ owner**: ลำดับ order-1 (4 cells / 4 L orientations) ของ recursive-Hilbert/Moore-through-centroids จากรูป
5. **MoE selective scatter** — ยังเปิด (มีแต่ plan) ต้องตัดสินทำ/ปิด (in-place replay ใช้ได้แล้ว #6353)

## 6. Gotchas

- `make` ไม่มีใน PATH ของ shell ปกติ → ใช้ `C:\msys64\usr\bin\bash.exe -lc "cd /i/DWGLS-native-fs && make ..."` หรือ `mingw32-make` ใน MSYS shell
- 2 เทสที่ fail ใน `make test-tess` เป็น **ของเดิม**: `test_tess_stream`, `test_tess_moe_bridge` — พิสูจน์แล้วว่าล้มเท่าเดิมเมื่อ stash การแก้ (`docs/WIRING-CHECKLIST-2026-12-07.md` §4)
- Makefile: อีก workstream แก้ได้บ่อย → `git add` เฉพาะ hunk ของตัวเอง (memory #7287)
- `docs/HANDOFF-CURRENT.md` มีของค้างจาก session ก่อน (uncommitted) — อย่า clobber ส่วนที่เขาวัดไว้
- บอร์ด: `refs` ต้องเป็น hash prefix (hex 6..64) ไม่ใช่ path → ใส่ path ใน `desc`
