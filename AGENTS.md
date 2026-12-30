# AGENTS.md — DWGLS (4Dimension Geometry + KIS Timeline) · router (L0)

## Step 0 — self-detect (do this FIRST, before anything else)
1. Estimate your usable context. If you are a **small/local model** (roughly ≤ 20k, or you were told to run light): load ONLY `.agents/chatmode.md` next, then stop loading and follow it.
2. ถ้า detect ว่าให้ pickup handoff, ทำงานต่อจากที่ค้างไว้ให้รัน full mode ได้เลย
3. Otherwise (normal cloud model): continue below.

## Mandatory (all apps, all sizes — no exceptions)
- Read `.agents/rules.md` IN FULL before doing any work. Prohibitions there override everything else.
- **Prior-art gate — before implementing anything:** search first (`graft ask` / `graft grep`, `git log -S`, `docs/HANDOFF-CURRENT.md`, `.trail/learnings/`, board) and write a one-line verdict `exists` / `close-but-different (how)` / `new` with evidence. If close, extend the existing one instead of building a parallel version. Full rule: `.agents/rules.md` § Prior-art gate.
- **Wiring gate — before implementing anything:** check `docs/WIRING-CHECKLIST-2026-12-07.md` + board card `task-t2f01ba0c` (WIRE-0) first; if the thing exists as an island, **wire it** instead of rebuilding; **name the consumer before writing** (no consumer = probe → `experiments/`, never `core/`). Order: wire > promote > new. Applies to `I:\tools` too.
- **Session start: read `docs/HANDOFF-CURRENT.md` first** — it is the fixed state entry point (do not search for state). **Session end: overwrite it** (state / done / next action / gotchas). Works across sessions and platforms; no MCP needed. While working, claim your task (taskboard `action:"claim"` is primary; offline fallback `python tools/handoff.py --claim --task "..."`, TTL 6h default, `--release` at the end); another agent's claim never means stop (`.agents/rules.md` § Parallel sessions).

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

## Tools (ann / trail / taskboard / handoff)
- **ann**: semantic search over memcore index. Use `ann_search_fast` (14x faster). Filter `kinds="embedded_document,dictionary_entry,external_ref"` for usable docs.
- **trail** (renamed from graft): codebase navigation. `trail ask`, `trail grep`, `trail callers`, `trail skeleton`, `trail map`, `trail build`. Graph refreshes before each query.
- **taskboard**: cross-session tasks at http://127.0.0.1:8390/task/ui. `board_summary`, `board_list`, `board_post`, `board_update`. Register app first.
- **handoff**: cross-session via cloud-memory pool. `ws_pickup`, `ws_handoff`, `ws_status`, `ws_update`. Agent name: `<platform>-<role>-<random>`.
- Full detail: `.agents/opencode.md` (L2-app, OpenCode only).

## File Lifecycle (Matryoshka tiers)
- T0 core/ (production) → T1 tools/ → T2 tests/ → T3 docs/ → T4 experiments/ → T5 deprecated/ → T6 tmp/build (ignored) → T7 *.bin/*.exe (report at commit, ask)
- Work in tmp/ or build/ first. Promote to repo only after tested. Never delete (move to deprecated/).
- Commit-time: report untracked >1MB, experiments without docs, tests not in Makefile, large binaries. Ask user before committing.
- Full detail: STRUCTURE.md (L1) → ARCHITECTURE.md (L2)

## Shared core (so every app agrees)
- MAP not COMPRESS — coordinate = address. 20736 = one cell. ★ 6ico/144 protagonist.
- Working dirs: `D:\DWGLS-native-fs`, `D:\model`, 'D\llama`. English/Thai only.

##suggestion

## User Requested answered Pattern
- User specialize on pattern matching and comparing structure, alway explain the result in 2 version contains:
 - technical universal terms (honestly, ไม่เดา, มีหลักฐานรองรับ, ถ้าไม่มีให้แจ้ง, ตรงไปตรงมา)
 - casual less technical summarizes (comparison if possible) ขอคำอธิบายแบบบ้านง่ายๆ