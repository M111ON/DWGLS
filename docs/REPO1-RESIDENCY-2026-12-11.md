# REPO-1 residency lever — measured 2026-12-11

**Lever:** "windowed pack residency to cut the 1669 MB steady working set"
(`docs/HANDOFF-CURRENT.md` 2026-12-07, card `task-tc151486c`).

**Prior-art / wiring check:** `core/geo_tess_window.h` (TESS_WinMap) already exists
for page-aligned window views; it is the primitive a windowed pack would use.
Before wiring it into the serve path the residency number was measured.

## Method

- Built on the current tree: `make tesspack-server-zc2` → `build/tesspack_server`.
- Ran CPU path (`TESS_NGPU` unset), no idle knobs set:
  `build/tesspack_server I:\model\qwen2.5-0.5b-instruct-q8_0.tesspack 18080 I:\llama\llama-v040-bin-win-vulkan-x64 I:\model\Qwen2.5-0.5B-Instruct-Q8_0.gguf`
- Measured the process working set / private bytes, then sent two OpenAI-compatible
  requests (8 tokens, then 64 tokens).

## Receipt

| point | Working set | Peak WS | Private |
|---|---|---|---|
| after load (idle) | 90 MB | – | 31 MB |
| after 8-token request | 97 MB | – | 33 MB |
| after 64-token request | 99 MB | **106 MB** | 35 MB |

Server log: `prompt eval 696 ms | gen 64 tok in 10952 ms` for the second request.

## Verdict

**The 1669 MB steady working set is not reproducible on the current tree.**
Pack on disk is 728 MB, yet the process never exceeds 106 MB working set:
the demand-fill path plus OS page reclaim already bound residency, so a
windowed pack mapping would add mapping/churn risk with no measurable gain.

Do not implement `TESS_WinMap` in `tesspack_server` for this lever. Reopen only
if a different path or pack shows a real number:

- GPU / committed path (`TESS_NGPU > 0`, `VirtualAlloc` per tensor) was not
  measured here (known S4 user-buffer abort); that is the only place the old
  number could come back.
- Any pack where `PeakWorkingSet64` after one request is materially above the
  model's useful resident bytes.

This closes the "windowed pack residency" item as measured-no-op, not as
unfinished work.
