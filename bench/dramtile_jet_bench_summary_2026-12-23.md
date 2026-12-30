# Dramtile + jet_bridge bench — 2026-12-23

Host: Intel Core Ultra 7 265K (20 logical cores), 31.3 GB RAM, Windows
Toolchain: MinGW gcc 16.2.0 (MSYS2), `-O2`
Repo: `D:\DWGLS-native-fs`
Leftover GPU after clearing idle llama-server: 1680 MiB / 8151 MiB used (not touched by these benches)

Raw outputs:
- `bench/dramtile_bench_result_2026-12-23.txt` (3 runs)
- `bench/jet_bridge_bench_result_2026-12-23.txt`
- probe: `build/twin_fail_probe.c` → `build/twin_fail_probe.exe`

## Build commands used

```
gcc -O2 -Wall -Wextra -Icore -Icore/infra tools/dramtile_bench.c core/dramtile_store.c -o build/dramtile_bench.exe -lm -lws2_32
gcc -O2 -Wall -Wextra -Wno-unused-parameter -Wno-format -I. -Iinclude -Icore -Icore/infra -no-pie -o build/test-<name>.exe tests/<name>.c -lm -lws2_32
gcc -O2 -Wall -Icore -Icore/infra tests/test_kv_dramtile.c -o build/test_kv_dramtile.exe -lm -lws2_32
```

Note: `tests/test_kv_dramtile.c` must be linked WITHOUT `core/dramtile_store.c` (it defines `dt_evict_step` / `dt_cold_make_room` itself; linking both = duplicate symbols).

## Dramtile

Workload: 384 entries x 4 KB = 1.57 MB logical; anon/twin store 64 MB; cold 256 MB; KV region 16 MB.
Per-op figures are single-run means over 384 ops, 1.57 MB per phase.

| Phase | Metric | Run 1 | Run 2 | Run 3 | Median |
|---|---|---|---|---|---|
| A anon put | GB/s (ns/op) | 1.58 (2590) | 1.72 (2384) | 1.69 (2427) | 1.69 (~2427) |
| A anon get | GB/s (ns/op) | 5.50 (745) | 4.87 (842) | 5.18 (791) | 5.18 (~791) |
| A anon init / free | ms | 1.05 / 0.12 | 1.02 / 0.11 | 0.90 / 0.13 | 1.02 / 0.12 |
| B twin put | GB/s | 1.24 | 1.14 | 1.24 | 1.24 |
| B twin get | GB/s | 1.56 | 1.63 | 1.45 | 1.56 |
| B twin sync | ms | 1.14 | 1.20 | 1.24 | 1.20 |
| B twin reopen | ms | 23.66 | 7.07 | 13.44 | 13.44 |
| C cold alloc | ns/op | 2101 | 1877 | 1979 | 1979 |
| D KV put | GB/s (ns/op) | 1.90 (2152) | 3.19 (1285) | 3.07 (1335) | 3.07 (~1335) |

put_ok=384/384, anon verify_bad=0, cold fails=0 in all runs. `locked=0` (VirtualLock not granted).

`tests/test_kv_dramtile`: ALL PASS (park/resume after reopen, byte-for-byte state).

### Finding (FIXED 2026-12-23): twin reopen lost exactly one entry every run

Before the fix (3/3 runs): `verify_bad=1`; probe: `MISSING entry305 addr=0x00000000`, `n_stored=383` (expected 384).

- Cause (verified in source): `dt_name_to_addr("entry305")` legitimately returns `0`, but `0` was used as the "empty slot" sentinel:
  - `core/dramtile_store.c` `dt_store_save_dir` skipped `dram_addr == 0`, so the entry was never written to the directory.
  - hash probing treated `size == 0 && dram_addr == 0` as empty, so an addr-0 entry was unfindable/overwritable in memory.
  - `dt_evict_step` cleared only `dram_addr` (left `size > 0`), the same confusion in reverse.
- Fix (owner requested): emptiness is now decided by `size == 0` only (deletion always zeroes the whole entry), `dt_evict_step` zeroes the whole entry, and the inline `dt_get_size` in the header follows the same rule. 14 insertions / 13 deletions across `core/dramtile_store.c` + `core/dramtile_store.h`.
- Verified after rebuild: probe `n_stored=384 verify_bad=0`; bench twin `verify_bad=0` on 3/3 runs; `test_kv_dramtile` ALL PASS. Post-fix twin numbers (3 runs): put 1.22/1.23/1.04 GB/s, get 1.17/1.61/1.62 GB/s, reopen 7.5/6.2/19.8 ms.

## jet_bridge

`jet_bridge_hop()` is `core/infra/fibo_spine.h:382`; the measured behaviour comes from the jet test suite.

| Test | Result | Numbers |
|---|---|---|
| `test_jet_coalesce_bench` | ALL PASS | A sparse 1/tick: 120 wants → 12 bridges = 10.00x (threshold 10x); B dense burst 144 wants → 2 bridges = 72.00x; C sustained 1440 wants → 12 bridges = 120.00x (threshold 12x) |
| `test_jet_phase_align` | 21 PASS / 0 FAIL | avg latency per L {0,1,3,5,7,11}: A 5.5/17.5×5, B 5.5/6.5/8.5/10.5/12.5/16.5, C1 0/1/3/5/7/11, C2 = B, C3 6.5 flat; max batch 12 for A/B/C2/C3, 1 for C1 |
| `test_jet_select_prod` | 11 PASS / 0 FAIL | policy grid 4 WIN × 7 L matches oracle; merge SUT == REF loops; pipeline wire-in: 11 wants → 1 bridge, 11 coalesced |
| `bench/rail_bench.c` (end-to-end: BFSHub pull → spine → `jet_bridge_hop` → pointer) | PASS | 24 files / 60 blocks, 6000 pulls: R1 6.68 ns/pull; R2 149626.02 K pulls/s; R3 zero-copy in-map YES; R4 full decode lossless YES (0.18 ms); bridges fired 6060; gear cpu ops 6060 (worlds=47) |

## Contradictions / unknowns

- `verify_bad=1` on twin is deterministic across 3 runs and reproduced by the probe; anon path is clean. So the loss is in the directory persistence path, not the store itself.
- `locked=0`: page locking is not active on this machine (VirtualLock privilege/size), so anon/cold numbers are unlocked-page numbers.
- `reopen` time varies widely (7–24 ms): single-shot measurement, likely OS page-cache noise; treat as approximate.

## What was not checked

- No CUDA/GPU part of Dramtile or jet_bridge was benchmarked (GPU has other workloads on it).
- No multi-threaded or large-scale (>64 MB) Dramtile runs.
- `bench/rail_bench.c` (end-to-end BFS hub pull through `jet_bridge_hop`): run on Windows, numbers above.
