# TENSOR-PROOF — 2026-12-06

Scope: DWGLS **tensor field only** (field bytes, pointer/reader, capo/tesseract,
KIS slot, resolution, residency/RSS, pass-through). **No ANN / vector search.**
Trace target: the "Field ที่มีชีวิต" summary doc (Ch.4–Ch.9, Ch.16 tensor claims).
Gate: card `task-t05e98320` — 15 gates answered in the plan; proofs below are
oracle-vs-source (GGUF) or math, never `f(x)==f(x)`.

Inputs (real):
- `I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack` — 728.1 MiB (763.5 MB), 1182 capos, cell 34 B
- `I:/model/Qwen2.5-0.5B-Instruct-Q8_0.gguf` — 644.4 MiB
- Reruns are single-shot on this 7.9 GB box; numbers are receipts, not benchmarks to trust blindly.

Artifacts created (git-ignored build output is regenerable):
- `tools/tensor_multireader_bench.c` → `build/tensor_multireader_bench.exe`
- rebuilt `build/tess_window_bench_proof.exe` (from `tools/tess_window_bench.c`)
- rebuilt `build/test_cube_wire_proof.exe` (from `tests/test_cube_wire.c`)

---

## P1 — "N pointers = N× throughput, lock-free by construction" (doc Ch.6)

Tool: `tools/tensor_multireader_bench.c` — field loaded to RAM once, T = 1/2/4/8
threads each sum a **disjoint** slice at stride 16 (touches every page).
Oracle = same strided read run **sequentially** over each slice bound.

```
build\tensor_multireader_bench.exe I:\model\qwen2.5-0.5b-instruct-q8_0.tesspack --mb 256

  T     sec      GB/s   scaling   correct
  1    0.020    13.74     1.00x    OK
  2    0.019    14.50     1.06x    OK
  4    0.028     9.64     0.70x    OK
  8    0.021    12.85     0.93x    OK
verdict: concurrency correctness PASS (oracle match)
```

**Result**
- Correctness under concurrency: **PASS** — no corruption, no race (every slice sum == serialized oracle).
- Throughput scaling: **FLAT, not N×** (~13–14 GB/s ceiling at T=1 already). Memory-bandwidth bound.
- **Verdict:** "lock-free by construction" (no corruption, no lock) = **CONFIRMED**. "N× throughput" = **FALSIFIED** — the honest framing is *no lock contention / no blocking*, **not** *linear speedup*. Serving N readers is bus-bound.

### P1b — 1 core vs many cores / shared single cache (extends P1)

Hardware on this box: Intel Pentium G4400, **2 cores / 2 threads**, L3 = 3 MB
(shared), L2 = 512 KB. T=4/8 oversubscribe; max real CPU parallelism = 2×.
`--shared` = every thread reads the SAME set (models N cores on one hot set
that can live in the shared L3). `--reps` lifts tiny runs off the 1 ms timer floor.

```
working set FITS L3 (2 MB, reps 100):
  shared     T=1 5.69 · T=2 14.20 · T=4 14.92 · T=8 34.14 GB/s
  disjoint   T=1 12.90 · T=2 37.49 · T=4 28.07 · T=8 55.75 GB/s
working set EXCEEDS L3 (256 MB, reps 4):
  shared     T=1 12.30 · T=2 13.51 · T=4 14.15 · T=8 13.59 GB/s   (flat)
  disjoint   T=1 13.27 · T=2 14.00 · T=4 13.47 · T=8 14.69 GB/s   (flat)
```

- Set **> cache** → flat ~13–14 GB/s regardless of thread count (shared or disjoint) = **DRAM bandwidth wall**.
- Set **≤ cache** → 30–55 GB/s, **above** the DRAM wall → cache-served; multi-thread gains are real.
- **Verdict:** multi-core scaling is gated by **whether the active set fits the shared cache**. Below the wall it scales; above it no thread count helps. (2-core box → exact ratios noisy; T>2 oversubscribes, so ratios >2× are cache-hit throughput, not CPU speedup.)
- **Consequence:** "breathing"/window views keep the active set tiny (P2: 0.8 MB peak ws) — that is what keeps a multi-core working set *inside* cache.

---

## P2 — "distance is policy, no cache, no eviction" (doc Ch.7, Ch.16)

Tool: `tools/tess_window_bench.c` (pre-existing, rebuilt from current source).
Whole-file mmap vs page-aligned window views over the same 256 MB of tensor bytes.

```
build\tess_window_bench_proof.exe I:\model\qwen2.5-0.5b-instruct-q8_0.tesspack --mb 256 --passes 2

path                sec    want MB/s   peak ws MB
mfile-linear       0.092     2792.3      256.3     whole-file mmap
winview            0.104     2467.9        0.8     window views (unmap on leave)

full scan: whole-file mmap peak ws 256.3 MB vs window views 0.8 MB (312x smaller)
residency probe:
  window 0: ws 0.1 -> 0.8 MB · window i resident 173/173 · window i+1 already 0/173 pages
  window 1: ... same · window i+1 already 0/173 pages
```

**Result**
- Residency == bytes actually faulted (mmap ws tracks scan size); window views hold **0.8 MB** for the same scan (**312× smaller** peak working set).
- After a view is released, the next window is **0/173 pages resident** → pages are dropped. **Eviction is real**, at the view/unmap boundary + OS page cache.
- **Verdict:** "no cache / no eviction / never evict" = **FALSIFIED physically**. True statement: the *address space* never moves data on read (see P3); the *physical layer* faults pages in/out and evicts at unmap. "distance = policy" is a **conceptual locality model**, not a shipped eviction policy — there is no `curse` / distance-weight code in the repo.

---

## P3 — "focus read = 1:1 at every position; reading moves no bytes" (doc Ch.4/5)

Tool: `tests/test_cube_wire.c` — opens `.tesspack` (zero-copy), resolves **every
block** of a real tensor through the geometry (`tess_resolve_multi`), compares
byte-for-byte to the GGUF source. Plus SHA-256 of the pack before/after the run.

```
build\test_cube_wire_proof.exe Qwen2.5-0.5B-Instruct-Q8_0.gguf ...tesspack token_embd.weight
Tensor 'token_embd.weight': dtype=8 csz=34 bytes=144643072 blocks=4254208
Capos for 'token_embd.weight': 206 · Multi-cube view: 206 capos (zero-copy)
RESULT: IDENTICAL (zero-copy multi-cube resolve == GGUF)

pack sha256 before = DAE4E96913BEA01E4C70C8D4F6299F47AE2877D1C1181E6F4472A1868432109D
pack sha256 after  = DAE4E96913BEA01E4C70C8D4F6299F47AE2877D1C1181E6F4472A1868432109D
field unchanged    = True
```

**Result**
- All **4,254,208 blocks (144,643,072 B)** resolved via geometry and **byte-identical** to source. Focus read is lossless at every position.
- Pack hash identical before/after → **reading does not mutate the field**, no byte movement.
- **Verdict:** "focus = 1:1 lossless" and "read moves nothing" = **CONFIRMED** (for the shipped mmap path). The `breathing_fs.h` **MIGRATE (wrap-relocate)** path is a *different, unused-in-serve* code path — the doc's "no relocation" holds for serving, not for that separate API.

---

## P4 — "cmp ratio is a category error" (doc Ch.8)

Observation on the same real pack (no new code): the field stores the source
block **verbatim** and the pack is **larger** than the source.

- Q8_0 block = 34 B; pack cell size = **34 B** (raw, not re-encoded).
- Source GGUF 644.4 MiB → pack 728.1 MiB → **ratio 1.13× ≥ 1.0**.
- P3 shows payload byte-identical → **pass-through**, no compression attempted.

**Result**
- Field does no compression; container overhead makes it slightly larger. This matches the project's pass-through rule (`ratio ≥ 1.0 → raw`) — **ratio is computed and meaningful at the payload layer**.
- **Verdict:** "ratio is a category error" is true only for the *address* ratio (no observer reading all cells). It is **false** for the *payload* ratio, which the field reports and acts on (pass-through). The doc conflates the two.

---

## P5 — Haunt: 1 active pointer + N dormant shadows (doc Ch.4/6; owner model 2026-12-06)

Tool: `tests/test_haunt_swap.c` (new, `make haunt-swap`). 8 capo windows
("shadows") in the pack; a swap points the window view at shadow j (map+touch).
Oracle = an independent `fread` of the same window bytes.

```
build\test_haunt_swap.exe ...tesspack 8
8 shadows · cell 34 B · window 705024 B
peak ws 0.93 MB (start 0.07, one window 0.67 MB, K=8 shadows)
avg swap cost 1.25 ms over 24 swaps (O(1), K-independent)
=== Results: 81 PASS, 0 FAIL ===
```

- (A) target window **COLD** before each swap (0 resident) · (B) all view pages **HOT** after ·
  (C) view read == fread oracle for all 8 shadows × 3 rounds (**lossless**) ·
  (D) peak ws ≈ **ONE** window (0.93 MB, 1 active) across K=8, not K windows → **expel is real** ·
  (E) swap cost O(1).
- **Verdict:** the Haunt model holds on the real field — one active pointer, N dormant shadows, materialize on swap, prior released. **Reframes P1:** shadows are *not* concurrent readers, so "N× throughput" was never the target; the target is O(1) switch with a bounded working set.

Falsifiability (rules.md #25):
- self-poison `--corrupt` (flip the oracle) → 3 FAIL, detected.
- **core mutation**: `core/geo_tess_window.h` window pointer `+1` → 12 FAIL (test red); reverted → 81 PASS.

---

## P6 — reshape = view switch, no repack (doc Ch.9/15; corrected "FPGA" meaning)

Tool: `tests/test_reshape_pack.c` (new, `make reshape-pack`). A real capo window
(20736 cells × 34 B) read through 5 views (order builders reused from
`core/multi_view_container.h`).

```
build\test_reshape_pack.exe ...tesspack 200
  view row_major/col_major/diagonal/stride37/level_major  bijection OK
  view ...                                                reconstruct == direct OK
  full window 20736 cells: sequential(row) 60.4 ms · strided(stride37) 96.3 ms → 1.59x
=== Results: 11 PASS, 0 FAIL ===   (stable 1.59x / 1.97x across runs)
```

- (A) all 5 views are bijections of [0,20736) · (B) read-through-view then the inverse == the direct read (lossless re-index; **repacks nothing**) · (C) the matched (sequential) view is **1.6–2.0× faster** than strided on the same cells.
- **Verdict:** "reshape = fixed topology + adaptive view" holds on the real pack — switching views moves no bytes and has a real, reproducible locality effect. This is the corrected meaning of the doc's "FPGA" (not silicon).

Falsifiability: `--break` (duplicate one order entry) → bijection NO + reconstruct DIFF, detected.

---

## Net effect on the doc (tensor side)

| Claim (doc) | Verdict | Evidence |
|---|---|---|
| Focus read 1:1 lossless at every position | CONFIRMED | P3, 4.25M blocks byte-identical |
| Reading moves no bytes / no relocation (serve path) | CONFIRMED | P3, pack sha256 unchanged |
| Pass-through; field does not compress | CONFIRMED | P4, 34 B raw block, ratio 1.13× |
| Lock-free / no corruption under N readers | CONFIRMED | P1 correctness PASS |
| "N pointers = N× throughput" | **FALSIFIED** | P1 flat scaling |
| "no cache / no eviction / field never evicts" | **FALSIFIED** | P2, 312× ws gap + 0/173 after unmap |
| "cmp ratio = category error" (payload) | **FALSIFIED** (address-only) | P4, ratio computed + used |

## Not proven here (out of tensor scope or untested)
- "1 step = 1 level" geodesic metric: no code in `core/` (grep 0 hits) — conceptual only.
- FPGA — **corrected meaning (owner 2026-12-06): NOT silicon.** = a fixed topology + adaptive shape (reshape-per-situation) container. In-repo this is the multi-view container: `core/multi_view_container.h` (store once in the 20736 square; views are read-orders; `mv_router(hint)` picks the view; switching never repacks) + `core/geo_diamond_field_v4.h` `dfield_reshape()` (atomic shell remap). Doctrine: `docs/TIMELINE_WORKING_MODEL.md:245` ("สนามนิ่ง — ข้อมูลเคลื่อน"). View-bijection proof = 12 PASS on the synthetic MVContainer (POC, not wired to the real pack); the "read moves no bytes" half is P3. No hardware/LUT claim.
- Goldberg "subdivide to level N, rules identical": needs a ≥3-level test.
- Layer-pattern hybrid KV routing: model reduces KV (sliding window), not DWGLS; not wired.