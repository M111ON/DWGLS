# CHECKPOINT — 2026-12-07 · serve residency + capo ring

**Session:** pickup จาก `ses_db545780cffejlPq1sCVTZZH2l` (wiring-gate session)
**Repo:** `I:\DWGLS-native-fs` · branch `feat/geo-native-fs`
**Before:** `7f481d9` · **After:** `0eaa27a` (+ เอกสารนี้) · local, ยังไม่ push

---

## 1. Done (commits)

| commit | อะไร |
|---|---|
| `2568aaf` | **frame-granular tensor handoff** — `tesspack_server` ให้ llama อ่าน tensor ผ่าน demand-filled region + pinned capo index cube แทนการ unfold ทั้งก้อน |
| `5cca208` | receipt ของ slice ข้างบน (HANDOFF + WIRING-CHECKLIST) |
| `a6dc612` | `test_ring_compat` (E0) + `test_serve_window` (E1) |
| `03ba9f4` | **idle decommit** ของ demand pages (`TESS_IDLE_DECOMMIT`) + batch decommit fix |
| `4dad850` | **idle residency trim** (`TESS_IDLE_TRIM`) + pack discard (best effort) |
| `0eaa27a` | receipt ของ residency + ring slice |

## 2. Receipts

**Demand tensor handoff (`make demand-tensor`)**
- `test_demand_tensor` 9/9 บน qwen2.5-0.5b pack + 7 packs จาก `F:\model` (HDD) · cell 34 B และ 210 B · capos 30–767
- mutation: ปิด fill → 3 FAIL (revert แล้ว)
- server A/B prompt เดียวกัน 16 tokens เท่า baseline: assemble 6822 → 18 ms · RSS หลัง load 1429 → 76 MB · commit 835 → 198 MB

**Ring + window algebra (GEO_FAST)**
- `test_ring_compat` 9/0: 1440/720 ไม่ tile 20736 (เศษ 576); 1152×18 · 2304×9 · 1728×12 · 576×36 · 3456×6 tile ได้; ทุกวง stride-37 full cycle + แยก 12 หน้า/3 ราง
- `test_serve_window` 10/0: k=0 · k=หนึ่ง capo · สอง context สลับกัน · invert bounds · ห้าม slide ระหว่าง region live · นอกหน้าต่าง error ไม่ใช่ศูนย์
- mutation: `logical + 1` → 4 FAIL (revert แล้ว)
- `make test-geo-fast` **70/0** · `make test-smoke` 16/0

**Idle residency (qwen2.5-0.5b, pack บน SSD `I:\model`)**
| policy | idle WS | request ถัดไป |
|---|---|---|
| ไม่ทำอะไร | 1677 MB | prompt eval 1162 ms |
| `TESS_IDLE_DECOMMIT` | 1176 MB | 1118 ms |
| `+ TESS_IDLE_TRIM` | **1 MB** | 1230 ms, token เดิมเป๊ะ |

- เจอบั๊กจริง: `breathe_decommit` ต่อ-page ค้างหลายนาที (TLB flush ~190k ครั้ง) → batch ต่อ region
- `TESS_PACK_DISCARD` ไม่มีผลบน Windows read-only view (เก็บไว้สำหรับ POSIX `madvise`)

## 3. Blocked / ต้องตัดสินใจ

1. **Capo-phase offset เข้า serve (E3)** — ต้องกำหนด layout ของ pack หลายโมเดลก่อน: index ต้องรู้ว่า capo ไหนเป็นของโมเดลไหน (owner decision)
2. **E4/E5 (fibo prefetch / rail gate)** — ต้องมีปัญหาที่วัดได้ก่อน ไม่ต่อตามทฤษฎี
3. **REPO-1 acceptance** — CPU repack (S3) และ GPU user-buffer (S4) เป็น runtime/llama ไม่ใช่ field
4. **BAKE-2** — ยังรอ owner order-1 (centroid/Moore)

## 4. Next queue

- BAKE-1 (`task-t3adb1bb8`, report-only) เริ่มได้
- WIRE-A consumer (`task-tf35979ef`) · REPO-2/3 (`task-tef6a95b4`, `task-t52a70ee2`)
- ถ้าจะเปิด idle policy เป็น default: วัดบน hardware/RAM อีกเครื่องก่อน (HDD refill cost)

## 5. Working tree note

ไฟล์ dirty/untracked ที่เหลือ (Saturn `core/saturn_*`, `tools/Saturn_Assist/`, docs เก่าของ session ก่อน) เป็นของ workstream อื่น/ของเดิม — **ไม่แตะ ไม่ commit ใน checkpoint นี้**

## Update (same day, after the checkpoint)

- **test-tess ปิดครบ 32/0** (`4f23a2d`): `scale_factor=0` → `% 0` (SIGFPE) เป็น core bug; และ group runner ไม่ rebuild เมื่อ header เปลี่ยนจน binary เก่าค้าง → แก้ทั้งสองอย่าง
- Full suite หลังแก้: SMOKE 16/0 · KIS 10/0 · TESS 32/0 · GGUF 16/0 · BFS 16/0 · CAP 7/0 · GHOST 4/0 · KV 15/0 · 6ICO 5/0 · FIBO 3/0 · WALK 17/0 · GEO 73/0 · GEO_FAST 70/0
- เพิ่ม: LoRA sidecar serve (`63ddbe4`) · records ครบทุก experiment folder (`a381c0e`) · molab GPU checklist (`docs/MOLAB-GPU-CHECKLIST-2026-12-07.md`)
- Push แล้วทั้งหมด: `origin/feat/geo-native-fs` = `1fa77e9`
