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

## Real-model quality run (llama.cpp built from source on the box)

llama.cpp `b12032` (dde879b) was cloned and built here with CUDA 13.4 / sm_120 (`libggml-cuda.so`,
`llama-cli`, `llama-bench`). Build notes (the box's CUDA is the pip package, not a system toolkit):
- `libcudart.so` / `libcublas.so` symlinks had to be added beside the versioned `.so.13` files;
- CCCL headers are not shipped: `libcudacxx` (`nv/`, `cuda/std`), `cub`, `thrust` came from `NVIDIA/cccl`;
- `LLAMA_BUILD_UI=OFF` + `LLAMA_USE_PREBUILT_UI=OFF` still leave a `llama-ui-assets` target that fails on
  missing bundle files, so dummy asset files were placed in `build/tools/ui/dist`.

Models (HuggingFace download on the box, ~40 MB/s):

| model | size / params | llama-bench CUDA (ngl 99) | quality probe |
|---|---|---|---|
| stories15M Q4_0 | 17.5 MiB / 24.4 M | pp128 59,354 t/s · tg32 3,288 t/s | (bench only) |
| Qwen2.5-0.5B-Instruct Q8_0 | 639 MiB / 630 M | pp512 47,911 t/s · tg128 789.9 t/s | answered a number-theory question **wrongly** (called 20736 a prime) |
| Qwen2.5-7B-Instruct Q4_K_M (2 parts) | 4.36 GiB / 7.62 B | pp512 12,462 t/s · tg128 217.1 t/s | **correct** reasoning on `(i*37) mod 20736`: injective because gcd(37,20736)=1 (37 prime, 20736=2^8·3^4), surjective via the modular inverse (cut at 400 tokens before the numeric inverse, 16813) |
| Qwen3-30B-A3B (MoE) Q4_K_M | 17.28 GiB / 30.53 B (3 B active) | pp512 10,082 t/s · tg128 271.3 t/s | **correct**: bijection iff gcd(37,20736)=1, and computed the modular inverse **16813** with verification `37 × 16813 = 622,081 = 30 × 20736 + 1` |

MoE note: the 30.5B MoE generates faster than the dense 7.6B (271 vs 217 t/s) because only ~3B
parameters are active per token, while the whole 17.3 GiB fits in the 96 GB card. Generation on the
MoE: 226 t/s.

Generation on the 7B: prompt 1,964 t/s, generation 188 t/s (GPU). The 0.5B answer shows the limit of the
model, not of the stack; the 7B answer is the real quality receipt.

## Our own utilities on the box (not just llama-bench)

Packed the real Qwen2.5-0.5B Q8_0 GGUF with our own packer into `/mnt/first/qwen05.tesspack`
(291 tensors, 1060 capos, 121 ONION, 644.6 MB from 675.7 MB, `sig32=0xBD67056D`) and ran the
project's own consumers against it:

| utility | Linux result |
|---|---|
| `test_demand_tensor` | 4/0 (T2 skipped: lazy fill is Windows-only) — full read byte-identical to the resolver oracle, plain reserve reads zeros |
| `test_reshape_pack` (200) | 11/0 — 5 views bijective on the real pack; full window sequential 40.6 ms vs strided 42.0 ms (1.03x) |
| `test_haunt_swap` (K=8) | 49/0 after the mincore fix (residency checks skipped under gVisor; Windows: 81/0 with them) |
| `tensor_multireader_bench` | 1→8 readers 7.84 → 39.4 GB/s (5.02x), correctness OK — this is the molab overlay fs/page cache, not HDD |
| DRamTile | covered by `test_kv_dramtile` in the KV group (passes; the one KV failure is `test_hybrid_kv`, which needs llama headers) |

Not covered: `tesspack_server` on the GPU (needs the zc2-patched llama with the user-buffer API).

## userfaultfd lazy fill on Linux (`baed557`)

`core/breathe_commit.h` POSIX branch now registers fill regions with
`userfaultfd(UFFDIO_REGISTER_MODE_MISSING)`, runs a handler thread that fills each faulted
page through `UFFDIO_COPY`, and `MADV_DONTNEED` on decommit makes pages missing again so they
refill on the next touch. It falls back to the old eager fill when userfaultfd is unavailable.
`test_demand_tensor` gained **T2b**, which counts fill-callback calls - a laziness proof that does
not depend on what the OS reports about residency.

| where | kernel | T2b (1 MiB read of a 144.6 MB tensor) |
|---|---|---|
| WSL2 Geomatt | real Linux 6.18 | **PASS** - 5/0, only ~256 pages filled |
| molab sandbox | gVisor | FAIL honestly - `userfaultfd` = ENOSYS, eager fallback |
| Windows (MinGW) | - | PASS - 10/0 (T2 via QueryWorkingSet + T2b) |




## Not tested / next steps

- Our serve path on this GPU: llama.cpp b12032 is now built here with CUDA, but the user-buffer/zc2 API
  (`llama_model_init_from_user`) is a patch on top of upstream, not part of the vanilla tree, so
  `tesspack_server` still needs the patched source before `docs/MOLAB-GPU-CHECKLIST-2026-12-07.md` can
  run end to end (S4 user-buffer abort, LoRA on GPU, idle trim). A plain llama GPU run is proven above.
- `test_cap_tune_real`: copy a few GGUF models onto the box.
- The G drive is slow for big files (~0.3 MB/s observed while pulling the 99.5 MB tarball); small files are fine.
- llama.cpp build quirks on this image (pip CUDA): cudart/cublas symlinks, CCCL headers, the UI asset target.
