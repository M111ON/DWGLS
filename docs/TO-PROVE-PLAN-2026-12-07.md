# DWGLS-TO-PROVE-PLAN-2026-12-07

**Session:** "DWGLS ที่ต้องพิสูจน์เพิ่ม" · `ses_db545780cffejlPq1sCVTZZH2l`
**วันที่:** 2026-12-07
**บทบาท:** synthesis + working plan (ไม่แทน `HANDOFF-CURRENT.md` ซึ่งยังเป็น state entry point)
**ขอบเขต:** DWGLS tensor field, storage, bake, serve, residency, b_fs และ memory layer (KV/ANN) — ANN search เป็น track แยกที่ต้องรายงานแยก

**แหล่งหลักฐาน (worktree):
- `I:/DWGLS` (master, HEAD `9bcfc92`, 2026-11-13) — repo ที่ session นี้เปิดอยู่
- `I:/DWGLS-native-fs` (`feat/geo-native-fs`, HEAD `9dd03c5` + local commits, 2026-12-07) — งานล่าสุดและเอกสาร proof ส่วนใหญ่อยู่ที่นี่

> กฎของเอกสารนี้: **ทุก claim ต้องมี receipt ชี้กลับได้** · ไม่มี receipt = `NOT PROVEN` · ผลที่ retract แล้วอยู่ใน "Do not cite" ท้ายเอกสาร และห้ามนำกลับมาอ้างโดยไม่มีการวัดใหม่

---

## 0) วิธีใช้เอกสารนี้

- อ่าน §1 เพื่อเข้าใจระบบ, §2 เพื่อรู้ว่าคำว่า "พิสูจน์แล้ว" หมายถึงอะไร, §3 เพื่อดูสถานะรายข้อ
- §4 คือบทเรียนจากความผิดพลาดจริง — **อ่านก่อนออกแบบอะไรใหม่**
- §5 คือแผนลงมือทำพร้อม gate; แต่ละ phase มี "gate" ที่ต้องผ่านก่อนไปต่อ
- §6 คือ decisions ที่ยังรอ owner; §7 คือ index ของหลักฐานและรายการที่ห้ามอ้าง
- เมื่อปิดข้อใดใน ledger: ใส่ receipt จริง (path + command + เลขที่วัดได้) แล้วเปลี่ยน status — **ห้ามลบข้อที่ falsified** เพราะมันคือบทเรียน

---

## 1) ระบบในหนึ่งหน้า

DWGLS เป็น **field/address space คงที่** ไม่ใช่ codec บีบอัด: field ไม่ดูความหมายของ bytes, ไม่มี hash lookup, และ coordinate คือ address โดยตรง (`MAP not COMPRESS`, #6192/#6365)

```
bytes อะไรก็ได้ (GGUF / safetensors / audio / KV)
   → adapter (gguf_reader.h, bake_gcube.c, ...)
   → FIELD  20736 = 144×144 = 18×1152 = 2^8×3^4  (single outermost frame)
   → container (.tesspack / .gcube / .ggf / b_fs)
   → serve (resolver / user-buffer zero-copy / lazy serve + win_cache)
   → consumer (llama.cpp / vLLM / ANN memory layer)
```

**สี่ชั้นที่ต้องแยกให้ชัด** (บทเรียนจาก §4):

| ชั้น | รับผิดชอบ | หลักฐาน |
|---|---|---|
| Address / geometry | พิกัด = address, bijection, fold/scale/reshape | `core/iso_fold.h`, `tess_resolver.h`, `geo_jump.h`, `geo_hyper_jump.h` |
| Storage / container | เก็บ bytes ตาม address, pack, KV/CRC | `.tesspack`, `.gcube`, `.ggf`, `core/geofs_core.h`, `core/bfs_persist.h` |
| Residency / working set | page fault, evict, window, Haunt, win_cache | `core/geo_tess_window.h`, `core/win_cache.h` |
| Consumer / serve | llama.cpp/vLLM อ่าน weights, KV, ANN | `tools/gguf_lazy_serve.c`, `tools/field_resolve.c`, patched llama |

**ค่าคงที่สำคัญ:** field window = 20,736 slots (#6819) · stride-37 เป็น bijection บน 20736 โดย gcd(37,20736)=1 และมี **36 orbits × 576** (ไม่ใช่ cycle เดียว) · HJ คือ local orbit-walker **24 orbits × 6** บน [0,144) · GJ/stride-37 คือ global placement (#7160)

---

## 2) มาตรฐานการพิสูจน์

ห้าเกณฑ์ขั้นต่ำ ก่อนติดป้าย `PROVEN`:

1. **Oracle อิสระ** — memcmp กับ source file/golden buffer, exhaustive sweep, hand-computed value หรือ order-invariant XOR; ห้าม `f(x)==f(x)` หรือ expected จาก implementation เดียวกัน
2. **Anti-tautology** — transform ที่ verify ต้องมีผลจริง (breathing v1 ที่ verify `L/R==fid` ถูกจับและเขียนใหม่)
3. **Mutation-sensitive** — แก้ core 1 จุดแล้ว test ต้องแดง; ถ้าไม่แดง test ไม่ได้พิสูจน์อะไร
4. **Receipt ครบ** — path, command, input model, ตัวเลขที่วัดได้, hardware; ถ้าเป็น perf ต้องมี baseline เครื่องเดียวกัน
5. **แยก theoretical proof กับ real-world verification** — คณิตศาสตร์พิสูจน์ได้บนกระดาษ แต่ system proof ต้องผ่าน binary จริงกับไฟล์จริง

**Status ที่ใช้ใน ledger:**

| status | ความหมาย |
|---|---|
| ✅ PROVEN | ผ่านเกณฑ์ทั้ง 5 และมี receipt |
| 🟡 PARTIAL / QUALIFIED | ผ่านบางส่วน หรือผลจริงแคบกว่าคำอ้าง |
| ❌ FALSIFIED | วัดแล้วคำอ้างผิด — เก็บไว้ ไม่ลบ |
| ⬜ NOT PROVEN | ยังไม่มี evidence (ห้ามถือว่าใช้ได้) |
| ⏸ PARKED | ตัดสินใจพัก เพราะ fail แล้วยังไม่มี mechanism ใหม่ |

---

## 3) Proof ledger

### 3.1 Field / address / mathematics

| # | Claim | Status | Receipt | ยังต้องพิสูจน์ |
|---|---|---|---|---|
| F1 | 20736 = 144² = 18×1152 = 2^8×3^4 เป็น frame เดียวที่ใหญ่สุด | ✅ | `AGENTS.md`; overview §0; memory #6819/#6337 | — |
| F2 | stride-37 bijection บน 20736, 36 orbits × 576 | ✅ | `core/tess_resolver.h`; `tess_resolver` test 20736/20736; overview §4 | ไม่ใช่ full-cycle permutation — ห้ามพูดว่า "ครอบ 20736 ใน 20736 ก้าว" |
| F3 | HJ = local view 24 orbits × 6 บน [0,144); GJ = global placement | ✅ | `tests/test_p5_value_gate.c`; memory #7160 | บทบาทต่อ serve path ยังต้อง wire |
| F4 | iso_fold: unfold(fold(g))==g ครบ 20736 · rot90 144 · cube views 1728 | ✅ | `docs/HONEST-STATUS-2026-08-22.md` §3.1 | — |
| F5 | Goldberg storage streaming บนโมเดลจริง 3 ตัว lossless | ✅ | `docs/GOLDBERG_STORAGE.md`: 1,409.3 MB, fail 0, 380.7 MB/s (291/310/775 tensors) | persist/lazy/mmap ผ่าน `.ggf` แล้ว แต่ยังไม่ผูกเข้า serve หลัก |
| F6 | multi-model universe: 2 โมเดล coexist ใน window เดียวได้ | 🟡 | HONEST-STATUS §3.8: SmolLM2 + smolVLM seed proven | model-slot allocator ทั่วไป + jump API ยังไม่ build |
| F7 | Negative port: โมเดลเกิน window (LFM2.5-2.6B 22,014 parts) ทำงานได้ | 🟡 | HONEST-STATUS §3.8 (`exp/negative-port`) | ยังไม่ wire เข้า production path |
| F8 | Sparse backing: logical 2.72 GB / on-disk 0.68 GB (75% holes) lossless | 🟡 | HONEST-STATUS §3.8 (`exp/sparse-backing`) | ยังไม่แทน production path |
| F9 | 6ico compound (GEO_COMPOUND_144): V=144 E=576 F=576 C=144 | ✅ | `AGENTS.md` geometry table | นี่คือ topology count ไม่ใช่ proof ของ codec |
| F10 | "1 step = 1 level" geodesic metric | ⬜ | TENSOR-PROOF: grep 0 hits ใน `core/` | ยังเป็น conceptual เท่านั้น |
| F11 | Goldberg "subdivide level N rules identical" | ⬜ | TENSOR-PROOF: needs ≥3-level test | test 3 levels ขึ้นไป |

### 3.2 Tensor / container / read

| # | Claim | Status | Receipt | ยังต้องพิสูจน์ |
|---|---|---|---|---|
| T1 | Focus read lossless ทุกตำแหน่ง | ✅ | TENSOR-PROOF P3: `token_embd.weight` 4,254,208 Q8_0 blocks (144,643,072 B) byte-identical vs GGUF | ทดสอบ model อื่นเพิ่ม (ตอนนี้ 0.5B เป็นหลัก) |
| T2 | อ่านอย่างเดียว ไม่ขยับ field | ✅ | P3: pack sha256 ก่อน/หลังเท่ากัน (`DAE4E969…`) | — |
| T3 | Pass-through: field ไม่บีบอัด; container overhead มีจริง | ✅ | P4: cell 34 B = raw Q8_0 block; pack 728.1 MiB vs source 644.4 MiB = 1.13× | ยังต้องตัดสินใจว่าจะลด overhead container ไหม |
| T4 | อ่านพร้อมกันหลาย reader ไม่ corrupt | ✅ | P1: disjoint-slice sum == serialized oracle ที่ T=1/2/4/8 | — |
| T5 | "N pointers = N× throughput" | ❌ | P1: 13.74 → 14.50 → 9.64 → 12.85 GB/s (flat, bus-bound) | คำอ้างที่ถูกคือ "lock-free/no contention" ไม่ใช่ linear speedup |
| T6 | Haunt: 1 active + N dormant shadows, swap O(1) | ✅ | P5 `test_haunt_swap` 81/81: peak ws 0.93 MB สำหรับ K=8, avg swap 1.25 ms, view read == fread oracle | ยังไม่ wire เข้า serve path (W2 ปิดว่ามี win_cache แต่ Haunt เป็น unit แยก) |
| T7 | Reshape = view switch ไม่ repack | ✅ | P6 `test_reshape_pack` 11/11: 5 views bijective, read==direct, seq 1.6–2.0× faster than strided | ยังไม่ wire เข้า consumer จริง |
| T8 | "ไม่มี cache / ไม่มี eviction" | ❌ | P2: window views 0.8 MB vs whole-file mmap 256.3 MB (312×); หลัง unmap window ถัดไป 0/173 pages | จริงเฉพาะ address space; physical layer evict จริง |
| T9 | Bounded working set ระหว่าง request | ✅ | HANDOFF-TENSOR W4: residency 651.3→0 MB, re-load 16,585 faults 0.89 s, regenerate 16 tok bitwise identical, cap=1000 evicted 1000 | — |
| T10 | Bounded/low RSS ระหว่าง dense compute | ❌/🟡 | W4: lazy peak WS 1611.3 MB vs reference 1637.6 MB — เกือบเท่า reference | ต้องมี sparse MoE kernel หรือ bounded window ที่ไม่ถูก llama ดึงทั้ง tensor |
| T11 | In-place zero-copy กับ `.tesspack` แบบ scatter | ❌ | TENSOR-EXPERIMENTS W1: llama ต้อง linear bytes แต่ pack เป็น stride-37; `tesspack_server` จึง de-scatter ลง flat buffer | ต้อง re-bake เป็น linear-contiguous ต่อ tensor (#7073) หรือมี resolver materialize on demand |
| T12 | `.tesspack` zero-fill tensor ที่ใหญ่เกิน capo chunk | ❌ | memory #6229: f32 > ~500 MiB ถูกข้ามเงียบ ๆ → output เป็น garbage | fail loud หรือ fallback ไป raw GGUF; ต้องแก้ก่อนเชื่อ pack ที่มี tensor ใหญ่ |
| T13 | Multi-hour soak + p99 | ⬜ | TENSOR-EXPERIMENTS §E ข้อ 1 | ยังไม่ได้วัด |
| T14 | Many-core scaling | ⬜ | P1b: box 2 cores / L3 3 MB → เห็นแค่ 2× จริง | ต้องวัดบนเครื่อง many-core |

### 3.3 Serve / llama.cpp

| # | Claim | Status | Receipt | ยังต้องพิสูจน์ |
|---|---|---|---|---|
| S1 | Patched llama user-buffer zero-copy ใช้ได้ | ✅ | W4: 291/291 served, decode rc=0, 8.70 tok/s CPU-only (Qwen2.5-0.5B) | — |
| S2 | Vulkan offload ยัง zero-copy | ❌ | W4: served 1/291 เมื่อ `ggml-vulkan.dll` อยู่ (Vulkan_Host buft) แต่เร็ว 39.13 tok/s | trade-off นี้ยังไม่ได้ตัดสินใจ |
| S3 | `llama_model_init_from_user` ไม่เสีย performance | ❌ | MOLAB bisect: CPU 49.4 (file load) vs 17.0 (user load); GPU user-buffer → CUDA illegal memory access; GPU file load 147.5 | llama skip Q4_K repack; field ต้องเก็บ layout ที่ llama repack แล้ว หรือหลีกเลี่ยง user path |
| S4 | GPU user-buffer upload ใช้ได้ | ⬜ | MOLAB: CUDA error ใน `ggml_cuda_kernel_can_use_pdl` (`cudaFuncGetAttributes`), ซ้ำทั้ง Q4_K_M/Q8_0, no_host 0/1, extra_bufts 0/1 | ต้องแยกสาเหตุ; อาจเป็น upstream issue |
| S5 | Stock DLL shadowing ทำให้ patch หายเงียบ ๆ | ✅ (กลไก) / แก้แล้ว | TENSOR-EXPERIMENTS C: exe dir มาก่อน; `scripts/stage-zc2-dlls.ps1` + hash guard + audit | ต้องรันจาก dir ที่ stage ทุกครั้ง |
| S6 | บน Linux default loader เป็น zero-copy อยู่แล้ว | ✅ | MOLAB: mmap, RSS≈model → custom user-buffer เป็น net loss สำหรับ GGUF ธรรมดา | path ของ field เท่านั้นที่ต้องใช้ custom |
| S7 | MoE resident-set saving บน stock llama | ❌ | memory #6353: fused kernels อ่าน expert ที่ไม่ถูก fire (mask ทีหลัง) → PAGE_NOACCESS crash | ต้องมี custom MoE op ที่อ่านเฉพาะ fired slices |
| S8 | Real field serve ด้วย `gguf_lazy_serve` + win_cache | ✅ | W4: FINAL 14/14 PASS, self-checks 338/338, serve writes 0 B, 15 tensors partially read (~28 MB never faulted) | ยังต้องทำ product measurement |
| S9 | เลือก zero-copy (CPU-only) หรือ Vulkan (เร็ว) | ⬜ | W4/MOLAB ขัดกัน: zero-copy CPU 8.7–17 tok/s vs Vulkan ~39 tok/s (0.5B) | ต้องตัดสินใจบน metric ของ product (tok/s + RSS) |
| S10 | RSS ≈ model size สำหรับ dense compute เป็นเรื่องปกติ | ✅ (ข้อจำกัด) | W4: Qwen3-4B peak WS 2385 MB ≈ model; huihui 753 MB ≈ model | low-RSS ต้องมาจาก sparsity/window ไม่ใช่ zero-copy อย่างเดียว |

### 3.4 b_fs (breathing filesystem)

| # | Claim | Status | Receipt | ยังต้องพิสูจน์ |
|---|---|---|---|---|
| B1 | b_fs foundation + KV + ANN adapter ผ่าน test | ✅ | `docs/BFS-CAPABILITIES-2026-11-12.md`: 95 checks (12+7+16+15+45) 0 fail | — |
| B2 | Migrate DT/ANN มาใช้ b_fs เป็น backing | ⬜ | BFS-CAPABILITIES §Remaining work | ยังไม่เริ่ม |
| B3 | Cross-dimension layout adapters จริง (tess ↔ kis) | ⬜ | เหมือน B2 | — |
| B4 | Twin hot/cold เข้า serving path จริง | ⬜ | เหมือน B2 | — |

### 3.5 Bake pipeline (model → field)

Bake recipe (จาก `core/geo_lblock.h`): RDH walks tensor → stable coordinate (block, from) → unfold onto grid → cover with L-block → send into storage → pin address

| # | Claim | Status | Receipt | ยังต้องพิสูจน์ |
|---|---|---|---|---|
| K1 | RDH = detect + address (key = address, dtype-blind) | ✅ (primitive) | `core/rdh_addr.h`, `core/geo_rdh_addr.h`; `tests/test_rdh_addr.c`; `docs/BASE-DISTILL-Y9-RDH-REPORT.md` §5 | ยังไม่ถูกเรียกจาก bake pipeline |
| K2 | Y9 = rank (how much), margin 0.421 ดีกว่า Y6 0.408 | 🟡 | report §4 (session 2026-09-18, model pair เดียว) | ต้อง re-verify ก่อนเชื่อเลข; Y-family ไม่มี core header/test |
| K3 | L-block cover + orientation (rotation 0..3) | ✅ (primitive) | `core/geo_lblock.h`, `geo_lblock6.h`, `geo_lblock_bridge.h`; `make test-geo-fast` 65 PASS / 0 FAIL (2026-12-07) | ยังไม่ถูกเรียกจาก bake pipeline |
| K4 | Bake pipeline ที่เรียก RDH→Y9→L-block→storage→pin | ⬜ | BAKE-PLAN §3: `tools/tess_bake.c`, `tools/tess_gguf_pack.c` มี **0 references** ถึง `rdh`/`geo_lb` | ทั้ง pipeline |
| K5 | B1: RDH scan บน GGUF จริง, coverage ครบ | ⬜ | BAKE-PLAN §4 | tool `tools/bake_rdh_scan.c`; gate: ทุก tensor covered exactly once, block count × block size = tensor bytes, no gap/overlap บน qwen3-0.6b-q8_0 + qwen2.5-0.5b |
| K6 | B2: L-block cover, n=128 | ⬜ | BAKE-PLAN §4 | gate: `geo_lb_fits_grid` จริงทุก 20736, 4 cells distinct, same address → identical, rotation histogram 0..3 |
| K7 | B3: pack ใหม่ + decode กลับ memcmp 100% | ⬜ | BAKE-PLAN §4 | gate: decode == source GGUF ทุก byte; RDH key stable 2 bakes; flip 1 input byte เปลี่ยน key ตามควร |
| K8 | B4: serve pack ใหม่ได้ token เท่า baseline | ⬜ | BAKE-PLAN §4 | gate: same tokens as GGUF; WS/latency; no regression (`tesspack_server` baseline 24 tok / 2.83 s / 1376 MB) |
| K9 | B5: Y9 ใช้จัดลำดับ cache/bake (offline) | ⬜ | BAKE-PLAN §4 | ต้อง re-select บนคู่จริงก่อน; ห้ามมีผลกับ runtime |
| K10 | Grid n=128 ครอบ 16384 แล้ว wrap 4352 | 🟡 | BAKE-PLAN §2: `geo_lblock_bridge.h:15` | เป็นส่วนจริงของการ bake ต้อง test ไม่ใช่ detail |

### 3.6 Memory layer (KV / ANN)

| # | Claim | Status | Receipt | ยังต้องพิสูจน์ |
|---|---|---|---|---|
| M1 | KV park/resume lossless + skeleton compression บน KV จริง | ✅ | HONEST-STATUS §3.5: resume ผ่าน DRamTile twin store memcmp ALL OK; skeleton 4.09× | ยังไม่ wire เข้า production serve |
| M2 | Delta ∝ events บน serialized llama state | ❌ | HONEST-STATUS §4: byte-delta 100–107% ของ state, resume ช้ากว่า memcpy 20–45× | ต้อง hook raw K/V buffers (public API ไม่เปิด) |
| M3 | Cold KV HOLD/resume + suffix rebuild | ✅ | memory #7162 (kv_cold KVCB + KVD token-suffix) | ยังขาด light index + fault path
| M4 | Light index ใน RAM + ANN-over-index + fault-through-HJ/GJ | ⬜ | memory #7162: missing joint | struct, routing, fault path, watcher
| M5 | ANN benchmark แยก 3 track (SIFT / BEIR / corpus ตัวเอง) | ✅ (ระเบียบ) | memory #8192 | ต้องรายงานแยกทุกครั้ง
| M6 | Routed budget บน SciFact ยังรักษาคุณภาพ | ✅ | memory #8511: 62.5% budget → recall@10 0.8119 / nDCG 0.6997 vs exact 0.8252 / 0.7068 | ผลขึ้นกับ index ที่ regrow/routed แล้วเท่านั้น
| M7 | ANN bottom-up / tetrakis / pin-first | ⏸ | HANDOFF-CURRENT: FAILED ANN tests → parked; memory #8511: bottom-up ไม่ช่วยที่ routed budget คงที่ | ห้าม retry โดยไม่มี mechanism ใหม่
| M8 | ANN source tree เดียว | ✅ (กฎ) | memory #8510/#8513: `ann/src/ann_search.c` → `build/ann_search.exe` | ต้อง menjagaกฎนี้ทุกครั้งที่ deploy
| M9 | Anchor table derived == trained / seed-sweep unanimity | ❌ RETRACTED | memory #7554; `docs/HANDOFF-2026-10-10-spread.md`, `HANDOFF-2026-10-10-session.md` | ห้ามอ้าง; ต้องใช้ fresh process + health + distinct-bucket sanity เท่านั้น

### 3.7 Product gates

| # | Claim | Status | Receipt | ยังต้องพิสูจน์ |
|---|---|---|---|---|
| G1 | v1: zero-copy store + streaming, low-RSS, demo 4B บน 8 GB, 3 design partners | ⬜ | memory #6149 | RSS under actual load, soak 1–4 hr, p99, corrupted+fuzz verify overhead |
| G2 | Gate หลัก: cost ≥ 30% หรือ latency ≤ 1.2× | ⬜ | #6149 | ยังไม่มีตัวเลข product |
| G3 | v2 MoE: batch scaling 1/8/32, cache hit, NVMe BW, tok/s, $/M-token | ⬜ | #6149 | ยังไม่เริ่มจริง
| G4 | Temporal KV (ถ้าเป็น scope): VRAM >50% ที่ ctx >50k, latency ≤20%, accuracy parity, deterministic 100 runs | ⬜ | memory #7829 | Python prototype ก่อน; ห้ามแตะ llama.cpp ก่อน Phase 1–4 ผ่าน (#7825/#7826)

---

## 4) บทเรียน (mistakes / misunderstandings)

แต่ละข้อคือความเชื่อที่ผิด → สิ่งที่วัดได้ → กฎที่พกต่อ

### 4.1 วัดผิด / oracle ผิด

| # | เชื่อว่า / ทำไป | วัดได้ / เกิดอะไร | กฎที่พกต่อ |
|---|---|---|---|
| L1 | lock-free ⇒ N pointers ได้ N× throughput | flat ~13–14 GB/s ที่ T=1/2/4/8 (memory-bandwidth bound) | "lock-free" = ไม่มี contention ไม่ใช่ speedup; คำอ้าง scaling ต้องมีการวัดก่อน |
| L2 | "distance is policy, no cache, no eviction" เป็นคุณสมบัติ system | window views 0.8 MB vs whole-file 256.3 MB; หลัง unmap ถัดไป 0/173 pages | แยก address-layer statement จาก physical-layer behavior; เขียนให้ชัดว่าชั้นไหน |
| L3 | "FPGA" หมายถึง hardware/silicon | owner correct 2026-12-06: fixed topology + adaptive shape/view container (`multi_view_container.h`, `dfield_reshape()`) | ชื่อต้องบอกชั้น; owner correction คือ spec ไม่ใช่ข้อเสนอ |
| L4 | "cmp ratio เป็น category error" | address ratio ไม่มี observer แต่ payload ratio มีจริง: 34 B raw block, pack/source 1.13× | ทุกครั้งที่พูด ratio ต้องระบุว่า address หรือ payload |
| L5 | breathing v1 verify `L/R==fid` = ผ่าน | เป็น tautology — transform ไม่มีผลจริง; เขียนใหม่แล้ว memcmp 5305/5305 ทุก state | verification ต้องมี transform ที่มีผลจริง + oracle อิสระ |
| L6 | derived anchor table == trained table; seed-sweep 30/30 unanimous | RETRACTED: signature เป็นไปไม่ได้ (ต่าง bucket ต้องได้ต่าง set แต่ top-5 เหมือนกัน); suspected restart-race/stale cache | fresh process ต่อ table + health + distinct-bucket sanity; ห้ามเชื่อ state ที่ swap/reuse |
| L7 | เทสต์ผ่าน = ไม่มี bug | Kokoro 24/775 fail (ชื่อ tensor ~63 ถูกตัดที่ NAME_LEN=64) · ftell 32-bit ทำไฟล์ >2GB พัง · struct padding 68≠64 · qsort แล้วเทียบ index แทน identity หลอก 63 · Windows 512 open-file limit | รันกับไฟล์จริงและ metadata จริง; bug หลายตัวผ่าน build |
| L8 | ตัวเลข scaling บน box 2 cores ใช้ได้ทั่วไป | T=4/8 oversubscribe; ratio >2× คือ cache-hit throughput ไม่ใช่ CPU speedup | ทุก scaling number ต้องพิมพ์ hardware cap กำกับ |

### 4.2 เข้าใจสถาปัตยกรรมผิด

| # | เชื่อว่า / ทำไป | วัดได้ / เกิดอะไร | กฎที่พกต่อ |
|---|---|---|---|
| A1 | flatten capos ลง flat buffer ได้ (LFM2.5 OOM) | commit ทุกหน้า → OOM; แก้เป็น zero-copy multi-cube resolver | ห้าม flatten; offset computation คือ resolution ไม่ต้อง Gather |
| A2 | MoE selective scatter ประหยัด resident ได้จริง | stock fused kernels อ่าน expert ที่ไม่ fire; guard crash | resident saving ต้องรอ kernel ที่อ่านเฉพาะ fired (#6353) |
| A3 | user-buffer path เร็วกว่า/เท่า loader ปกติ | CPU 49.4 → 17.0 tok/s; GPU user-buffer abort; Linux mmap ปกติ zero-copy อยู่แล้ว | ถ้า bytes เป็น GGUF ธรรมดาใช้ file loader; ถ้าเป็น field ต้องเก็บ layout ที่ llama repack แล้ว |
| A4 | DLL patch ทำงานเสมอ | stock `llama.dll` ใน exe dir ถูกโหลดแทน → served 1/291 เงียบ ๆ | stage + hash guard + audit; รันจาก dir ที่ถูก |
| A5 | Q8 tensor บีบต่อได้ (synthetic ผ่าน) | Q8 ถูก whitening แล้ว = noise เต็มบิต; real data เต็ม entropy | compression trap: synthetic ผ่าน ≠ real ผ่าน; ratio ≥ 1 → pass-through raw |
| A6 | มี header + capability doc = ระบบใช้ได้ | 251 headers, 78 orphans, 91 non-serve, 82 serve-reachable | existence ≠ reachability; ต้องมี serve-reachability inventory |
| A7 | ต้อง build W1–W3 ใหม่ | audit พบ zero-copy (`field_resolve.c` + `gguf_lazy_serve.c:1086`), win_cache และ geos_mv_serve มีอยู่แล้ว | audit ก่อน build; solution มักมีใน tree แล้ว |
| A8 | bottom-up/tetrakis ANN จะช่วย | FAILED tests → parked | ห้าม retry โดยไม่มี mechanism ใหม่ |
| A9 | tesspack ขาด tensor ได้ถ้า zero-fill | output projection เป็นศูนย์ → output garbage (#6229) | fail loud เสมอ; zero-fill ที่ซ่อนความผิดคือ bug |
| A10 | delta บน serialized state จะเล็กกว่า memcpy | 100–107% ของ state, resume ช้ากว่า 20–45× | วัดที่ interface ที่เราเป็นเจ้าของ (raw K/V) ไม่ใช่ format ของคนอื่น |

### 4.3 กระบวนการ

| # | เชื่อว่า / ทำไป | วัดได้ / เกิดอะไร | กฎที่พกต่อ |
|---|---|---|---|
| P1 | เครื่องมือทดลองอยู่ใน build/ ได้ | `cmp_*` ถูก gitignore → เกือบหาย | instrument ทุกตัวต้องอยู่ใน `experiments/<topic>-DATE/` และมี doc record (T4) |
| P2 | experiment ไม่ต้องมี doc | EXPERIMENTS-INDEX เจอช่องว่าง (hex48, sv-embed ฯลฯ) | ทุก experiment ต้องมี `docs/<TOPIC>-DATE.md` ก่อนถือว่าเสร็จ |
| P3 | commit ทั้งไฟล์ใน shared worktree ได้ | HANDOFF-CURRENT มีงาน Saturn ของอีก workstream | stage เฉพาะ hunk ของตัวเอง (#7287) |
| P4 | ตัวเลขใน doc คือ benchmark | TENSOR-PROOF ระบุเองว่าเป็น single-shot receipts | ห้าม re-measure ตามสุ่ม; ต้องมี baseline/สภาพแวดล้อมเดิม |
| P5 | เทสต์เขียนแล้ว = ใช้ได้ | TIMELINE: "เทสต์ไม่ได้รัน ≠ ใช้ได้" | รันทุกครั้ง และต้องมี mutation check |
| P6 | build ผ่าน = binary ถูก | FIELD-ADDRESS-PROOF: 2 บั๊กผ่าน build, เจอตอนรันไฟล์จริง | verify binary ทุกครั้ง |
| P7 | wording สวยได้กว่าตัวเลข | HONEST-STATUS กฎ #179 | ห้าม wording สวยกว่าตัวเลข |

---

## 5) แผนลงมือทำ (ลำดับ + gate)

หลักคิด: **ทำ pipeline ให้ครบ one model end-to-end ก่อน** (bake → serve → measure) เพราะ product gate คือด่านจริง; mechanism อื่นที่ยังไม่ถูกเรียกจาก pipeline คือของสะสม

### Phase 0 — Decisions ที่ต้องตอบก่อนเขียนโค้ด (owner, 1 session)

| # | Decision | ทางเลือก | ผลต่อ code |
|---|---|---|---|
| D1 | L-block cover แทน stride-37 หรือทับบน stride-37? | แทน / ทับ | กำหนด addressing identity ของ pack |
| D2 | "block" ของ RDH คืออะไร? | quant block 256 ค่า / 144-slot cube slice / อื่น | กำหนด coverage arithmetic ใน B1 |
| D3 | Y9 ใช้เลือก "tensor ไหนถูก bake" หรือแค่ "ลำดับ"? | tensor / order | กำหนด B5 |
| D4 | zero-copy CPU-only หรือ Vulkan เร็ว? | CPU zero-copy / Vulkan / hybrid | กำหนด S9 และทิศทาง product |
| D5 | push 5 local commits ของ native-fs? | push / ค้าง | กันงานหาย |
| D6 | "clock/climate" naming: climate = window slide คงเดิม แล้วเรียก delta layer ว่า sediment? | keep + sediment / อื่น | กัน naming collision |

**Gate:** ตอบครบและเขียนลงเอกสารนี้ (หรือ BAKE-PLAN) ก่อนเริ่ม Phase 1

### Phase 1 — Bake pipeline (B1–B5)

ทำตาม `docs/BAKE-PLAN-2026-12-07.md` §4 ตรง ๆ:

1. **B1** `tools/bake_rdh_scan.c` — RDH walk บน GGUF จริง, emit `(block, from)` ต่อ tensor + coverage report; **ไม่เขียนอะไรลงดิสก์**
   *Gate:* บน `qwen3-0.6b-q8_0` และ `qwen2.5-0.5b`: ทุก tensor covered exactly once, block count × block size = tensor bytes, no gap/overlap
2. **B2** L-block cover บน scan, n=128
   *Gate:* `geo_lb_fits_grid` จริงทุก 20736; 4 cells distinct; same address → identical cells+rotation; rotation histogram 0..3
3. **B3** เขียน pack ใหม่ (tool ใหม่ ไม่แก้ `tess_bake`) แล้ว decode กลับ
   *Gate:* memcmp 100% vs source GGUF ทุก byte; RDH key เท่ากัน 2 bakes; flip 1 input byte เปลี่ยนเฉพาะ key ที่ควร
4. **B4** serve pack ใหม่
   *Gate:* token เหมือน GGUF baseline; WS/latency; ห้าม regression เทียบ `tesspack_server` baseline 24 tok / 2.83 s / 1376 MB
5. **B5** Y9 ranking (offline)
   *Gate:* re-select บนคู่จริงด้วย `cmp_yN`; ใช้ได้เฉพาะ offline order, ห้าม runtime

**ไฟล์ที่คาดว่าจะแตะ:** `tools/bake_rdh_scan.c` (ใหม่), `tools/tess_bake.c` หรือ tool ใหม่, `tests/test_bake_roundtrip.c` (ใหม่), `Makefile`, `docs/BAKE-PLAN-2026-12-07.md` (อัปเดต receipt)

### Phase 2 — Serve closure + product measurement (W4)

1. **W4a** ตัดสิน layout (#7073): re-bake linear-contiguous ต่อ tensor เพื่อ hand mmap pointer ให้ `tesspack_server` ได้ หรือใช้ resolver materialize on demand
2. **W4b** รัน `gguf_lazy_serve` field path จริงบน 0.5B และ 4B: วัด tok/s, peak WS, p50/p99, RSS ระหว่าง request และระหว่าง decode
3. **W4c** soak 1–4 hr + corrupted/fuzz verify overhead
4. **W4d** many-core scaling บนเครื่องที่มี core มาก (ถ้ายังไม่มี ให้จดเป็น blocked พร้อม hardware ที่ต้องการ)

**Gate (G1/G2):** cost ≥ 30% หรือ latency ≤ 1.2× เทียบ baseline บน model/box เดียวกัน; ถ้าไม่ผ่าน ให้กลับมาดู W4a/W4b ก่อนเพิ่ม feature ใหม่

### Phase 3 — Zero-copy runtime trade-off (MOLAB ต่อ)

1. แยก GPU user-buffer failure: ลอง `-fa 0`, Q4_0/Q5_K, `use_extra_bufts`, เทียบ `cparams` กับ llama-cli; ถ้าเป็น upstream PDL bug ให้รายงาน
2. แก้ CPU 3.4×: ให้ field เก็บ layout ที่ llama repack แล้ว หรือใช้ file loader เมื่อ bytes เป็น GGUF ปกติ
3. ทำตารางเปรียบเทียบ: zero-copy CPU vs Vulkan บน model/box เดียวกัน (tok/s + RSS + p99)
   *Gate:* D4 ตัดสินใจได้ด้วยตารางนี้

### Phase 4 — Low-RSS ระหว่าง compute (หลัง Phase 2 เห็นข้อมูล)

- Custom MoE op ที่อ่านเฉพาะ fired experts (#6353) หรือ bounded-window read ที่ llama ไม่ดึงทั้ง tensor
- *Gate:* RSS ระหว่าง decode ต่ำกว่า reference ตามเป้า และ token output ต้อง identical

### Phase 5 — b_fs migration

- ย้าย DT/ANN backing ไป b_fs; cross-dim layout adapters; twin hot/cold เข้า serve
- *Gate:* test เดิมผ่านครบ + ไม่มี regression + วัด RSS/latency ก่อน/หลัง

### Phase 6 — Memory layer (KV/ANN)

- light-index struct (name_hash + HJ/GJ coord + P4 stats) → ANN-over-index → fault-through-HJ/GJ → watcher (mtime/count → rebuild+retrain+atomic swap)
- ทำตาม HJ-Jet doctrine (#6350): discrete leads, continuous chases, merge before consume
- *Gate:* anchor routed == brute top-1; ranking ไม่แตะ cold bytes; KV resume lossless; ANN benchmark 3 track แยก

### Phase 7 — Product / v2

- หลัง Phase 2 ผ่าน: MoE streaming economics (Qwen3-30B-A3B / Mixtral บน 1×24 GB), batch scaling 1/8/32, cache hit, NVMe BW, $/M-token
- *Gate:* #6149 v2 gates + 3 design partners

### ลำดับแบบขนานได้

- Phase 3 (molab) ขนานกับ Phase 1/2 ได้ เพราะคนละเครื่อง
- Phase 5 (b_fs) ขนานได้ แต่ไม่ควรแทรก Phase 2 measurement
- ANN track (M4–M8) ขนานได้ถ้าแยก source tree และ benchmark

---

## 6) Owner decisions ที่ยังเปิด

จาก BAKE-PLAN §5 + เอกสารนี้:

1. L-block cover แทน stride-37 หรือ ride on top? (D1)
2. "block" ของ RDH คืออะไร? (D2)
3. Y9 ใช้เลือก tensor หรือแค่ order? (D3)
4. zero-copy CPU-only vs Vulkan speed? (D4)
5. push 5 local commits? (D5)
6. clock/climate naming: เก็บ climate = window slide แล้วเรียก delta layer ว่า sediment? (D6)
7. multi-model universe: จะ build allocator + jump API ต่อเมื่อไหร่?
8. negative port / sparse backing: จะ wire เข้า production path เมื่อไหร่?
9. Product focus: v1 (streaming/low-RSS) หรือ v2 (MoE economics) ก่อน?

---

## 7) ภาคผนวก

### 7.1 Read order

1. `I:/DWGLS-native-fs/docs/HANDOFF-CURRENT.md` — state ล่าสุด (entry point)
2. `docs/HANDOFF-TENSOR-2026-12-06.md` — tensor state + next plan
3. `docs/TENSOR-EXPERIMENTS-SUMMARY-2026-12-06.md` — ทุก experiment รวมกัน
4. `docs/TENSOR-PROOF-2026-12-06.md` — P1–P6 receipts
5. `docs/BAKE-PLAN-2026-12-07.md` — bake plan + gates
6. `docs/MOLAB-CUDA-TEST-2026-12-07.md` — CUDA/zero-copy/CPU speed
7. `docs/PRIMITIVE-INVENTORY-2026-12-07.md` — อะไรมีอยู่/อะไร orphan
8. `docs/HONEST-STATUS-2026-08-22.md` — สิ่งที่พิสูจน์/ยังไม่พิสูจน์ระดับระบบ
9. `docs/STATUS-REPORT-2026-11-22.md` — tesspack rescope + test counts
10. `docs/DWGLS-SYSTEM-OVERVIEW-2026-11-27.md` — doctrine + pipeline + deferred
11. `docs/HJ-JET-DOCTRINE-2026-09-26.md` และ `docs/TIMELINE_WORKING_MODEL.md` — doctrine (ระวัง: ตัวเลขใน doctrine ถูก P1–P6 แก้บางข้อ)

### 7.2 Reproduce commands (tensor proof)

```powershell
# stage patched runtime
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/stage-zc2-dlls.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/stage-zc2-dlls.ps1 -Audit

# proof suite
gcc -O2 -Wall -I. -Icore -no-pie -o build/tensor_multireader_bench tools/tensor_multireader_bench.c -lm
gcc -O2 -Wall -I. -Icore -no-pie -o build/test_haunt_swap          tests/test_haunt_swap.c          -lpsapi -lm
gcc -O2 -Wall -I. -Icore -no-pie -o build/test_reshape_pack        tests/test_reshape_pack.c        -lm
build/tensor_multireader_bench I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack --mb 256 --reps 4 --disjoint
build/test_haunt_swap          I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack 8
build/test_reshape_pack        I:/model/qwen2.5-0.5b-instruct-q8_0.tesspack 200
```

### 7.3 Do not cite (retracted / falsified)

- "N pointers = N× throughput" — FALSIFIED (P1)
- "no cache / no eviction / field never evicts" — FALSIFIED (P2)
- "cmp ratio is a category error" (payload) — FALSIFIED (P4); address ratio เท่านั้นที่จริง
- "FPGA" = silicon — RETRACTED; หมายถึง fixed topology + adaptive view
- derived anchor table == trained table; seed-sweep unanimity 30/30 — RETRACTED (#7554)
- "new_jump = hj 48x2" หรือ base-6 — RETRACTED (BAKE-PLAN §6)
- bottom-up / tetrakis / pin-first ANN as a win at fixed routed budget — parked/failed (#8511)
- "delta บน serialized state ประหยัด" — FALSIFIED (HONEST-STATUS §4)
- "MoE selective scatter ประหยัด resident บน stock llama" — unenforceable (#6353)

### 7.4 ข้อความสรุป

> สิ่งที่พิสูจน์แน่นแล้ว: field เป็น bijection และ value-blind, focus read lossless 4.25M blocks, read-only, pass-through, Haunt/bounded working set ระหว่าง request, b_fs Phase 1–4, KV park/resume
>
> สิ่งที่ยังไม่พิสูจน์และเป็นงานจริงถัดไป: bake pipeline (B1–B5), product measurement (RSS/tok/s/p99/soak), zero-copy runtime trade-off (CPU vs Vulkan, GPU user-buffer), low-RSS ระหว่าง compute, b_fs migration, light-index + fault path ของ memory layer
>
> สิ่งที่ห้ามทำซ้ำ: เชื่อคำอ้างที่ไม่มี receipt, retry bottom-up/tetrakis ANN โดยไม่มี mechanism ใหม่, flatten capos, zero-fill tensor ที่หาย, อ้าง N× จาก lock-free
