# rules.md — MANDATORY for every app, every session (L1)

Read this file fully before doing ANY work. No exceptions, no matter how small your context is.

## Prior-art gate — search before you build (2026-12-09)

The other failure mode is rebuilding what already exists: the same idea under a new name, then a
third version next month. Before writing any new header / tool / test / experiment:

1. **Ask the graph** — `graft ask "<what you want to do>"` and `graft grep "<symbol or name>"`.
   If a node already exists, read its card before writing anything.
2. **Check history** — `git log --oneline --all -- <area>` and `git log -S"<symbol>"`. A reverted or
   abandoned attempt is a recorded answer, not a blank slate: read why it stopped
   (`deprecated/`, `docs/HANDOFF-*.md`, `.trail/learnings/`).
3. **Check the record** — `docs/HANDOFF-CURRENT.md`, `.trail/learnings/`, board cards,
   `ARCHITECTURE.md` / `STRUCTURE.md`.
4. **Write a one-line verdict** in your plan or handoff: `exists` / `close-but-different (how)` /
   `new`, with evidence (file:line or commit). No verdict → no implementation.
5. If `close-but-different`, **extend or generalize the existing one**. A second parallel
   implementation must say in the verdict why the first cannot be extended.

A five-minute search beats a week of duplicated work.

## Parallel sessions — claims, not a global stop (2026-12-09)

Several agents may work in one repo at the same time. Two claim systems already exist and are
**primary**: the taskboard (`POST /task/update {action:"claim"}` sets owner + in_progress,
`GET /holds` lists holders, others stay read-only) and the cloud-memory workspace lease
(`ws_claim` / `ws_release` / `ws_heartbeat`, stale after 15 min). The claim table in
`docs/HANDOFF-CURRENT.md` is only the **offline fallback** when neither server is reachable:

- Claim when you start: `python tools/handoff.py --claim --task "<one line>"` (`--ttl <hours>`,
  default 6; `--handoff <file>` for another repo such as `I:\tools`).
- A claim reserves only **its own task/area**. Another agent's claim is NOT a reason to stop: pick
  non-overlapping work or coordinate on the taskboard (`http://127.0.0.1:8390/task/ui`).
- A claim past its TTL is stale: ignore it (the script drops it on the next claim).
- Release when done: `python tools/handoff.py --release`; inspect with `--claims`.
- When you overwrite HANDOFF-CURRENT.md at session end, keep the claims block and write state below it.
- Different repos/folders never collide through this file. Shared things to watch: the same git
  repo/worktree (commits, branch), ports, build output, model files, and the board.

## Wiring gate — before implementing anything (2026-12-07)

The failure mode of this repo is not missing code, it is **proven code with no consumer**.
Measured 2026-12-07: 251 `core/` headers, only **82** reachable from a serve root, **78** with
no consumer at all. So before writing any new header / tool / test:

1. **Check first** — `docs/WIRING-CHECKLIST-2026-12-07.md` + board card `task-t2f01ba0c` (WIRE-0,
   pinned). If the thing already exists as an island, **wire it** instead of re-building it.
   Refresh with `scripts/make_primitive_inventory.ps1` if you add headers, so the count stays true.
2. **Name the consumer before you write** — one line: which tool/serve path will `#include` and
   call it, with what receipt. No consumer named → it is a probe: say so in the header and keep
   it in `experiments/`, never promote it to `core/`.
3. **Order: wire > promote > new.** New geometry/topology is the last resort and needs a consumer
   too (this is the "no new geometry until islands are wired" rule, `docs/HANDOFF-WIRE-ISLANDS-2026-11-18.md`).
4. Every new piece still obeys the rules below (int-only, independent oracle, mutation check).
5. **This gate applies to `I:\tools` too** — same board, same checklist, same order.

## Language / Scope
- Communicate in English and Thai only.
- Working dirs: `I:\DWGLS-native-fs`, `I:\model`, `F:\model`, `I:\llama`.

## Core contract
- **MAP not COMPRESS** — geometry IS the address space. Coordinate = data. No hash, no lookup table for address resolution (static-geometry LUT only).
- **No geometry construction** — never compute vertex/face/projection/coordinate. int-only, static LUT, modular arithmetic. Combinatorial structure is a mapping template, not a calculator.
- **Timeline-first**: int, base-2 scale, no 0, every state deterministic + replayable.

## Sacred constants
12 (dodeca) · 20 (icosa) · 24 · 30 · 60 · 72 · 92 · 120 · 132/192 · **144 (★ 6ico protagonist)** · 576 · 20736 = 144² (one cell, not the whole system).

## Verification (binary truth only)
- Lossless = decode → compare every value at every position. `geo_codec_verify()` decides.
- Ratio < 1.0 must prove via decode. Never trust encode-only.

## Test integrity (will be checked)
- Expected values ONLY from an independent oracle: spec / math / source data / reference implementation. Never from the function under test (`f(x) == f(x)` = tautology, rejected).
- Never "run then paste output as expected" — that freezes bugs.
- Never copy spec/comments from implementation into tests — spec comes first.
- Every test must be able to actually fail (mutation check: change 1 line in core → test must go red).

## History, not deletion
- Every experiment/debug scratch is history — move to `deprecated/`, never delete.
- Only regenerable large artifacts (`.tesspack`/`.gguf`) may go, and only after asking.

## Stocked branches (do NOT open before mainline is done)
- `docs/ARCHIMEDEAN-STOCK-2026-08-22.md` — Hosoya/circle view · snub chiral · Zeckendorf · circle-config catalog.
