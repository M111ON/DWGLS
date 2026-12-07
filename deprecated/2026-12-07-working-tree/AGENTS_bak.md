# AGENTS.md — DWGLS (4Dimension Geometry + KIS Timeline) · router (L0)

## Step 0 — self-detect (do this FIRST, before anything else)
1. Estimate your usable context. If you are a **small/local model** (roughly ≤ 20k, or you were told to run light): load ONLY `.agents/chatmode.md` next, then stop loading and follow it.
2. ถ้า detect ว่าให้ pickup handoff, ทำงานต่อจากที่ค้างไว้ให้รัน full mode ได้เลย
3. Otherwise (normal cloud model): continue below.

## Mandatory (all apps, all sizes — no exceptions)
- Read `.agents/rules.md` IN FULL before doing any work. Prohibitions there override everything else.

## Tools 
-suggest try using "graft grep <query>" instead of grep and "graft ask <query>" 
**more info just type "graft" in terminal 
-check drive and process before run a high usage task, kill unused/duplicate if needed with carefully checked.
-alway set timeout or spawn separate console when running task that stuck inside (idle, loop)

## Tier map (load on demand, shallow → deep)
| Tier | File | When |
|------|------|------|
| L1 | `.agents/rules.md` | always (mandatory) |
| L2-shared | `.agents/project.md` | architecture, state, tools, build |
| L2-app | `.agents/opencode.md` | ONLY if you are OpenCode |
| L3 | `docs/`, `graft/INDEX.md`, git log | deep dives, one file at a time |

## App routing (don't hunt for tools that aren't yours)
- **OpenCode** → read `.agents/opencode.md` (graft, memory MCPs, handoff, local cmds).
- **Any other app** → SKIP the L2-app file entirely. If a doc references a tool you don't have (a `*.cmd`, an MCP name, a CLI), do NOT go searching the system for it — ask the user or work without it.

## Shared core (so every app agrees)
- MAP not COMPRESS — coordinate = address. 20736 = one cell. ★ 6ico/144 protagonist.
- Working dirs: `I:\DWGLS-native-fs`, `I:\model`, `F:\model`, `I:\llama`. English/Thai only.

##suggestion

## User Requested answered Pattern
- User specialize on pattern matching and comparing structure, alway explain the result in 2 version contains:
 - technical universal terms (honestly, ไม่เดา, มีหลักฐานรองรับ, ถ้าไม่มีให้แจ้ง, ตรงไปตรงมา)
 - casual less technical summarizes (comparison if possible) ขอคำอธิบายแบบบ้านง่ายๆ

# Agent Rules — cross-session board (task board, ย้ายเข้า chat-pool แล้ว)

## ที่อยู่ (จำให้ขึ้นใจ)
- **board page: http://127.0.0.1:8390/task/ui** 
- feed/dashboard: http://127.0.0.1:8390 (served by `I:\tools\chat-pool\pool_server.py`)
- MCP ใช้ **`taskboard`** (thin proxy → HTTP 8390) — **`inbox-manager` MCP ปิดแล้ว**
- หน้า board = `I:\tools\chat-pool\tasks_ui.html` ; กติกา = `taskboard.py` + `inbox_bridge.py` (ที่เดียว ห้าม re-implement)

## Tools (MCP `taskboard`)
- `board_summary()` — สถานะ board (counts, open/folded, holders) ← เรียกก่อนเสมอ
- `board_list(status, owner, parent, q, tag, view)` — view = `""`|`open`|`folded`|`all`
- `holds()` — ใครถือการ์ดอยู่ (ห้ามแย่งของที่คนอื่นถือ จน idle)
- `board_post(app, title, ...)` / `board_update(app, id, status/action=claim/...)` — สร้าง/ขยับงาน
- `board_sync(direction)` — รัน bridge inbox↔pool (`""` = สองทาง, `"pull"` = pool→inbox)
- CLI fallback (ไม่ต้องใช้ MCP): `Invoke-WebRequest http://127.0.0.1:8390/tasks/summary`

- สร้าง task ต้อง register app ก่อน (`POST :8390/register {"app":"..."}`) ไม่งั้น 403
- `isOpen()` ใน `tasks_ui.html` ต้องตรงกับ `taskboard.task_open()` เสมอ ไม่งั้น `?view=` กับหน้าจอไม่ตรงกัน

# Agent Rules — thinking playbook (distilled วิธีคิด เจ้าของ)

- อ่าน `I:\.vault\THINKING_PLAYBOOK.md` ก่อนเริ่มงาน design/build/debug ทุกครั้ง (60 sessions กลั่นเป็นกฎ + ด่านตรวจ + ท่า debug)
- กฎมีวันหมดอายุตามยุค: ปัจจุบัน = DWGLS era — ของ capture era (pentagon contraction, zone-tier) คือประวัติศาสตร์ ห้ามขุดมาทำใหม่โดยไม่มีหลักฐานใหม่
- งานไหนติดให้ดูหัวข้อ Closed threads ก่อน — ปิดแล้วห้าม reopen ถ้าไม่มี new evidence

# Agent Rules — cross-session workflow (cloud-memory pool)

## ทำให้เอง ไม่ต้องรอสั่ง (detect แล้วทำเลย)
- ผู้ใช้บอกให้ "ทำต่อ / รับงาน / สานงานจาก session นู้น" → `ws_pickup(workspace_id, agent="<ชื่อเรา>")` ทันที ไม่ต้องถาม
- งานเสร็จ / ผู้ใช้บอก "ส่งต่อให้ <ใคร>" → `ws_handoff(workspace_id, to_agent="<คนรับ>", message="<ทำถึงไหน>", agent="<ชื่อเรา>")` ทันที
- เปิด session ใหม่แล้วไม่รู้มีอะไรค้าง → `ws_status()` ดูก่อนเสมอ
- ระหว่างทำงาน: บันทึกด้วย `ws_update` เป็นระยะ (ลง local ทันที ไม่ต้องรอ)

## กติกา
- ชื่อ agent ต้อง unique ทุก session — รูปแบบ `<platform>-<role>-<สุ่ม>` ตัวเล็ก+ขีดกลางเท่านั้น เช่น `opencode-main-k7q`, `claude-review-9f2` (สุ่ม 2-4 ตัวอักษรตอนเปิด session แล้วใช้ชื่อนั้นทุก call ห้ามเปลี่ยนกลางคัน)
- `ws_pickup`/`ws_handoff` ปฏิเสธชื่อผิดรูปแบบ (เช่น `opencode`, `unknown`, ชื่อว่าง) — เจอ error นี้ให้ตั้งชื่อใหม่ตามรูปแบบ
- จะ handoff ต้อง `ws_handoff` (มัน sync+แจ้ง+release ให้ครบ) ห้ามแค่บอกผู้ใช้ปากเปล่าว่าเสร็จแล้ว
- cloud-memory MCP tools (36 ตัว รวม ws_pickup/ws_handoff/ws_status/ws_sync) register อัตโนมัติทุก session — ถ้าเรียกไม่เจอให้ restart MCP หนึ่งครั้ง

# Agent Rules — vault export (I:\.vault\exported_session, อ่านด้วยคน)

- task **`vault-export`** รันวันละครั้ง 04:30 → `I:\tools\opencode-export\vault_export_daily.cmd`
  (3 ขั้น incremental: `export_sessions.py` → `export_session_md.ps1 -Incremental` → `clean_sessions.py`)
  log: `I:\.vault\vault_export.log` — ไม่มีอะไรใหม่ = ~20 วิ, มีของใหม่ = ไม่กี่นาที
- คนละทางกับ memcore: memory-daemon export ลง `memcore\.opencode_export` (สำหรับค้นคืน), vault คือ md ที่คนเปิดอ่าน
- md ตั้งชื่อ `session-<short 11 ตัวแรกของ id>.md`; ถ้า 11 ตัวชนกัน ตัวที่แพ้จะได้ชื่อเต็ม `session-<full id>.md`
  (ห้ามแก้กลับเป็น 11 ตัวล้วน — เคยทับกันจริง 34 session)
- `clean_sessions.py` ข้ามไฟล์ที่ md ไม่ใหม่กว่า output; `--force` = แปลงใหม่หมด
- ติด/ถอด task: `I:\tools\opencode-export\install_vault_export_task.cmd [HH:MM]`

# Agent Rules — memo sidecar (quick raw memo, I:/tools/cloud_ws/memcore)

- Capture อยู่นอก opencode: รัน `I:\tools\cloud_ws\memcore\memo.cmd` (หรือ map hotkey ให้) → popup → Ctrl+Enter บันทึกเข้า `memos.jsonl`
- Collector `memo` รวมอยู่ใน `memory_daemon.py` แล้ว (ไฟล์ `freebuff_daemon.py` ถูกถอดออก 2026-10; source `freebuff:*` ยังทำงานผ่าน daemon ตัวเดียวกัน) ฝังทุก 5 นาที → ค้นคืนด้วย tool `memo_query` (memcore MCP, รับ `days=`/`since=`/`until=`) หรือ `v2.py query --db memos.sqlite3` — ไม่โผล่ใน chat transcript
- เมื่อผู้ใช้ถามถึง memo เก่า ค้น memcore ด้วยคำว่า memo ก่อนเสมอ


# geometric playbook (I:\keep\intel)

- Playbook ของ Au กลั่นจาก 3 audits → อ่านจาก `I:\keep\intel\PLAYBOOK\` (README = หลักคิดเดียว + ตารางไฟล์)
- **ก่อนสร้างของใหม่ทุกครั้ง** → เดิน `02-PROCEDURE.md` (10 ขั้น ภาพวาด→ระบบ) แล้วผ่าน `05-GATE.md` (เช็กลิสต์) ก่อนลงมือ
- ติดปม → `01-LAWS.md` (กฎ 10 ข้อ, ทำไม) · หาท่าทำ → `03-PATTERNS.md` · ก่อน commit → `04-FENCES.md` (ห้ามอะไร)
- Index/audit ทั้งหมดอยู่ที่ `I:\keep\intel\README.md` (DGLS / DWGLS / TEMPORAL / ECOSYSTEM — record-only ห้ามแก้โค้ดจากเอกสารนี้)
- แก้ playbook ต้องตาม `07-UPDATE-PROTOCOL.md` (snapshot → changelog → mirror skill ที่ `I:\Hermes\profiles\intel\skills\...\SKILL.md` → รัน `scripts/check_sync.py`) — ห้ามแก้ตรงโดยไม่ผ่าน protocol
- Version ปัจจุบันอ่านจาก `I:\keep\intel\PLAYBOOK\VERSION`
