# HANDOFF-CURRENT — read this FIRST

> Fixed entry point for any session / any platform. Overwrite at the end of each session.
> Do NOT search the repo to find state — this file IS the state. Read only the links you need.

updated: 2026-11-29 (late)  ·  repo: I:\DWGLS-native-fs  ·  branch: feat/geo-native-fs  ·  HEAD: 050d3ee (pushed)

## State in one line
Geometric Arrow (SoA + Breathing + multi-view) is built, measured, committed and pushed. It is a **search/storage** layer, NOT an inference speedup. Next real work belongs to the ANN side.

## Last stretch — done (commits, all pushed)
- 3d7b876 Geometric Arrow: core/geometric_arrow.h, core/multi_view_container.h, core/geo_letterfold.h, tools/rag_soa_search.c, tests
- 4112b0a docs: Matryoshka file lifecycle plan (docs/REPO-LIFECYCLE-PLAN-2026-11-29.md) + STRUCTURE.md + ARCHITECTURE.md
- 969f40b .agents/opencode.md: ann / trail / taskboard / handoff tool refs
- b51387a tests/test_kv_breathing.c (synthetic: sliding-window 95% RSS saved)
- 050d3ee tests/test_kv_breathing_real.c (real KV from Qwen2.5-0.5B, mechanism proven; 0.3MB too small to show RSS)
- Report: docs/GEOMETRIC-ARROW-REPORT-2026-11-29.md

## Measured facts (do not re-measure blindly)
- SoA coarse search: 1.58x–1.90x under cache pressure (7 models, Q8_0 + Q6_K)
- Breathing (mmap weights): 43% RSS @50MB, 66% @100MB, ~98% at 544MB
- KV cache Breathing: sliding window 95%, prefix 89%, full attention 48%
- Tetrakis views: no gain 0.97x–1.10x → parked
- SoA does NOT speed up inference (llama.cpp needs flat quantized arrays)

## ANN side — settled, do NOT re-decide
- task-t29c9f48b (owner D1–D4): D1 centred address, D2 f16 index, D3 verify-then-dedupe DONE 63,982→54,064, D4 geometry-only. Centred routing = no gain; win is address length.
- task-t6e921e01: route BUDGET is the real knob (buckets inert). buckets=56/budget=48000/floor=0 → text 0.9899 tol 0.9941 @70.7ms.
- Tetrakis + bottom-up: FAILED ANN tests → parked (do not retry without new mechanism).
- Authoritative next-step card: task-t4d538012.

## Next action (do this first)
1. ANN: progressive widening instead of full-scan fallback (open decision on t6e921e01)
2. ANN: confirm whether a LABELED query→answer eval set exists; if not, build it before tuning anything
3. DWGLS: nothing pending on Geometric Arrow — do not extend it without a measured job

## Tools quick ref
- trail (was graft) = code navigation · ann = semantic search · taskboard = sticky notes (:8390/task) · chat-pool = cross-session inbox (needs register; immature)
- Full tool detail: .agents/opencode.md (OpenCode only)

## Gotchas
- Embedding sidecar: nomic-embed-text-v2-moe F16 on :18095, -c 2048 (metadata says 512, runtime is 2048)
- Switching embedding model = full corpus re-embed; never mix models in one index
- Board = sticky notes, no semantic dedup, and card body cannot be rewritten (only title/status/note/owner) — search before post
- DWGLS field is value-blind: it will not filter garbage; quality control is at ingest