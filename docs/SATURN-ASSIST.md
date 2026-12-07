# Saturn-Assist — Spare-GPU VRAM as a DRAM Extension

Status: working prototype (2026-12-02). Headers: `core/saturn_assist.h`, `core/satree.h`.
Related: `docs/SATURN-RING.md` (the original hot/cold ring store this variant derives from).

## 1. Purpose

A second GPU (4 GB, PCIe **x1** slot) sits mostly idle. Saturn-Assist uses its VRAM as extra
capacity next to host DRAM, for data that is **kept resident and used repeatedly** (e.g. an embedding
pipeline), not as a general fast disk. The slot is x1, so the link (~500-600 MB/s measured) is the
bottleneck: data that must cross it on every access loses most of the benefit. Design rule:
**park it on the card, compute on the card, move only small things (queries, results, dirty ranges).**

## 2. Components

| File | Role |
|---|---|
| `core/saturn_assist.h` | VRAM payload store on a chosen device, named cache API, raw slot API, sync window |
| `core/saturn_regen.cuh` | Regenerate satree ranges directly into VRAM slots (kernel; needs nvcc) |
| `core/satree.h` | Structural address tree (shape-agnostic) + dirty bitmap + range extraction. Pure C |
| `core/satree_remote.h` | Remote side: handshake (N, W, integer-generator probe hash), patch wire format, `sr_apply` regenerates ranges from (seed, addr). Pure C |
| `core/saturn_policy.h` | Auto sync policy over `SaAssist` (dirty threshold + timer, loud sticky fault, `sp_recover` report of dropped carry / rolled-back writes). Default 512 slots / 100 ms. Wrapper only |
| `core/saturn_link.h` | Reconnecting TCP link (Winsock): backoff, re-handshake, full resync from a per-cell seed map; receiver loop with apply callback. Header-only, no CUDA |
| `core/saturn_topk.cuh` | Resident fp16 vectors in slots + append-only SSD log (torn-tail safe) + GPU brute-force cosine top-k |
| `tools/winfsp_vramfs.c` | WinFsp drive (e.g. `Z:`) whose file data lives in VRAM chunks |
| `tests/test_saturn_assist.c`, `tests/test_satree.c`, `tests/test_satree_remote.c` | Unit tests (need GPU / pure C / pure C) |
| `tests/test_saturn_policy.c`, `tests/test_saturn_link.c` | Policy (needs GPU) / link over loopback with host tables (no GPU) |
| `bench/saturn_policy_bench.c`, `bench/saturn_vec_bench.cu` | Policy cost/exposure sweep; vector store correctness + persistence + top-k latency. Results: `bench/saturn_policy_result.txt`, `bench/saturn_vec_result.txt` |
| `tools/drive_bench.ps1` | Unbuffered seq/random bench for any drive path |

## 3. saturn_assist.h

Fixed capacity chosen at init: `n_slots = vram_bytes / slot_sz` (vram_bytes = 0 means free VRAM minus
256 MB reserve). No bump-alloc, no holes, no compaction. Every call selects the target device and
restores the caller's device afterwards. **Not thread-safe** (callers serialize). Volatile.

Two ways to use slots (do not mix on one store):
- **Named cache** — `sa_put / sa_get / sa_devptr`: FNV-1a name table, FIFO ring replacement, evicts
  silently when full. Item larger than `slot_sz` is rejected (never split).
- **Raw slots** — `sa_slot_write / sa_slot_read / sa_slot_zero`: caller owns allocation, **no
  eviction**. Used by vramfs so file data is never silently dropped.

**Sync window**: the first `sync_n` slots (clamped to 2304) are mirrored to DRAM (pinned if available,
else `malloc`).
- `sa_snapshot` — full copy of the window (cost = window size, ~1 GB if configured so).
- `sa_dirty_ranges` — sorted `(start,len)` ranges changed since last sync (slot index = address).
- `sa_sync_dirty` — copy only dirty ranges to the mirror; returns bytes moved (0 if idle).
- `sa_recover` — restore window from mirror, drop all carry slots (outside window), clear `faulted`.

Slots outside the window are **carry**: VRAM only, lost on recover. CUDA failure sets `faulted`;
all calls then return `SA_ERR_CUDA` until `sa_recover`.

## 4. satree.h — structural sync

One flat address space `[0,N)`, default `N = 2304 = 2^8 * 3^2`. A **shape** is any list of radices
whose product is `N` (48x48, 256x9, 576x4, 768x3, 4,4,4,4,3,3, mixed...). It is only a way to read an
address as mixed-radix coordinates. `addr <-> coords` is a bijection, so a leaf address alone is the
full root path, and two sides with *different* shapes still agree on the same cell.

Consequences used by the sync design:
- Messages between sides are **plain linear addresses / ranges** (4 B per cell, or `(start,len)`);
  no hashes, no sibling data. Shape is a local choice; only `N` must match.
- An ancestor at any level covers a contiguous address range (`st_span`), so a whole changed branch
  is one range.
- Factors of 2 and 3 only (so bases 2, 3, 4, 6 compose). `20736 = 9 * 2304`, i.e. the larger field
  (128x162 = 144x144) is an exact multiple of the table.
- Structure proves *where*, not *what*: it cannot tell whether contents match. Not needed here, because
  on any fault the VRAM window is lost as a whole (no "slightly different" state to detect).

API: `st_shape, st_encode, st_decode, st_convert, st_ancestor, st_span, st_dirty_init, st_mark,
st_is_dirty, st_clear, st_ranges`.

## 5. winfsp_vramfs

```powershell
$env:VRAMFS_DEV = "1"      # REQUIRED: CUDA index of the spare card (no default on purpose)
$env:VRAMFS_MB  = "3000"   # optional; unset/0 = free VRAM - 256 MB
.\build\winfsp_vramfs.exe Z: -o uid=-1,gid=-1,umask=0
.\build\winfsp_vramfs.exe --selftest      # no mount, 64 MB
```
Build (MinGW64): `gcc -O2 -I"<WinFsp>\inc" -I"<WinFsp>\inc\fuse" -I<cuda>\include tools\winfsp_vramfs.c
-o build\winfsp_vramfs.exe <WinFsp>\SxS\...\bin\winfsp-x64.lib -L<cuda>\lib\x64 -lcudart`.
At runtime the CUDA and WinFsp `bin` folders must be on `PATH`.

- Files are stored as 1 MB chunks (free-stack allocator over raw slots). VRAM full -> `ENOSPC`.
- Flat namespace like `winfsp_memfs.c` (max 256 entries; `mkdir`/`rmdir` are no-ops). One global lock.
- `statfs` reports chunk capacity/free so Explorer shows real free space.
- Invariant: bytes past EOF inside the last chunk are zero (truncate-shrink zeroes the tail).
- No snapshot/mirror for this drive. If the card resets, drive contents are gone.

## 6. Measurements (single run, 2026-12-02)

Setup: GPU 1 in PCIe x1, VRAM payload 1 GB, 128 MB file, 1 MB sequential blocks, 2000 random 4 KB ops,
`FILE_FLAG_NO_BUFFERING | WRITE_THROUGH`, Pentium G4400 / 8 GB host. Not repeated; treat as indicative.

| Target | Seq write | Seq read | Rand 4K write | Rand 4K read |
|---|---|---|---|---|
| vramfs (Z:) | 615 MB/s | 487 MB/s | 10.6k op/s (95 us) | 10.0k op/s (100 us) |
| memfs, RAM (Y:) | 272 MB/s | 990 MB/s | 29.6k op/s (34 us) | 71.1k op/s (14 us) |
| SATA SSD (I:) | 60 MB/s | 128 MB/s | 1.4k op/s (707 us) | 0.9k op/s (1148 us) |

Reading: ~4-10x over the SSD, 2-7x slower than RAM on reads/random. Random 4K is latency-bound
(one blocking `cudaMemcpy` per op ~ 95 us); sequential is bounded by the x1 link and pageable copies.
Data verified only by a per-block header check (`verify_bad = 0`), not a full compare.

Incremental sync (unit test, 1 KB slots, 8-slot window): 3 contiguous writes -> 1 range, 3 KB moved
(not 8 KB); idle sync moves 0; one overwrite moves 1 KB; carry writes are not tracked; recover from an
incrementally built mirror restores correct data. Correctness test, not a throughput benchmark.

### 6b. Regenerate on the card vs copy over x1 (single run, 2026-12-02, spare card = dev 1)

`core/saturn_regen.cuh`: `sa_regen_ranges` fills slots from (seed, addr) with the canonical integer generator;
only the id list (4 B/cell) crosses the link. Bench: `bench/saturn_regen_bench.bat` (raw: `bench/saturn_regen_result.txt`).
Cell = slot, N = 2304, regen time includes ids upload + launch + sync; copy = host -> VRAM (per-cell `sa_slot_write`
from pageable memory, or one bulk copy from pinned memory = best case).

| cell | K cells | payload | regen | copy per-cell | copy bulk pinned |
|---|---|---|---|---|---|
| 4 KB | 277 | 1.1 MB | 0.05 ms | 11.9 ms | 1.5 ms |
| 64 KB | 277 | 17 MB | 0.26 ms (71 GB/s) | 32 ms | 23 ms |
| 1 MB | 16 | 16 MB | 0.23 ms | 24.7 ms | 22.6 ms |
| 1 MB | 277 | 277 MB | 2.9 ms (99 GB/s) | 460 ms | 369 ms |
| 1 MB | 2304 | 2.3 GB | 23.7 ms (102 GB/s) | skipped (size cap) | - |

Reading: bulk copy tops out near 750 MB/s (the x1 link); regen is VRAM-write-bound (~100 GB/s, card peak is 112) with a
fixed floor of ~25-45 us per call. Regen loses or ties only for a handful of 256 B cells. Cells were verified by reading
back up to 24 sampled cells per row and comparing every word to the CPU generator (all ok); not a full-table compare.
Single-cell copy rows (K=1) are not reliable: pageable `cudaMemcpy` can return before the DMA finishes.
Caveat: this only applies to data that IS a function of (seed, addr). Embeddings are not.

Route check (`bench/gpu_p2p_bench.bat`, single run): `cudaDeviceCanAccessPeer` = 0 both ways, so GPU0->GPU1 is staged through host by the driver. Landing bytes in GPU1: host pinned ~750 MB/s, host pageable ~600-740, `cudaMemcpyPeer` 0->1 ~690-730 MB/s at 16-128 MB (about 380 MB/s at 1 MB). Both cards report PCIe gen3 x1 in nvidia-smi. So VRAM->VRAM through the driver is no faster than host->VRAM; only not crossing the link (regenerate) beats it.

End-to-end (`bench/saturn_sync_e2e.bat`, single run, dev0 sender -> dev1 receiver, in one process): handshake ok both ways; each card builds the initial table from the same seed, 0/2304 cells differ. Patch = hello + seed + ranges (124-4084 B for 16-1152 dirty cells); the receiver regenerates on its own card. Full-table per-cell device hash compare after apply: 0 bad in every run; a wrong seed on the receiver was detected (49-50 of 49-50 cells). Receiver cost vs `cudaMemcpyPeer` of the same ranges: 0.02-0.25 ms vs 0.6-36 ms (4 KB cells), 0.12-0.95 vs 3-185 ms (64 KB), 0.19-11.9 vs 38-2199 ms (1 MB), i.e. 24-220x. Not measured: a real transport (the wire buffer is handed over in memory), sender-side mutation cost (not part of the link path), different machines.

Two processes (`bench/saturn_sync_proc.bat`, single run): sender (dev0) and receiver (dev1) are separate processes over TCP 127.0.0.1, framed messages HELLO / SETUP (cell_bytes must match; the receiver rejects a mismatch) / PATCH / RAW / VERIFY. After every step the sender's per-cell table hash is sent and compared with the receiver's: 0 differing cells in all rows. Round trip of a PATCH (send + decode + regenerate + ack): 0.19-0.23 ms for 16-1152 dirty cells of 4 KB, 0.23-1.3 ms for 64 KB, 0.31-12.3 ms for 1 MB (rx apply is almost all of it for large cells). Baseline RAW (D2H + TCP + H2D of the same cells): 0.8-42 ms (4 KB), 5-305 ms (64 KB), 72-1236 ms (1 MB; 1152 cells skipped, > 320 MB). Loopback TCP is far faster than a real network, so RAW is flattered; the PATCH wire stays 124-4044 B. Not measured: a real network or second machine, concurrent traffic, failure/reconnect.

API pitfall found while writing this: `sa_slot_read/write` take ONE slot (off+len must stay inside `slot_sz`) and return `SA_ERR_ARG` for a multi-slot range; a caller that ignores the return value silently moves nothing. Use one `cudaMemcpy` on `d_base + start*slot_sz` for a contiguous range.

## 7. Known limitations

- Volatile: VRAM and the DRAM mirror vanish on power loss / driver reset / reboot. For persistence a
  disk copy is required (see roadmap 1).
- Window <= 2304 slots; carry slots are untracked and dropped on recover.
- Synchronization is local (VRAM -> DRAM mirror). Remote apply exists in-process only (`satree_remote.h`: sender/receiver in one test binary, different shapes); no transport and no real second device wired yet.
- Single-threaded store; vramfs serializes everything under one lock.
- `cudaMemcpy` from pageable memory in the hot path; no async, no pinned staging for file I/O.
- Which physical card is "spare" is the user's call (`VRAMFS_DEV`); VRAM shared with a resident model
  (e.g. embedding model ~0.5 GB) must be budgeted: load the model first, then init the store.
- An older prototype exists in the tree (`tools/winfsp_vram.c`, 2026-11-22). It was not touched or
  compared; reconcile before deleting either.

## 8. Roadmap (priority order)

1. **vecstore (persistence + resident vectors).** Embedding records = 768-dim fp16 = 1,536 B plus key.
   Append-only log on SSD is the source of truth (batched writes, flush); VRAM holds a resident copy
   loaded at startup (~2 GB over x1 ~ 4-5 s). Records never straddle a chunk: a 1 MB chunk holds 682
   vectors (~1 KB tail waste, <0.1%); 2 GB holds ~1.4 M vectors. Cold overflow stays on disk only.
2. **GPU brute-force top-k (cosine)** over resident vectors via `sa_devptr`. Only the query (3 KB)
   crosses the link in and the top-k out. Queries are rare and keyword-style, so no ANN index first.
   Measure latency before deciding anything more complex.
3. **Remote apply for satree.** (Done in-process: `core/satree_remote.h`, handshake = N + W + probe hash of the integer generator; patch = ranges + seed, receiver regenerates. Remaining: transport + real second device.) Second side (another card, or disk) receives `(start,len)` ranges and
   rebuilds in its own shape. Add a handshake that exchanges only `N` and checks the shape product.
4. **Auto sync policy.** Timer / dirty-threshold triggered `sa_sync_dirty`; fail loudly on `faulted`
   and offer automatic `sa_recover` with an explicit report of what carry data was dropped.
5. **Chunk size as a runtime parameter** with 2304-cell table fixed (512 KB chunk => 1.1 GB table).
6. **Measure before optimizing I/O.** Repeat the bench (multiple runs, bigger file), then try pinned
   bounce buffers for sequential I/O. Add a small DRAM cache only if random-small workloads matter in
   practice; the intended workload (resident, low query rate) probably does not need it.
7. **Robustness.** Thread-safe store (per-slot or sharded locks), multi-process behaviour of vramfs,
   crash/driver-reset tests, full-content verification pass, subdirectory support in vramfs.
8. **Exhaustive satree check.** Current sweep verifies every 17th of 8,192 ordered factorizations of
   2304; make a full run part of CI (cheap).
