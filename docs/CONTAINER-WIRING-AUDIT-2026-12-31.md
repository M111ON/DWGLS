# Container Wiring Audit — 2026-12-31

Owner round: เอาโมเดลผ่าน engine ล่าสุดสร้าง seed → ใส่ container แล้วเช็ค
container ว่าอะไรยังไม่ได้เชื่อม: geo_jump, lt_jump, hyper_jump, bottom-up,
tantrix, fan24 และสาย DramTile → GearLock → JetBridge

วิธีตรวจ: นับไฟล์ที่ `#include`/ใชัชื่อ header จริงใน
`D:/DWGLS-native-fs` (ไม่นับ tests) + อ่าน include ของตัว container/engine เอง

## Container ตัวจริง (.tess / tesspack)

- `core/geo_tess_container.h` ประกาศเองว่า self-contained ("DEPENDS: none")
  include แค่ `geo_octant.h`, `geo_voronoi_mask.h`, `kis_codec_v6.h`
  (stride-37 = `v6_slot`)
- การวางข้อมูลใน container = KIS map + stride-37 scatter ในตัว packer
  (`tools/tess_gguf_pack.c`) — **ไม่มี geo_jump / hyper_jump / tantrix /
  fan24 / bottom-up / DramTile / GearLock / JetBridge ต่ออยู่เลย**
- engine ล่าสุดที่เราใช้รันจริง (`lazy164/lazy217_round320.c`) include แค่
  llama/ggml/cuda headers — MIXUP/FOCUSUP เป็น logic inline ใน runner เอง
  ไม่ได้เรียก DramTile/GearLock/JetBridge headers

## รายตัว

| ชิ้น | มีไฟล์จริง | ต่อเข้า container/engine ไหม | หลักฐาน |
|---|---|---|---|
| geo_jump | มี (FGLS_new geo_jump_module + vendored sid/) | **ไม่** — `geo_jump_container.h` (geo_jump AS container) ไม่มีใคร include เลย (0 includers) และ path include เป็น `../../FGLS_new/...` แบบ hardcode | ผู้ใช้จริงเหลือแค่ geo_chord, collection/beam_*, hbv stream |
| lt_jump (tl_jump) | มี `core/geo_tower_ladder.h` (MOD-37 stride บน 192 ladder slots) | ✅ **WIRED 2026-12-31 เข้า pointer แล้ว** — `geo_frame_seek.h` เพิ่ม `frame_ptr_tower_slot/next` ใต้ `FRAME_USE_TOWER_LADDER` (delegate tl_jump/tl_next_active; ไม่เปิดใช้สูตรตรง (p*37)%192) พิสูจน์ on/off ตรงกันทุก 192 slots, active walk ครบ 144 วนปิดลูป; `test_tower_ladder` 33/33 PASS | pointer เป็นเจ้าของร่วมกับ geo_jump |
| hyper_jump | มี `core/geo_hyper_jump.h` | **ไม่ใน container** — `tools/gguf_lazy_serve.c` include ไว้ทำ selfcheck print อย่างเดียว (line 54, 1947); geo_hyper_seeker/geo_light_index ใช้ต่อยอดเอง | ไม่แตะ tesspack/container |
| bottom-up | มี 2 แบบ: `core/geo_bub.h` (Bottom-Up container, derive M ขึ้นล่าง) + quadtree cascade ใน `core/tess_resolver.h:148` | **geo_bub: ไม่** (includer เดียวคือ experiments/epic-sphere test) / **tess_resolver: ต่อครึ่งเดียว** — `tools/tesspack_server.c`, tess_jump, tess_beam, tess_lettercube, geo_letterfold include อยู่ แต่ไม่ใช่ตัว format ของ .tess | |
| tantrix | มี `core/lc_tantrix.h` | ✅ **WIRED (sidecar โดยออกแบบ) 2026-12-31 พิสูจน์แล้ว** — `bfs_wangate.h` ผูกกับ BreathingFS โดยตรง: `bwt_seal` วางโซ่หลัง `bfs_write`, `bwt_verify` จับ tamper(-1)/break(-2), `bwt_read` ปฏิเสธการอ่านถ้าประตูไม่ผ่าน; `tests/test_bfs_wangate.c` ALL PASS (รันจริงรอบนี้). ไม่ฝังใน breathing_fs.h เพราะ wangate include breathing_fs เอง (วงจร) — เป็น sidecar tape เดินทางไปกับ fs ตามหัวไฟล์ | เหลือแค่ให้ caller จริง (server/tools) เรียก seal/read |
| fan24 | มี `core/fan24_gear.h` | ✅ **WIRED + พิสูจน์ 2026-12-31** — `breathing_fs.h` มี `FGXLog fg_log`, `bfs_fan24.h` เป็น API (`bfs_gear_push/reconstruct/is_rim`); เพิ่ม `tests/test_bfs_fan24_wire.c` ALL PASS: push 5 events (8-bit), reconstruct ทั้งเส้นจากค่า scale ปัจจุบันตรงเป๊ะ, เข้ากลางทางได้เส้นหน้าเดิม, home-tooth ปฏิเสธ -2, RIM ตรวจได้ | เหลือแค่ให้ตัวเปลี่ยน scale จริงใน fs เป็นคน push (caller) |
| DRamTile | มี `core/geo_dram_tile.h` + `core/dramtile_store.h/.c` | **ต่อใน tools/probes อย่างเดียว** — 16/23 ไฟล์ใช้ใน tools (gguf_graft, moe_expert_*), runner ล่าสุดไม่ใช้ | |
| GearLock | มี `core/infra/gear_lock.h` | **ต่อครึ่งเดียว** — ใช้ใน geofs_core, geo_fs_voronoi (ตัวที่ gguf_lazy_serve ใช้), geo_cell_addr, geo_bfs_hub, geo_unified, geo_gpu_pipeline | GearShift header 0 users เหมือนเดิม (round164) |
| JetBridge | ไม่มี `jet_bridge.h` ใน DWGLS — มี `core/infra/jet_select.h` แทน | **ต่อใน geo_gpu_pipeline.h** (geo_dram_tile + gear_lock + jet_select ครบสามตัวในไฟล์เดียว เคลม "Production wire-in of jet_select, proven T19-T22") | แต่ geo_gpu_pipeline ไม่มีใครเรียกต่อเข้า container/engine — JetBridge puller ตัวจริงอยู่ที่ `D:/FGLS_new/runner/gpu_jet_puller` ยุคเครื่องเก่า |

## ช่องว่าง seed → container

- seed ที่เราสร้างอยู่ฝั่ง Python/probe (LCC code16 stream, stack144) —
  ไม่มี writer ที่เอา seed stream ไปสร้าง `.tess` ผ่าน jump placement
- `.tess` ปัจจุบันสร้างจาก GGUF ผ่าน tesspack packer ตรง ๆ (stride-37 scatter)
- สะพานที่ตั้งใจให้เป็นทางนี้คือ `geo_jump_container.h` (geo_jump AS the
  container, placed on BreathingFS) — แต่ยังไม่ถูก wire และ include path
  ผูกกับ `../../FGLS_new/...` แบบ hardcode

## ข้อเท็จจริงประกอบการตัดสินใจ

- round162 พิสูจน์แล้ว: stride-37 แบบ mul-mod / additive walk / geo_jump
  ให้ผล byte-identical และเร็วเท่ากัน (25.5–26.0ms) — ต่อ geo_jump เข้า
  container จึงเป็นเรื่องทำให้ชื่อ/ที่มาเดียว (unification) ไม่ใช่เรื่องความเร็ว
- สายที่ใกล้พร้อมต่อที่สุดคือ `geo_gpu_pipeline.h` เพราะ DramTile +
  GearLock + jet_select อยู่รวมกันแล้วในไฟล์เดียว

## ก้าวถัดไปที่เสนอ

1. ✅ DONE 2026-12-31: `geo_jump_container.h` + `tests/test_geo_jump_roles.c`
   เปลี่ยน include จาก `../../FGLS_new/...` เป็น `../sid/geo_jump.h`
   (vendored, sha256 B6E38812…40270 ตรงกับ FGLS_new source เป๊ะ)
2. ✅ DONE 2026-12-31: `geo_tess_container.h` ต่อ geo_jump แล้วแบบสวิตช์
   `TESS_USE_GEO_JUMP` — เปิดแล้ว `tess_stride_scatter` เรียก
   `geo_jump(i, JUMP_MOD, 37)`; scaled field (eff<20736) ยังใช้ modulus
   ตรง ๆ เพราะ geo_jump mod ค่า GEO_FULL คงที่ (guard ใน
   `tess_stride_scatter_in`) พิสูจน์: bad=0 ทั้ง full 20736 และ scaled
   {20736,10368,5184,144,1000}, weighted sum ตรงกันทั้งสองโหมด
   (2249048367360) — byte-identical กับ stride-37 เดิม
   ยังไม่เปิดเป็น default (opt-in จนกว่า packer ตัวจริงจะสลับ flag)
2b. ✅ DONE 2026-12-31 (owner: geo_jump ต้องไปอยู่กับ pointer): ย้ายจุดเรียก
   geo_jump ไปที่ pointer `geo_frame_seek.h` — เพิ่ม `frame_ptr_slot(i)`
   (full-field 20736) ซึ่งภายใต้ `FRAME_USE_GEO_JUMP` เรียก
   `geo_jump(JUMP_MOD,37)` จาก sid copy; container เปิด
   `TESS_USE_GEO_JUMP` แล้ว include geo_frame_seek และเรียก
   `frame_ptr_slot()` เท่านั้น ไม่เรียก geo_jump ตรงอีก
   (grep ยืนยัน: geo_jump( เหลือจุดเดียวใน geo_frame_seek.h:90)
   พิสูจน์: frame_ptr โหมด on/off bad=0 weighted_sum ตรงกัน,
   tess wire ผ่าน pointer bad_full/bad_scaled=0, gjc_place PASS
3. ✅ DONE 2026-12-31 (owner principle: request = few codes, bottom-up at
   destination, child knows parent, hyper_jump grabs + calls bottom-up):
   เพิ่ม `core/bub_hyper_request.h` — `BubRequest` 16B {leaf_d, leaf_i,
   entry_pos, leaf_nibble}; `bub_req_gate()` ใช้ hj3_jump ของ
   geo_hyper_jump งับที่ entry gate -> box (tower) ปลายทาง;
   `bub_req_reconstruct()` เรียก `bub_derive` (geo_bub bottom-up) ที่
   destination store แล้วเดิน leaf->root ด้วย idx>>2 ตรวจ leaf nibble
   ไม่ตรง = -2 (ผิดกล่อง ปฏิเสธ ไม่คืนขยะ)
   เทสต์ `tests/test_bub_hyper_request.c` PASS: ส่งแค่ 16B ข้าม
   (จำลอง cross-device ด้วย memcpy แยก buffer) ปลายทางประกอบเส้นทั้งเส้น
   ตรงกับต้นทางทุกไบต์ (path 8 2 5), ผิดกล่องโดน -2, node ใน (ไม่ใช่ leaf)
   แพ็กไม่ได้ -1
4. ค่อยว่ากันเรื่องเอา seed stream (LCC) เขียนลง container โดยตรงแทน GGUF
   และเปิด TESS_USE_GEO_JUMP ใน packer จริง

หมายเหตุ: ตอนเช็ค gjc ยังต้องรันจาก repo root (`-Icore`) เพราะ
breathing_fs.h ใช้ include แบบ relative อยู่เดิม — ไม่ได้แก้ในรอบนี้

## Assembly close — 2026-12-31 (owner: ทำให้เสร็จถึงใช้งานได้)

ปิดช่องที่เหลือให้ใช้งานครบสาย พิสูจน์ด้วยของจริง:

1. **geo_jump เป็น default แล้ว** — `geo_tess_container.h`: เปิด
   `TESS_USE_GEO_JUMP` ให้เองเว้นแต่ define `TESS_NO_GEO_JUMP`
   (container ถาม pointer `frame_ptr_slot()` อย่างเดียวเหมือนเดิม)
   พิสูจน์: pack nomic-embed Q3_K_M (142 tensors, 121 capos) สองโหมด
   ได้ sha256 ตรงกันทุกไบต์ `AB746160…46E30`; verifier
   `tesspack_verify` 214/142 capos matched, 0 failed
2. **พบ+แก้ bug ข้าม process ใน tantrix gate** — seal ที่ tile =
   entry0/exit0/spoke0 คือค่า `TANTRIX_NULL` (0x00) พอดี ทำให้
   `tantrix_connects` ปฏิเสธ → gated read ข้าม process ฟ้อง BREAK (-12)
   ทั้งที่ข้อมูลไม่พัง แก้ใน `bwt_seal`: ถ้า tile == NULL ให้บวก spoke
   (entry/exit เดิม) พิสูจน์: `test_bfs_wangate` ALL PASS, cli
   write→get ข้าม process ได้ไบต์ตรงเป๊ะ, ภาพที่ถูกแก้ไบต์โดนปฏิเสธ
   ตั้งแต่โหลด (ไม่มีไฟล์ขยะหลุด)
3. **seed16 เข้า container ได้จริง** — `gen_swarm.py`
   (D:/tools/ann/seed-engine) emit 16-bit เป็นค่าเริ่มต้น:
   code16 = token6|symbol2|colour8 (split เดียวกับ 8-bit เดิมแบบ
   repartition) เขียน `fingerprints.seed16` (10000×15 uint16 LE,
   300000 B) และ mockup_swarm.html ใช้ค่า 16-bit ชุดเดียวกัน
   (ตรวจ: html == bin ทุกค่า, split lossless, max 57311)
   เอาไฟล์ seed ผ่าน `breathing_fs_cli write` (seal+tape persist)
   → `get` ข้าม process กลับมาตรงทุกไบต์ = seed→container ครบวงจร
4. **เทสต์ประกอบทั้งชุดผ่าน**: test_bfs_wangate, test_bfs_fan24_wire,
   test_bub_hyper_request, test_tower_ladder (33/33),
   test_gpu_pipeline (42 PASS), test_jet_select_prod (11 PASS),
   test_bfs_breath (22 PASS), test_geo_jump_roles (walls 20736/20736),
   bench_dwgls_memory (scatter distinct 20736/20736)

ยังไม่ต่อ (พูดตรง): สาย DramTile→GearLock→JetBridge
(`core/infra/geo_gpu_pipeline.h`) พิสูจน์ standalone ผ่าน แต่ยังไม่ถูก
เสียบเข้า runner จริง (lazy217 ใช้ MIXUP logic inline ของตัวเอง) —
เป็นงาน integration แยก ไม่ใช่ชิ้นขาดในสาย container/seed ข้างบน
