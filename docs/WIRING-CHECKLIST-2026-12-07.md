# WIRING CHECKLIST — 2026-12-07

สถานะทุกชิ้นที่ "พิสูจน์แล้วแต่ยังไม่ต่อสาย" รวมที่เดียว เพื่อไม่ให้ของที่ทำเสร็จแล้วหายอีก
(ปัญหาซ้ำของโปรเจกต์นี้ = code มีอยู่แต่หาไม่เจอ/ไม่มี consumer)

**วิธีใช้:** ทุกแถวมี *หลักฐาน* (file:line หรือ grep) และ *การ์ด* บนบอร์ด (`http://127.0.0.1:8390/task/ui`)
ของที่ยังไม่มี consumer = ยังไม่นับว่าเสร็จ ไม่ว่าจะเทสผ่านแค่ไหน
อ่านคู่กับ `docs/PRIMITIVE-INVENTORY-2026-12-07.md` (auto-gen, 251 headers) และ `docs/TO-PROVE-PLAN-2026-12-07.md`

**สถานะ:** `WIRED` = มี consumer ในเส้น inference · `PARTIAL` = ต่อครึ่งเดียว · `ISLAND` = 0 consumer (เทสผ่านแต่ไม่มีใครเรียก) · `BLOCKED` = รอ owner

---

## 1. เส้น serve มีสองเส้น — นี่คือแกนที่ต้องรู้

| เส้น | สถานะ | หลักฐาน |
|---|---|---|
| **lazy** `tools/gguf_lazy_serve.c` | **WIRED** — mmap read-only + zero-copy callback (repoint `t->data`) | `win_cache.h`, `breathing_fs.h:50`, `bfs_quadtree.h:51`, `geo_hyper_jump.h` |
| **flat** `tools/tesspack_server.c` | **PARTIAL/ช้า** — `VirtualAlloc:93` + `aligned_alloc:552` + `memcpy:621-622` ต่อ tensor, `init_from_user:826` | `tess_resolver.h` เท่านั้น |

→ งาน REPO-1..4 คือแก้เส้น **flat** ให้เทียบเท่า/ดีกว่าเส้น lazy

## 2. งานที่ track อยู่บนบอร์ดแล้ว (อย่าสร้างซ้ำ)

| การ์ด | เรื่อง | สถานะ |
|---|---|---|
| `task-t3adb1bb8` BAKE-1 | RDH scan real GGUF (report only) | pending |
| `task-tf36e218b` BAKE-2 | L-block cover n=128 — **BLOCKED**: รอ owner ยืนยันลำดับ order-1 (centroid/Moore) | pending |
| `task-t042ebed2` BAKE-3 | เขียน pack + decode memcmp 100% | pending |
| `task-tbb0edb31` BAKE-4 | serve pack ใหม่ไม่ regression | pending |
| `task-t2e0fa7a6` BAKE-5 | Y9 ranking (offline เท่านั้น) | pending |
| `task-tc151486c` REPO-1 | frame-granular handoff ใน serve (demand-filled pages + pinned index cube) | **PARTIAL** (`2568aaf`) — เหลือ llama repack (S3) / GPU user-buffer (S4) |
| `task-tef6a95b4` REPO-2 | dramtile staging แทน memcpy ต่อ tensor | pending (หลัง REPO-1) |
| `task-t52a70ee2` REPO-3 | `jet_select` เข้า scheduler | pending (หลัง REPO-2) |
| `task-t3391ef59` REPO-4 | multi_view + breathing → idle residency | pending |
| `task-t98ab08f5` NEXT-tensor | wire serve zero-copy → bounded-ws/reshape/gates | pending |

## 3. Blockers ของ 2026-11-18 — สถานะปัจจุบัน (ยืนยันใหม่ 2026-12-07)

| # | ข้อเดิม (11-18) | ตอนนี้ | หลักฐาน |
|---|---|---|---|
| 1 | proven islands ไม่มี product include | **ยังจริงบางส่วน** — hj/breathing/quadtree เข้า lazy serve แล้ว แต่กลุ่ม §4 ยัง 0 consumer | grep matrix §4 |
| 2 | `test_voronoi_mask.c` stale (Spotlight arg) | **ปิดแล้ว** — อยู่ใน GEO_FAST และผ่าน (`make test-geo-fast` 68/0) | `Makefile:233` |
| 3 | breathing_fs not wired (tesspack_server ใช้ VirtualAlloc) | **PARTIAL** — lazy ต่อแล้ว; flat ยัง `VirtualAlloc:93` | `tesspack_server.c:93` |
| 4 | MoE selective scatter ยังไม่ทำ | **ยังเปิด** — มีแต่ plan, ไม่มี impl | `docs/SELECTIVE-SCATTER-PLAN-2026-11-19.md` (ไม่มีไฟล์ `*selective*`) |
| 5 | ไม่มี production consumer ให้ KV dead-slot / climate / concurrent / fan24 | **PARTIAL** — climate: `clim_record.h`→`field_resolve.c`; fan24: probes เท่านั้น; KV dead-slot: tools `kv_cold_*` | grep §4 |

## 4. Island matrix — 0 consumer ใน product path (ยืนยัน 2026-12-07)

| header | tools | core | หมายเหตุ |
|---|---|---|---|
| `geo_jump_container.h` | 0 | 0 | **orphan เต็มตัว** — ฐานของ 48/belt; include ข้าม repo (`I:\FGLS_new`, #8547) |
| `geo_octant.h` | 0 | 4 | octant 8/zero-sum — core-only |
| `geo_octa_frame.h` | 0 | 1 | ใหม่ 2026-12-07 (ทิศ 14/24) |
| `geo_lblock.h` / `geo_lblock3d.h` / `geo_lblock6.h` | 0 | 3/0/0 | L-block (2D/3D/6-dir) — ยังไม่เข้า BAKE-2 |
| `geo_moore.h` | 0 | 0 | ใหม่ 2026-12-07 (walk ปิดวง) |
| `multi_view_container.h` | 0 | 0 | เป้า REPO-4 |
| `jet_select.h` | 0 | 0 | เป้า REPO-3 |
| `geo_dram_tile.h` | 2 bench | 3 | เป้า REPO-2 (ยังอยู่แต่ใน bench) |
| `scale_bridge.h` | 0 | 1 | semitone ring — core-only |
| `zone_card_v3.h` | 0 | 0 | gate cards (report-only โดยดีไซน์?) |
| `mv_node.h` | 0 | 2 | multiverse node — core-only |
| `geo_quadtree.h` | 0 | 0 | (ตัวที่ใช้คือ `bfs_quadtree.h` → lazy serve) |
| `geo_belt.h` | 1 (`gguf_graft_belt.c`) | 0 | stride-37 belt |
| `kis_layer.h` | 0 | 0 | ladder 20/12 — owner สั่ง **ตัดได้** (#8552) |
| `lc_tantrix.h` | 1 (`hyp_candidate_map.c`) | 2 | tilecube — ไม่มีใน serve |
| `fan24_gear.h` | 2 probe | 4 | gear — ไม่มีใน serve |

**สรุปจาก inventory:** 251 headers → serve-reachable **82** · non-test แต่ไม่ serve-reachable **91** · orphan (0 consumer) **78**

## 5. Bottom-up — ของที่ยังไม่ถูกดึงขึ้นมา

**Bottom-up container (leaf→path)** — `experiments/Wave-Geometric FP16 Engine/wgfp16_bub3.py`
owner 2026-12-07: *"ping the last (leaf) array → the whole path"* (inner arrays เก็บ 0, แตะ leaf ตัวเดียวได้ path ทั้งเส้นขึ้นมา; 99.2% leaf closure ที่ระดับ 64/16/4)

**สถานะ: PARTIAL (2026-12-07)** — เดิม ISLAND: *"core proven and parked. No consumer in any serve path. Nothing promoted to `core/`."* (`docs/WAVE-GEOMETRIC-FP16-2026-11-30.md`)

ตอนนี้ย้ายเข้า core แล้ว: `core/geo_bub.h` + `tests/test_bub.c` (การ์ด `task-tf35979ef`)
- port ตรงตาม PoC: `L` เก็บเฉพาะ leaf, `M` derive จากล่างขึ้นบน, leaf = ลูกทุกตัวเป็น 0 (ไม่มี flag bit)
- receipt: **20 PASS / 0 FAIL** · 900 trees: valid_L 900/900, path→rebuild 900/900, M→L 900/900, valid_M 900/900 · subdivide 399/399 (แถวบนไม่ขยับ, address เก่าเป็น prefix, merge เป็น inverse) · skip-reads 98.5–99.9%
- **ยังขาด**: consumer จริง (gate 3) — ยังไม่มี serve/bake tool เรียก

## 6. Blocked on owner

| เรื่อง | ต้องการอะไร |
|---|---|
| BAKE-2 order-1 | ลำดับ 4 cells / 4 L orientations จากรูป recursive-Hilbert/Moore (centroid) |
| Moore-through-centroids | เหมือนกัน — ตอนนี้ที่มีคือ Moore มาตรฐาน (`core/geo_moore.h`), structural properties ใช้ได้ทั้งคู่ |

## 7. ลำดับลงมือ (ทะยอยซ่อม)

1. **WIRE-A · promote bottom-up container** — ✅ **port เข้า core แล้ว** (`core/geo_bub.h` + `tests/test_bub.c`, 20/0) · เหลือ **consumer จริง** (`task-tf35979ef`)
2. **REPO-1** (flat serve เลิก `init_from_user`) → REPO-2 (dramtile) → REPO-3 (jet) → REPO-4 (residency)
3. **WIRE-B** · islands → product include ทีละตัวตาม §4 โดยเริ่มจากที่มีเป้าหมายชัด: `jet_select` (REPO-3), `multi_view_container` (REPO-4), `geo_jump_container` (adapter placement) (`task-t30e131ed`)
4. **BAKE-1..5** เมื่อ owner ให้ order-1 (BAKE-2)
5. **MoE selective scatter** — เปิดอยู่ ต้องตัดสินว่าจะทำหรือปิด (in-place replay ทำงานได้แล้ว #6353)

### บอร์ด (2026-12-07)
- `task-t2f01ba0c` WIRE-0 (pinned, index) · `task-tf35979ef` WIRE-A · `task-t30e131ed` WIRE-B
- `task-tf36e218b` BAKE-2 อัปเดต rev 3 (baseline ใหม่พร้อม, ยัง BLOCKED รอ owner)
- ของเดิม: BAKE-1..5 (`t3adb1bb8`,`tf36e218b`,`t042ebed2`,`tbb0edb31`,`t2e0fa7a6`) · REPO-1..4 (`tc151486c`,`tef6a95b4`,`t52a70ee2`,`t3391ef59`) · `task-t98ab08f5`