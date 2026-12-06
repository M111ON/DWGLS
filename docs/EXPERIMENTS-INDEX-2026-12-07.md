# Experiments index — 2026-12-07

One row per `experiments/` folder: what it is, whether git tracks it, and which `docs/` record covers it.
Rule: a folder is complete only when it has a doc record (T4). Rows marked `—` are the gap.

| folder | files | in git | doc record | first line of its own doc |
|---|---|---|---|---|
| `ann-capacity-2026-10-08` | 2 | yes (2) | ANN-SYSTEM-REPORT-2026-10-08.md | # ANN capacity & scaling — measured (2026-10-08) |
| `ann-climate-2026-09-24` | 26 | yes (26) | ANN-CLIMATE-CAMPAIGN-2026-09-24.md |  |
| `ann-hnsw-vs-anchor-2026-10-14` | 67 | yes (56) | HANDOFF-2026-10-14d.md | # ANN: HNSW vs anchor+frustum, and the CAPO shift — measured (2026-10-14) |
| `apex-hidden-2026-09-29` | 38 | yes (27) | ANN-SYSTEM-REPORT-2026-10-08.md | # Field arithmetic — containers, factor exchange, and what is NOT evidence |
| `beam-revival-2026-09-30` | 15 | yes (15) | ANN-UPGRADE-EXT-2026-10-22.md | # Beam Addressing Revival — Full Campaign Report (2026-09-30) |
| `birthday_paradox-2026-11-24` | 84 | yes (65) | GEOMETRIC-ARROW-REPORT-2026-11-29.md | # Handoff (part 2) — 1:4 pyramid / layered route session |
| `BottomUp_bin_21112026` | 11 | yes (11) | STATUS-REPORT-2026-11-22.md |  |
| `field-bridge-2026-10-08` | 3 | yes (3) | ANN-SYSTEM-REPORT-2026-10-08.md | # Field bridge — parked concept (2026-10-08) |
| `hex48-2026-09-28` | 1 | yes (1) | — |  |
| `Hourglass-2026-10-01` | 1 | yes (1) | HANDOFF-2026-10-23-ann-sanitizer-hourglass-upstream.md |  |
| `kv-user-2026-10-11` | 9 | yes (8) | ANN-UPGRADE-PLAN-2026-10-22.md | # kv-user-2026-10-11 — KV as a USER of ANN (separate field) |
| `local-api-ripple65b` | 3 | yes (3) | HANDOFF-2026-11-14-nomic-migration.md | # Local API Access for Ripple-65B |
| `molab-cuda-2026-12-07` | 4 | yes (4) | MOLAB-CUDA-TEST-2026-12-07.md | # molab CUDA test — archived evidence (2026-12-07) |
| `multiview-glove-wordnet-2026-10-30` | 11 | yes (10) | GEOMETRIC-ARROW-REPORT-2026-11-29.md (partial) | # GloVe + WordNet — a real multi-view corpus (2026-10-30) |
| `octfold-8fold-2026-10-14` | 19 | yes (7) | LANGUAGES.md | # octfold — 8-fold ladder as 10th language (2026-10-14) |
| `regen-determinism-2026-12-02` | 13 | yes (4) | HANDOFF-CURRENT.md | # regen determinism (2026-12-02) |
| `relabel-2026-10-11` | 2 | yes (2) | ARENA-REVISIT-2026-10-11.md |  |
| `sv-embed-2026-12-02` | 40 | yes (14) | — | # sv-embed-2026-12-02 — nomic v2-moe in-process (llama.cpp b12032 Vulkan dll) |
| `Tri_semi_circle_scle` | 10 | ignored | GLS-HEXPENT-2026-10-03.md |  |
| `Wave-Geometric FP16 Engine` | 55 | yes (44) | WAVE-GEOMETRIC-FP16-2026-11-30.md | # FINAL STATUS — Wave-Geometric FP16 Engine (2026-11-30) |

## Gaps to close (no doc record)

| folder | what is there | minimal doc to write |
|---|---|---|
| `Wave-Geometric FP16 Engine` | 44 tracked files: FINAL_STATUS, 3 HANDOFFs, MECHANISM_DOC, Project Plan, 34 probes (wgfp16_*, x1..x6) | `docs/WAVE-GEOMETRIC-FP16-2026-11-30.md` — lift the FINAL_STATUS + MECHANISM_DOC, state what was proven vs shelved |
| `sv-embed-2026-12-02` | in-process nomic v2-moe embed (llama.cpp b12032 Vulkan dll) + `sv_embed_ssd.c` | `docs/SV-EMBED-2026-12-02.md` — the 6-doc E2E result and the Vulkan device split |
| `hex48-2026-09-28` | 1 file, no record anywhere | one paragraph in `docs/` or fold into the nearest campaign |

Closed: `Wave-Geometric FP16 Engine` → `docs/WAVE-GEOMETRIC-FP16-2026-11-30.md` (2026-12-07).

Partial only: `multiview-glove-wordnet-2026-10-30` (covered incidentally by GEOMETRIC-ARROW-REPORT-2026-11-29).

Everything else in the table has a record. `molab-cuda-2026-12-07` is fully recorded (`docs/MOLAB-CUDA-TEST-2026-12-07.md` + `experiments/molab-cuda-2026-12-07/`).

## Not in git (by design)
- `Tri_semi_circle_scle/` — gitignored; owner drawings (HexPent_flower4.ggb + 10 PNG). Not reproducible from code, so it exists only on this disk.
- `*/__pycache__`, `*.pyc`, `*.json` receipts — generated.
- remaining untracked binaries: `gemma_256x512.npy` (0.5 MB fixture), `regen-determinism` `*.exp/*.lib`, `sv-embed` `sv_embed.dll/*.svl`.

## How to close a gap
1. `docs/<TOPIC>-YYYY-MM-DD.md` — record runs + receipts (reuse the folder's own HANDOFF).
2. Promote proven code to `core/`/`tools/`/`tests/`; leave the probe in the folder.
3. Keep the folder (never delete); this index tracks it.
