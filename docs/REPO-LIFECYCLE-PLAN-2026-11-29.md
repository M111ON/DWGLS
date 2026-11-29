# Repo Lifecycle Plan — Matryoshka Index Style

Date: 2026-11-29
Status: design (not yet enforced by tooling)

## 1. Philosophy: Matryoshka Index

Three layers, loaded shallow → deep. Never load deeper than needed.

```
AGENTS.md (L0, always loaded, <8KB)
  └─ rules + triggers + "where to look"
        └─ STRUCTURE.md (L1, on demand)
              └─ directory layout + file lifecycle + where to add code
                    └─ ARCHITECTURE.md (L2, deep dive)
                          └─ layer descriptions + data flow + abstractions
```

Each layer is a **pointer** to the next. L0 never duplicates L1 content.
L1 never duplicates L2 content. If L1 has enough, don't open L2.

## 2. File Lifecycle Tiers

Every file in the repo belongs to exactly one tier:

| Tier | Directory | Contents | Git | Rule |
|------|-----------|----------|-----|------|
| T0 | `core/` | Production headers (static inline, std-only) | tracked | Tested, no experiments |
| T1 | `tools/` | Runnable CLIs (.c, .py) | tracked | Used in Makefile or pipeline |
| T2 | `tests/` | Verification sources | tracked | In a Makefile test group |
| T3 | `docs/` | Design records, handoffs, specs | tracked | Record of verified work |
| T4 | `experiments/<topic>-YYYY-MM-DD/` | Probe campaigns | tracked | Only after record in docs/ |
| T5 | `deprecated/` | Frozen history | tracked | Never delete, never edit |
| T6 | `build/`, `tmp/`, `temp/`, `scratch/` | Generated/regenerable | **ignored** | Never commit |
| T7 | `*.bin`, `*.exe`, `*.tesspack`, `*.gguf` | Large binaries | **ignored** | Report at commit, ask |

## 3. Temp/Experiment Workflow

```
1. Work happens in tmp/ or build/ (git-ignored)
2. If promising → move to experiments/<topic>-YYYY-MM-DD/
3. Record findings in docs/<TOPIC>-YYYY-MM-DD.md
4. If tested & used → promote to core/tools/tests (T0-T2)
5. If superseded → move to deprecated/ (T5)
6. Never delete (T5 rule)
```

**Rule: experiments/ is the ONLY place for untested code.**
If code is in core/ or tools/, it must be tested and used.

## 4. Commit-Time Report (Matryoshka Gate)

Before every commit, run this check and report to user:

```
CHECK 1: Untracked files > 1MB → report, ask (commit/ignore/delete?)
CHECK 2: Files in experiments/ without corresponding docs/ → warn
CHECK 3: Files in tests/ not in any Makefile group → warn
CHECK 4: Large binaries (*.bin, *.exe, *.tesspack, *.gguf, *.dll) → report, ask
CHECK 5: Files in tmp/, temp/, scratch/, build/ → must be git-ignored
```

**Decision matrix for untracked files:**
| Size | Type | Action |
|------|------|--------|
| < 100KB | .c/.h/.py/.md | Can commit (if tested) |
| > 1MB | any | Report, ask user |
| any | .bin/.exe/.tesspack/.gguf | Ignore (regenerable) |
| any | in experiments/ without docs/ | Warn, don't commit until documented |

## 5. Matryoshka Index Mapping

| File | Level | Load when | Max size |
|------|-------|-----------|----------|
| AGENTS.md | L0 | Always | < 8KB |
| STRUCTURE.md | L1 | Need directory/file info | < 15KB |
| ARCHITECTURE.md | L2 | Need layer/abstraction detail | < 40KB |

**Rules:**
- L0 references L1 by path, never copies L1 content
- L1 references L2 by path, never copies L2 content
- If L1 answers the question, don't open L2
- If L0 answers the question, don't open L1

## 6. Where to Add New Code (updated)

| New thing | Location | Tier | Gate |
|-----------|----------|------|------|
| Geometry header | core/geo_<name>.h | T0 | std-only includes, static inline, no build step |
| Codec version | core/kis_codec_v<name>.h | T0 | integer-only, preserve 20736 grid |
| Pack/serve CLI | tools/<name>.c | T1 | -Icore, Makefile target |
| Probe | tools/<name>_probe.c | T1 | parse args, run on real bytes, print receipts |
| Experiment | experiments/<topic>-YYYY-MM-DD/ | T4 | record in docs/ first |
| Test | tests/test_<name>.c | T2 | in Makefile test group |
| Bench | bench/<name>.c or tools/<name>_bench.c | T1/T4 | follow geo_speed_bench.c shape |
| Docs | docs/<TOPIC>-YYYY-MM-DD.md | T3 | record runs and receipts |
| Shared infra | core/infra/<name>.h | T0 | zero-copy, sync, pipeline primitives |
| RAG/search | tools/rag_<name>.c | T1 | SoA + Breathing, measured evidence |
| Temp/scratch | tmp/, temp/, scratch/, build/ | T6 | git-ignored, never commit |

## 7. Current State

- Total tracked files: ~hundreds (core/ 188+ headers, tools/ 100+, tests/ 272+)
- Untracked junk: 74 files (mostly experiments/, patch_*.py, session-*.md, *.bin)
- Large binaries in experiments/: *.bin (20KB-52MB), *.exe in build/
- .gitignore should cover: build/, tmp/, temp/, scratch/, *.bin, *.exe, *.tesspack, *.gguf, *.dll

## 8. Action Items

1. [ ] Update STRUCTURE.md with lifecycle tiers + temp rules + commit-time report
2. [ ] Update ARCHITECTURE.md with Geometric Arrow section + lifecycle architecture
3. [ ] Update AGENTS.md with file lifecycle trigger + pointer to STRUCTURE.md
4. [ ] Create .gitignore entries for tmp/, temp/, scratch/, *.bin, *.exe
5. [ ] Run commit-time check and report untracked files to user
6. [ ] Clean up experiments/ (move untested to deprecated or delete with user approval)