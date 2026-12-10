# HANDOFF-CURRENT — read this FIRST

> Fixed entry point for any session / any platform. Overwrite at the end of each session.
> Do NOT search the repo to find state — this file IS the state. Read only the links you need.

updated: 2026-12-10  ·  repo: I:\DWGLS-native-fs  ·  branch: feat/geo-native-fs  ·  HEAD: e887af1 (pushed)
<!-- claims:start -->
## Session claims (parallel agents) — a claim only blocks its own task
| agent | claimed (UTC) | ttl h | task |
|---|---|---|---|
<!-- claims:end -->

## Session 2026-12-08..10 (spanning field + geometry records) - do not redo
- **molab Linux run** (`docs/MOLAB-LINUX-TEST-2026-12-08.md`): full suite on the RTX PRO 6000 box - 210 pass / 4 fail (all box limitations) · userfaultfd lazy fill landed for POSIX (`core/breathe_commit.h`, verified 5/0 on WSL2 kernel 6.18, eager fallback in the gVisor sandbox) · GPU llama stack built and benched (7B dense, 30B-A3B MoE 271 t/s tg).
- **Ring checkpoint ladder** (`docs/RING-CHECKPOINT-LADDER-2026-12-08.md`): the 10 < 30 < 120 < 360 < 1440 repeater over the 1440 frame ring (x3,x4,x3,x4), all 1440 ordinals checked; the time identity 86400 x 24 = 1440^2 = 20736 x 100 recorded. Implementation still open (decisions 1-4 in the doc).
- **UST-flip** (`docs/UST-FLIP-2026-12-08.md`): Wilson is uniform at the noise floor, Kruskal deviates ~6x; tau(8x8) = 126231322912498539682594816 (two independent implementations agree).
- **Spanning field** (`docs/SPANNING-FIELD-2026-12-10.md`, `experiments/spanning-field-2026-12-10/`): onion (BFS) tree wins both metrics (box26 54.3 steps / 1.88x); bonds are the strongest lever (256 bonds -> 46.2 steps); locked routes survive churn and keys can only break, never misdirect; checkpoints and flip-WAL replay bit-identically; DFS order is the only good bake order (4.8 lines vs 52.0 BFS); real tensor roundtrip identical for every order. Delegated probes: `experiments/recall-2026-12-10/`, `experiments/checkpoint-2026-12-10/`.
- **Geomatrix scale** (`docs/GEOMATRIX-SCALE-2026-12-10.md`): the 12^4 ladder is subdivision, not shrink/expand; 162 = icosphere F4 vertex count (128 cells per vertex); hexagonal cylinder 3456 x 3 = antipodal half; dodecahedron 12 x 1728, 3456 x 6; L3 field 1440^2 noted with its caveat (1620 is the zero-fill, V(8) = 642).
- **Xray/hourglass recheck** (`docs/XRAY-HOURGLASS-RECHECK-2026-12-10.md`): entropy_xray is an ordinal hash (retirement correct); hourglass fold GATE 1 FAIL again on real weights; stride codec PASS; the notebook's void-ledger model independently compiled 20/0 and 31/0; parking asymmetry measured; 0 is a value (keeping zeros inverts, dropping them loses).
- **Second time** (`docs/SECOND-TIME-2026-12-10.md`, `experiments/second-time-2026-12-10/`): the fibo_spine barrier mechanism holds (18/0), but the effective bridge period is 11 calls not 12, and `PIPE_FLAG_BRIDGED` is never cleared in global mode.
- **OpenBot field_pack** (`I:\OpenBot\Data\Shared\experiment\container-pack\`): the pasted `field_pack.py` was completed and run (reader replays the tree from the manifest, locked routes survive, END is the address); `HANDOFF-FIELD.md` written there with its own next steps.

### Next actions added 2026-12-10
1. **fibo_spine convention decision**: re-enter at 0 or 1, and clear `PIPE_FLAG_BRIDGED` on wrap (`docs/SECOND-TIME-2026-12-10.md`). Changes `tests/test_fibo_checkpoint.c:91-92`.
2. **Spanning field, semantic side**: tree over the semantic bucket graph (anchor centroids as nodes) needs a real anchor file; tombstone registry to retire locks; decide the step-cost model (O(1) hop vs distance) before re-ranking families; wire recall end-to-end with a real state card + KV base.
3. **Ring ladder implementation**: decisions 1-4 in `docs/RING-CHECKPOINT-LADDER-2026-12-08.md`.

## State in one line
**Integration phase (2026-12-07)**: หยุดเพิ่ม geometry ใหม่ — เช็ค/ต่อของที่พิสูจน์แล้วให้มี consumer ก่อน. วัดได้: `core/` 251 headers → serve-reachable 82 · non-test-not-serve 91 · ไม่มี consumer 78. กฎใหม่ "WIRING GATE" มีผลทั้ง `I:\DWGLS-native-fs` และ `I:\tools` (`.agents/rules.md` §Wiring gate · `I:\tools\AGENTS.md` §0 · memory #8555).

## REPO-1 slice (2026-12-07, commit 2568aaf) — do not redo
- `tools/tesspack_server.c`: packed tensor → **demand-filled region** (`breathe_reserve_fill`) + pinned capo index cube (`TessMultiCubeView`); page fault de-scatters only that page from the pack. No whole-tensor unfold. ONION / source-GGUF / zero paths unchanged.
- `core/breathe_commit.h`: Windows = pagefile section mapped twice (main `PAGE_NOACCESS` until filled through the writable alias, then protection flips; same-page faults spin on per-page state). `breathe_decommit` = discard + re-hide (refill on next touch). POSIX stays eager.
- Receipts: `make demand-tensor` → `test_demand_tensor` 9/9 on `qwen2.5-0.5b` pack (0 pages at reserve · 1 MiB read exposes ~1 MiB · full read == resolver oracle · decommit/refill byte-exact · 8 concurrent readers 0 bad). Mutation check: fill disabled → 3 FAIL. `make test-smoke` 16/0.
- Server A/B (same prompt, same 16 tokens as baseline): assemble 6822 → 18 ms · RSS after load 1429 → 76 MB · steady commit 835 → 198 MB · working set 1440 → 1669 MB.
- Still open (independent): llama Q4_K repack penalty (S3) · GPU user-buffer abort (S4) · windowed pack residency to cut the steady-state working set.

## Residency + ring slice (2026-12-07, commits a6dc612 · 4dad850) — do not redo
- `test_ring_compat` (E0): stride-37 full cycle on 1440/1152/2304/1728/720/576/3456; all split 12 faces + 3 rails; 1440 and 720 do NOT tile the 20736 capo (remainder 576), 1152 x18 / 2304 x9 / 1728 x12 / 576 x36 / 3456 x6 do. GEO_FAST 70/0.
- `test_serve_window` (E1): window context (pinned capo index cube + phase offset k) over `breathe_reserve_fill`; oracle independent (synthetic field from F(logical), capo bytes built with inverse stride 16813). Proves k=0, k=one capo, interleaved contexts, invert bounds, slide refused while live, past-the-end loud error. 10/0; mutation (+1 logical) → 4 red.
- `breathe_decommit` now batches one discard + one `VirtualProtect` per region (per-page calls flushed the TLB ~190k times → multi-minute hang on a 763 MB decommit).
- `TESS_IDLE_DECOMMIT` + `TESS_IDLE_TRIM` in the server: after a response, decommit the demand regions, then `EmptyWorkingSet`. Measured on qwen2.5-0.5b (pack on SSD): idle WS 1677 → 1176 MB (decommit) → **1 MB** (trim); next request returns the same 16 tokens, prompt eval 1230 vs 1162 ms. On HDD/cold cache the refault is the cost. `TESS_PACK_DISCARD` had no effect on Windows read-only views (kept for POSIX `madvise`).
- Blocked/next: a capo-phase offset in serve needs a defined multi-model pack layout (index capo ids per model) — owner decision. E4/E5 (fibo prefetch, rail gate) need a measured decision problem before wiring.

## Later on 2026-12-07 (2c22e46 · 564ac2e · 64083a2)
- `docs/HEX48-2026-09-28.md` (`2c22e46`): ปิดช่อง experiments index · verdict ของ `claim_check.py` (hexagon fan → เพดาน 32) แยกจาก 48 อีกสองแบบที่ owner จำได้ (12 จุด × 4 levels · 3 towers × 4×4)
- **BAKE-1** (`564ac2e`): `tools/bake_rdh_scan.c` + `make bake-rdh-scan` · qwen3-0.6b + qwen2.5-0.5b: remainder 0 ทุก tensor (no gap/overlap), coverage 22.9% / 21.7% → RDH เป็น signature ไม่ใช่ unique index · D2 evidence: cell size หารลงเสมอ, 48/144 ไม่ลง, 256 ลงเฉพาะโมเดลนี้
- **bub** (`64083a2`): pop set เป็น parameter (`0x0E` default = เดิม, `0x1E` = full) หลัง owner อนุญาต 2026-12-07 · `test_bub` 31/0 · WIRE-A gate 3 ยังเปิด (ไม่มี serve consumer ที่ซื่อสัตย์) · sidecar/LoRA: `llama_adapter_lora_init` + `llama_set_adapters_lora` มีจริงทั้งใน `llama.h` และ export ของ `build/llama_zc2/llama.dll`
- **LoRA sidecar** (`63ddbe4`): `tesspack_server` รับ `TESS_LORA` / `TESS_LORA_SCALE` / `TESS_LOGIT_HASH` · adapter `colab-pack/verify_lora.gguf` บน qwen2.5-0.5b pack: prompt-logits hash เปลี่ยนที่ scale 1 (`cfa4db89…` → `e48b90fe…`), token เปลี่ยนที่ scale 4 · base weights และ pack bytes ไม่ถูกแตะ · ข้อควรระวัง: `llama_set_adapters_lora` assert ถ้า `scales == NULL` (`llama-context.cpp:3849`)
- **Records** (`a381c0e`): `docs/SV-EMBED-2026-12-02.md` ปิดช่องสุดท้ายของ experiments index · `docs/MOLAB-GPU-CHECKLIST-2026-12-07.md` สำหรับทดสอบบน RTX PRO 96 GB
- **test-tess ปิดครบ** (`4f23a2d`): `scale_factor=0` ทำให้ `% 0` → SIGFPE (core bug ไม่ใช่แค่ test เก่า) แก้เป็นถือ 0 = W=0 · group runner rebuild เมื่อ `core/*.h` ใหม่กว่าก็ binary → `make test-tess` **32/0** (เดิม 30/2 ที่ถูกเรียกว่า "ของเดิม")
- **molab Linux run** (`docs/MOLAB-LINUX-TEST-2026-12-08.md`): รันทั้ง suite บน RTX PRO 6000 96GB box ผ่าน marimo kernel — **210 pass / 4 fail** โดย 4 ที่เหลือเป็นข้อจำกัดของกล่อง (ไม่มีไฟล์โมเดล, ไม่มี llama headers) · แก้ portability 8 จุดระหว่างทาง (`8f64602`, `223122f`, `1111425`, `b7187c7`) · GPU llama stack ทำงาน (llama-bench CUDA, sm_120)

## Wiring phase (2026-12-07) — อ่านอันนี้ก่อน
- Sheet หลัก: `docs/WIRING-CHECKLIST-2026-12-07.md` · handoff เต็ม: `docs/HANDOFF-2026-12-07-wiring.md`
- บอร์ด: `task-t2f01ba0c` WIRE-0 (pinned, = ตัว gate) · `task-tf35979ef` WIRE-A (bottom-up container, core แล้ว เหลือ consumer) · `task-t30e131ed` WIRE-B (islands → product include) · `task-tf36e218b` BAKE-2 (rev 3, ยัง BLOCKED รอ owner)
- Commit วันนี้: `70b0823` octa frame + `tess_resolver` O(1) inverse · `ef9d8f3` L-block 3D · `b534f52` Moore closed-loop · `931cdac` bottom-up container เข้า core + checklist
- Receipts: `test_octa_frame` 284/0 · `test_lblock3d` 450/0 · `test_moore` 720/0 · `test_bub` 20/0 · geo-fast 68/0 · geo 71/0 · walk 17/0 · tess 30/**2 (ของเดิม)**

## State ปิดท้ายรอบก่อน (2026-12-02, ยังจริง)
Saturn-Assist (spare-GPU VRAM as DRAM extension) now has a working sync path: handshake + range patch + regenerate on the receiver, verified GPU0->GPU1 in-process and as two processes over TCP loopback. Geometric Arrow (2026-11-29) is unchanged and parked; ANN items below still stand.

## Tensor proof (2026-12-06) — doc hardening, receipts: docs/TENSOR-PROOF-2026-12-06.md
- CONFIRMED (tensor side): focus read 1:1 lossless (token_embd.weight 4,254,208 Q8_0 blocks byte-identical vs GGUF); read moves no bytes (pack sha256 unchanged); pass-through (cell 34 B = raw Q8_0 block; pack/source 1.13x); lock-free correctness 1/2/4/8 readers; Haunt model (test_haunt_swap 81/81 — 1 active shadow, peak ws 0.93 MB for K=8, swap O(1), view read == fread oracle).
- QUALIFIED/FALSIFIED: "N pointers = Nx throughput" is CACHE-GATED (2-core G4400, L3 3 MB): set > cache = flat ~13-14 GB/s any T; set <= cache = 30-55 GB/s. Haunt reframes it — shadows are not concurrent readers. "no cache / no eviction" FALSIFIED (window views 0.8 MB vs whole-file mmap 256.3 MB; next window 0/173 pages after unmap).
- Mutation check done (core +1 shift -> red, reverted). P6 reshape = view switch on the real pack (test_reshape_pack 11/11: 5 views bijective, read==direct, seq 1.6-2.0x faster than strided; --break detected). Tools: tools/tensor_multireader_bench.c, tests/test_haunt_swap.c, tests/test_reshape_pack.c (make tensor-multireader / haunt-swap / reshape-pack); rebuilt build/tess_window_bench_proof.exe, build/test_cube_wire_proof.exe. No commit made.

## Last stretch (2026-12-02) — done, committed locally
- f3fe19a core/satree_remote.h + tests/test_satree_remote.c + experiments/regen-determinism-2026-12-02/
- 5137db8 core/saturn_regen.cuh (kernel: regenerate ranges into VRAM slots) + bench/saturn_regen_bench.*; C++-safe casts in saturn_assist.h; SR_HD macro in satree_remote.h
- 500db7f bench/gpu_p2p_bench.* (route check)
- 40047fd bench/saturn_sync_e2e.* (GPU0->GPU1, one process)
- 13acd10 bench/saturn_sync_proc.* (sender/receiver as two processes over TCP)
- Doc of record: docs/SATURN-ASSIST.md (sections 6b, new file rows, roadmap item 3 marked done in-process)

## Measured facts (single runs on this box; do not re-measure blindly)
- Determinism (regen-determinism-2026-12-02/FINDINGS.md): integer generator (splitmix64) is bit-identical on CPU, GPU0, GPU1, any block size/flags. Float sinf/expf/powf differ CPU vs GPU always; float +,* match CPU only with --fmad=false. Probe hash for seed 0x5A7B4E2304 over 2304 cells = dc9af84513bbb57a. Untested: different GPU architectures / drivers / machines.
- Regenerate vs copy into VRAM (bench/saturn_regen_result.txt): copy tops out ~750 MB/s (PCIe x1); regen ~100 GB/s (VRAM-write bound), floor ~25-45 us/call. Only a few 256 B cells tie or lose.
- P2P: cudaDeviceCanAccessPeer = 0 both ways; cudaMemcpyPeer 0->1 is staged via host (~690-730 MB/s large, ~380 MB/s at 1 MB). Both cards report gen3 x1. VRAM->VRAM is no faster than host->VRAM.
- Sender/receiver, 2 processes over TCP loopback (bench/saturn_sync_proc_result.txt): PATCH round trip 0.19-0.23 ms (4 KB cells), 0.23-1.3 ms (64 KB), 0.31-12.3 ms (1 MB), wire 124-4044 B; RAW baseline 0.8 ms-1.2 s for the same cells. Full-table per-cell hash compare: 0 bad everywhere; wrong seed on receiver is detected (in-process e2e). Loopback flatters RAW.

## Design rules that fell out
- Regenerate only data that is a pure function of (seed, addr): integer generator only. Embeddings are NOT such data: keep resident/copied (roadmap 1-2).
- Cell size is part of the content: SETUP message makes the receiver reject mismatched cell_bytes.
- Shapes are local; only N (and W, probe) are exchanged. Ranges are plain linear addresses.
- sa_slot_read/write move ONE slot (return SA_ERR_ARG on multi-slot ranges) — always check the return value; use cudaMemcpy on d_base+start*slot_sz for a range.

## Next action (do this first)

**สายงานหลัก (repo serve/wiring):**
1. **REPO-1** `task-tc151486c` (rev 4) — frame-granular handoff landed in 2568aaf (see the slice section above). Remaining acceptance: CPU tps within 5% of llama-cli needs llama's Q4_K repack layout (S3) or the file loader; GPU ngl99 blocked on user-buffer placement (S4). Next lever: windowed pack residency to cut the 1669 MB steady working set.
2. **WIRE-A consumer** `task-tf35979ef` — `core/geo_bub.h` ยังไม่มีคนเรียก (ปิด gate 3)
3. **REPO-2** dramtile → **REPO-3** `jet_select` (0 include) → **REPO-4** multi_view/breathing residency
4. **BAKE-1** `t3adb1bb8` (report-only, เริ่มได้) → **BAKE-2** `tf36e218b` **รอ owner**: ลำดับ order-1 (4 cells / 4 L orientations) ของ recursive-Hilbert/Moore-through-centroids จากรูป

**ค้างจาก 2026-12-02 (Saturn สายเดิม, ยังไม่ทำ):**
5. Cross-machine run: `build\saturn_sync_proc.exe rx <dev> <port> <cell>` เครื่องหนึ่ง, `tx <dev> <port> <cell> <host>` อีกเครื่อง (ได้คำตอบ cross-architecture determinism ด้วย)
6. Roadmap 4: auto sync policy (timer / dirty threshold) + fail loud on `faulted`, รายงาน dropped carry data บน `sa_recover`
7. ยังไม่ต่อ: transport reconnect/failure, concurrent traffic, vecstore (roadmap 1), GPU top-k (roadmap 2) — พวกนี้คือ consumer จริงของ resident VRAM
8. ตัดสินกับ Win: push commit local? (branch มีของค้างของ tool อื่นด้วย — commit เฉพาะไฟล์ของตัวเอง)

## Working-tree notes
- Untracked, not mine/not committed: tools/Saturn_Assist/ (check before deleting; an older prototype tools/winfsp_vram.c also exists, see SATURN-ASSIST.md §7), experiments/regen-determinism-2026-12-02/det_*.lib/.exp (build leftovers, safe to delete).
- Build: nvcc needs vcvars64 of VS2022 BuildTools (cl.exe not on PATH); bench/*.bat do this. CUDA at I:\cuda_temp, gcc at C:\mingw64.

## ANN side — carried over from 2026-11-29, do NOT re-decide
- task-t29c9f48b (owner D1–D4): D1 centred address, D2 f16 index, D3 verify-then-dedupe DONE 63,982→54,064, D4 geometry-only. Centred routing = no gain; win is address length.
- task-t6e921e01: route BUDGET is the real knob (buckets inert). buckets=56/budget=48000/floor=0 → text 0.9899 tol 0.9941 @70.7ms.
- Tetrakis + bottom-up: FAILED ANN tests → parked (do not retry without new mechanism).
- Authoritative next-step card: task-t4d538012.
- Still open there: progressive widening instead of full-scan fallback; confirm whether a LABELED query→answer eval set exists before tuning anything.

## Geometric Arrow (2026-11-29) — unchanged
SoA coarse search 1.58x–1.90x under cache pressure; Breathing 43–98% RSS saved depending on budget; SoA does NOT speed up inference. Nothing pending; do not extend without a measured job. Report: docs/GEOMETRIC-ARROW-REPORT-2026-11-29.md

## Tools quick ref
- trail (was graft) = code navigation · ann = semantic search · taskboard = sticky notes (:8390/task) · chat-pool = cross-session inbox (needs register; immature)
- Full tool detail: .agents/opencode.md (OpenCode only)

## Gotchas
- Embedding sidecar: nomic-embed-text-v2-moe F16 on :18095, -c 2048 (metadata says 512, runtime is 2048)
- Switching embedding model = full corpus re-embed; never mix models in one index
- Board = sticky notes, no semantic dedup, and card body cannot be rewritten (only title/status/note/owner) — search before post
- DWGLS field is value-blind: it will not filter garbage; quality control is at ingest
- VRAM shared with a resident model must be budgeted: load the model first, then init the store (GPU0 already holds ~1 GB; GPU1 is the spare, VRAMFS_DEV=1)
