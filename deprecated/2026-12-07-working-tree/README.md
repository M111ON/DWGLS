# 2026-12-07 working-tree archive

Files moved out of the repo root and `tools/` on 2026-12-07 when the working tree
was committed and pushed. Nothing here is used by the build.

| file(s) | what it is |
|---|---|
| `session-*.md` | exported chat sessions (records; the opencode DB keeps the originals) |
| `patch_*.py`, `do_integration.py`, `find_special.py` | one-off patch scratch from the shell-field integration era |
| `test_scatter3.c`, `test_scatter4.c` | scratch scatter probes |
| `winfsp_mmaptest*.c` | old WinFsp/VRAM prototypes (see `docs/SATURN-ASSIST.md` §7) |
| `disk_cold_bench.c`, `disk_write_buf.c`, `kv_cache_dump.c` | unreferenced probes (no Makefile target) |
| `AGENTS_bak.md`, `prompt.txt` | backup / scratch |

Deleted instead of archived (regenerable build output or run logs):
`srv/smk/tp/moe_lazy *.txt` logs, `test_*_tmp.tess`, regen-determinism `det_*.lib/.exp`,
sv-embed built `*.dll/*.svl/*.lib/*.exp`, and `tools/new.htm` (a saved web page).
