# GeoFS / MDIM as a filesystem — measured feasibility (2026-12-15)

Harness: `bench/fs_bench_mdim.c` (target `make bench_mdim_fs`), `tools/bench_mdim_timeline.c`,
`tests/test_geo_fs_mdim.c`. Machine: Windows, gcc -O2 (mingw64).

## What already exists

| Layer | File | What it is |
|---|---|---|
| Volume | `core/geofs_mdim.h` | one 20736 × 64 B buffer (1,327,104 B), mmap-able, WAL undo journal, run-span chains, four views |
| Prototype | `core/geofs_core.h` | in-memory volume + hyperbolic (scattered) file placement |
| Multi-volume | `core/geofs_multivol.h` | volume index as outer dimension, file never striped |
| CLI | `tools/mdim_cli.c` | create / summon / get / list / info / view / history / unsummon / mmap |

## Numbers (200 files × 2048 B = 409,600 B payload)

| Metric | MDIM volume | NTFS (same dir) |
|---|---|---|
| write | 36.9 ms · **11.1 MB/s** | 64.6 ms · 6.3 MB/s |
| read (verified) | 0.26 ms · **1573 MB/s** | 7.6 ms · 54 MB/s |
| name lookup | **0.44 µs/op** (20k probes, 100% hits) | n/a |
| space overhead | **1.09×** payload | n/a |

MDIM is in RAM/page cache, NTFS goes through the OS cache + syscalls, so read is not
apples-to-apples. The write result is the interesting one: with journaling and CRC32 per
slot, MDIM still beats NTFS for many small files, because per-file OS overhead dominates.

## Fill test (512 B files)

- **1757 files** until `MDIM_ERR_NOSPC`, 64.9 µs/file, max probe chain **556**.
- Stopped with **19,327 / 20,607 data slots used** → ~6% of the volume unreachable,
  because a run must be contiguous and there is no compaction.

## Durability cost per operation

| Mode | Cost per 64 B write |
|---|---|
| load + save whole volume (`mdim_cli` non-mmap) | 16.5 ms |
| mmap + flush (`mdim_cli mmap`) | 2.8 ms |

Whole-volume rewrite per op is the reason the mmap path exists; anything real must use it.

Dirty-range flush (phase G, the Saturn Assist `sa_sync_dirty` idea applied to the volume):
1.24 ms/op flushing the whole 1.3 MB view vs 1.16 ms/op flushing the one changed 64 B slot
plus `FlushFileBuffers` — only **1.1x cheaper**. The disk sync latency dominates, not the
byte count, so dirty tracking pays off for the *save* path and for network sync, not for fsync.

## Timeline / versioning

`state_at(F)` = 1.3 MB base copy + CRC walk of the retained frames.

| Case | newest | oldest | read old version |
|---|---|---|---|
| small frames, 18 retained | 347 µs | 688 µs | 1529 µs |
| one 100 KB file, **1 retained frame** | 768 µs | 394 µs | 1249 µs |

Versions are free in space (undo log) but history depth is one 128-slot ring: for large
files only ~1 version is retained.

## Correctness

`test_geo_fs_mdim`: **20/20 pass**, including 456 crash kill points (frame × stage) and a
1200-kill torn-page stress (283 fail-loud, all states consistent). The journal is real.

## Structural limits (not bugs, design boundaries)

- volume 1.3 MB, **max file 1 MiB**, name ≤ 23 chars, no striping across volumes
- flat namespace (`MDIM_T_DIR` is reserved, no directory API)
- **single opener**: `CreateFileA(..., share = 0)` in `mdim_volume_mmap_open` → no multi-process writers, no locking layer
- no permissions, sparse files, links, or per-file fsync
- write path: bitwise CRC32 (no table), full chain re-layout on rewrite

## Verdict

Good fit as an **embedded, crash-atomic, versioned object store** (agent memory, KV cache,
checkpoints, save states, weight packs like `.tesspack`) — one file, one mmap, zero-copy,
deterministic addressing.

Not a general-purpose filesystem yet. To get there: coalescing allocator + compaction,
table/hardware CRC32, a directory tree, multi-writer locking, striping for large files,
and a FUSE / WinFsp adapter so it can be mounted.
