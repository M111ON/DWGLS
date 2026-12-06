# opencode.md — OpenCode-only tooling (L2-app, skip entirely if you are not OpenCode)

## Repo context graph (graft)
Repo is indexed in `graft/`. For ANY task — understanding, finding code, scoping a change — query the graph BEFORE grepping/reading source. One call usually replaces several file reads.
- `graft ask "<question>" --source` → ranked nodes with code spans inlined (top node IS the answer for understand/edit tasks).
- `graft grep "<literal>"` → EVERY occurrence (ask is top-N, misses some).
- `graft callers <symbol>` (+ `--direction out`, `--depth N`) → blast radius before renames.
- `graft skeleton <file>` → API surface, ~10× cheaper than reading.
- `graft map` → orientation. `graft build` after big changes ($0, deterministic).
- Browse: `graft/INDEX.md`.

## Memory (read-only SQLite + session tools)
- Project memory DB: `file:I:/cortexkit/magic-context/context.db?mode=ro` — FTS5 (`memories_fts MATCH '"phrase"'`, quote dashes), `SELECT DISTINCT project_path` for real paths. DWGLS = `git:29b08…` (root-commit hash).
- memcore MCP (`memcore_query`/`memcore_stats`) = cross-platform knowledge, search BEFORE raw session digging. CLI fallback: `I:/tools/cloud_ws/memcore/query.py`.
- Global opencode rules (memcore, chat-pool, cloud-memory pool, thinking playbook) auto-load from `~/.config/opencode/AGENTS.md` — do not duplicate here.

## Session handoff (opencode triggers: compact / history short)
1. Summarize: done / pending / next + cwd. 2. ASK user before `opencode new`. 3. On confirm: `obsidian_mem.cmd endsession "summary" --proj DWGLS-native-fs`.
- Cross-platform: `python tools/handoff.py --summary "…" --proj DWGLS-native-fs`. Trail: `tools/session_trail.py` → `I:/tools/cloud-workspace/trail/`.

## ANN (semantic search over memcore-derived index)
- `ann_search` / `ann_search_fast` → semantic search over ~62k entries (memcore-derived).
- `ann_search_fast` is ~14x faster (resident index). Use it by default.
- Filter to usable docs: `kinds="embedded_document,dictionary_entry,external_ref"` (cuts chatlog/exchange).
- ANN index reload is off the request path (background loader, atomic swap).
- Deploy: make → copy build/ann_search.exe over build/ann_search_batch.exe → restart keepalive (see #7977).
- Location: `I:/tools/ann/` (separate repo, not in DWGLS).

## Trail (renamed from graft — codebase navigation)
- `trail ask "<question>"` → ranked nodes with code spans (replaces graft ask).
- `trail grep "<literal>"` → EVERY occurrence (ask is top-N).
- `trail callers <symbol>` → blast radius before renames.
- `trail skeleton <file>` → API surface, ~10× cheaper than reading.
- `trail map` → orientation. `trail build` after big changes ($0, deterministic).
- Browse: `graft/INDEX.md` (legacy name, still valid).
- Results reflect uncommitted edits (graph refreshes before each query).

## Taskboard (cross-session task management)
- Board: http://127.0.0.1:8390/task/ui (MCP: `taskboard`).
- `board_summary()` → status counts, holders.
- `board_list(status, owner, q, tag, view)` → filter tasks.
- `board_post(app, title, ...)` → create task.
- `board_update(app, id, status/action=claim/...)` → advance task.
- Register app first: `POST :8390/register {"app":"..."}` or 403.
- CLI fallback: `Invoke-WebRequest http://127.0.0.1:8390/tasks/summary`.

## Cross-session handoff (cloud-memory pool)
- `ws_pickup(workspace_id, agent)` → claim workspace + load state + unread messages.
- `ws_handoff(workspace_id, to_agent, message, agent)` → push changes + notify + release.
- `ws_status()` → see what's in flight (run at session start).
- `ws_update` → checkpoint progress during work.
- Agent name format: `<platform>-<role>-<random>` (e.g. `opencode-main-k7q`). Required.
- Board + pool: `http://127.0.0.1:8390` (served by chat-pool).

## llama runtime (patched build_zc2 — zero-copy)
- Zero-copy serve needs the PATCHED llama (`docs/LLAMA-USER-BUFFER-PATCH.md`), not stock.
- **Run any llama-linked exe from `build/llama_zc2`, never `build/` root** — a stock `llama.dll` there silently kills zero-copy (served 1/291, no error).
- Stage/verify: `make stage-zc2` or `scripts/stage-zc2-dlls.ps1` (fails if staged hash != source). Audit all copies: `scripts/stage-zc2-dlls.ps1 -Audit`.
- Zero-copy needs CPU-only backend: use backend dir `build/llama_zc2/cpu` (no ggml-vulkan; Vulkan_Host can't wrap field pointers).

## Local custom commands (already on PATH)
- `mc` → Magic Context dashboard (patched shim sets `XDG_DATA_HOME`/`MAGIC_CONTEXT_STORAGE_DIR`; if Projects shows 0, check those env vars in the launching shell).
- `9router [--help]` → local AI gateway (port 20128). NOTE: `oc/*` free models currently 403 upstream ("free tier only from within OpenCode") — gateway is healthy, block is provider-side.
