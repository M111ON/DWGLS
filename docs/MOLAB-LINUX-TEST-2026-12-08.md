# MOLAB-LINUX-TEST-2026-12-08

Full test run of `feat/geo-native-fs` on the molab sandbox (Linux) through the marimo-pair kernel.
HEAD at the end of the run: `b7187c7` (this repo, pushed).

## Environment (measured, not assumed)

- GPU: **NVIDIA RTX PRO 6000 Blackwell Server Edition**, compute capability 12.0, 97,251 MiB VRAM
  (96 GB class), driver 595.71.05 / CUDA 13.2; nvcc 13.4 available from the `nvidia` pip package.
- CPU/RAM: 20 cores, 160 GB RAM, disk "/" 8 EB overlay.
- OS/toolchain: Debian, **gcc 14.2.0**, `make` installed from apt during the run.
- No llama.cpp headers on the box; only prebuilt CUDA `.so` files from the G drive
  (`Model/llama-build-cuda.tar.gz`, 99.5 MB + `llama-build.tar.gz`, 5.2 MB, extracted to
  `/mnt/first/llama-cuda`, `/mnt/first/llama-cpu`).

## Method

- The G drive is reachable through the notebook's `gdrive_fsspec` object (`fs`). Its `DGLS` folder is an
  old snapshot (branch `master`, no `HANDOFF-CURRENT.md`), so the current source was cloned from the
  public repo instead: `git clone --depth 1 -b feat/geo-native-fs https://github.com/M111ON/DWGLS.git /mnt/first/DWGLS`.
- Groups run with Linux-appropriate flags (the Makefile's default `-lws2_32` does not exist here, and
  `_fseeki64/_ftelli64` are Windows CRT names):
  `make CC=gcc CFLAGS="-O2 -Wall -Wextra -Wno-unused-parameter -Wno-format -I. -Iinclude -Icore -Icore/infra -D_fseeki64=fseeko -D_ftelli64=ftello" LDFLAGS="-lm -lpthread" test-<group>`

## Final results (after the fixes below)

| group | pass/fail | remaining failure |
|---|---|---|
| SMOKE | 16/0 | |
| KIS | 10/0 | |
| TESS | 32/0 | |
| GGUF | 16/0 | |
| BFS | 16/0 | |
| CAP | 6/1 | `test_cap_tune_real` — needs 4 model files (`models present: 0/4`) |
| GHOST | 4/0 | |
| KV | 14/1 | `test_hybrid_kv` — needs llama headers to build |
| 6ICO | 4/1 | `test_6ico_integration` — needs llama headers to build |
| FIBO | 3/0 | |
| WALK | 17/0 | |
| GEO_FAST | 69/1 | `test_kv_fault` — needs llama headers to build |
| GEO_SLOW | 3/0 | |

**Total: 210 pass / 4 fail**, and all 4 are box limitations (no model files, no llama headers), not
code failures.

## Fixes landed while running (all pushed)

| commit | fix |
|---|---|
| `4f23a2d` | `tess_effective_slots` divided by zero when `scale_factor == 0`; treat 0 as W=0. Makefile group runners now rebuild a test when any `core/*.h` is newer (stale binaries had been reported as "pre-existing failures"). |
| `8f64602` | `geo_goldberg_file.h` used `offsetof` without `<stddef.h>`; `geo_tower_ladder.h` had two different functions named `tl_step` (layer step vs MOD-37 stride) — the stride is now `tl_jump`, as ARCHITECTURE/docs already said. |
| `223122f` | `kis_container_place` stored a 64-bit pointer in `uint32_t` (segfault on Linux); `test_walk_bench` rounds were unbounded, so a fast host turned ~8 ms into minutes (the WALK group never finished); `test_v5_collision` T4 used libc `rand()`, which differs between MinGW and glibc; `geo_ggf_ckpt.h` called 1-arg `mkdir`; `test_tess_gear_full` X8b hardcoded cmd.exe paths. |
| `1111425` | `test_ggf_fs` / `test_ggf_ckpt_replay` 1-arg `mkdir`; `test_bfs_residency` now validates the mincore oracle first (gVisor reports every mapped page resident, which made T5/T7/T9/T11 fail for the sandbox, not the code). |
| `b7187c7` | `test_p5_value_gate` used unguarded `Sleep`/`QueryPerformanceCounter`; POSIX now uses `clock_gettime`, `/proc/self/statm` and `getrusage`. |

## GPU receipt

`llama-bench` from the prebuilt CUDA stack (LD_LIBRARY_PATH = its `bin` + the CUDA 13 pip libs),
model `stories15M-q4_0.gguf` (24.4 M params, downloaded from HuggingFace):

```
ggml_cuda_init: found 1 CUDA devices (Total VRAM: 97251 MiB)
  Device 0: NVIDIA RTX PRO 6000 Blackwell Server Edition, compute capability 12.0, VMM: yes
| llama ?B Q4_0 | 17.50 MiB | 24.41 M | CUDA | ngl 99 | pp128 | 59354.55 ± 50270.86 t/s |
| llama ?B Q4_0 | 17.50 MiB | 24.41 M | CUDA | ngl 99 |  tg32 |  3287.90 ±   289.09 t/s |
```

Note: the prebuilt CUDA `.so` is a zc2-patched llama (its loader prints
`load_all_data: gguf_box routed ... tensors via box address space`), but the tarball ships **no headers**,
so our own serve path (`tesspack_server`) was not compiled against it on this box.

## Not tested / next steps

- Our serve path on this GPU: needs llama.cpp headers matching that CUDA build, or a source build of
  llama.cpp at the repo's header version (b12032) with CUDA on this box, then
  `docs/MOLAB-GPU-CHECKLIST-2026-12-07.md` can run end to end (S4 user-buffer abort, LoRA on GPU, idle trim).
- `test_cap_tune_real`: copy a few GGUF models onto the box.
- The G drive is slow for big files (~0.3 MB/s observed while pulling the 99.5 MB tarball); small files are fine.
