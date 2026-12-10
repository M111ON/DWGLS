# REPO line audit — 2026-12-11

Next-in-order check after REPO-1 measured no-op (`docs/REPO1-RESIDENCY-2026-12-11.md`).
Each card was checked against the CURRENT tree, not against its 2026-12-07 text.

## REPO-2 `task-tef6a95b4` · dramtile staging in de-scatter → SUPERSEDED

Card: "Replace tesspack_server per-tensor aligned_alloc+memcpy with dramtile staging
(one memcpy per tile). Acceptance: identical bytes, fewer allocations, measured copy time."

Current tree:
- The scatter path no longer allocates/copies per tensor: it hands llama a
  demand-filled region `breathe_reserve_fill(bsz, fill_tensor_page, fc)`
  (`tools/tesspack_server.c:671`), pages de-scattered from pinned capo views.
- The only remaining alloc+memcpy sites are the ONION raw path
  (`tensor_alloc` + one `memcpy`, `:642-643`) and the source-GGUF fallback (`:686-695`).
  Both are already one allocation + one copy per tensor.
- `load_pack_tensor()` (`:160`) has no caller (dead since the demand path landed).

`core/infra/geo_dram_tile.h` is an *address formula* (`anchor*128 + hilbert_8x8`),
not a staging buffer or copy primitive, so it cannot make those two copies fewer.
The card's goal (fewer allocations, less copy time) was reached by REPO-1's
demand-fill, not by dramtile. Verdict: close as superseded; reopen only if a
measured profile shows the ONION/fallback copy as a bottleneck.

## REPO-3 `task-t52a70ee2` · jet_select into the scheduler → DONE (consumer exists)

- `core/infra/geo_gpu_pipeline.h:41` includes `jet_select.h`; `:133` calls
  `jet_select(GP_PIPE_TICKS, L)` inside `geo_pipeline_want`.
- Product consumer: `tools/moe_expert_route.c:430` (`geo_pipeline_want`),
  `:453-454` (`geo_pipeline_tick_n` / `geo_pipeline_tick`).
- Tests: `tests/test_jet_select_prod.c`, `tests/test_moe_jet.c`.
Verdict: the "0 include" row in the 2026-12-07 checklist is stale; no work left.

## REPO-4 `task-t3391ef59` · multi_view + breathing → idle residency → PARKED

- Idle residency is already delivered by the server knobs: `TESS_IDLE_DECOMMIT`
  (decommit demand regions) and `TESS_IDLE_TRIM` (`EmptyWorkingSet`), measured in
  `docs/HANDOFF-CURRENT.md` 2026-12-07 (idle WS 1677 → 1176 → 1 MB) and re-measured
  here without knobs at 90 MB after load / 99 MB after requests.
- `multi_view_container.h` consumers are tests only; the Geometric Arrow result is
  parked per memory #8250 ("do not extend without a measured job").
Verdict: no measured job remains; keep parked.

## Remaining real items after this audit

- WIRE-A (`geo_bub`) — parked by owner for a KV-zone use (2026-12-11).
- WIRE-B (`task-t30e131ed`) — islands → product include, general item.
- BAKE-2 (`task-tf36e218b`) — BLOCKED on owner order-1.
- MoE selective scatter decision (in-place replay already works, #6353).
