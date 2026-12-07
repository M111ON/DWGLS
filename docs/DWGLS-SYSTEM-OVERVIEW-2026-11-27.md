# DWGLS System Overview — Steps, Storage, Plan (2026-11-27)

## 0. Core doctrine (never violate)

- **MAP not COMPRESS** (#6192, #6365): the field never inspects byte meaning. Fold/scale/reshape are bijections; payload bytes untouched. Compression is the producer/consumer's business, never the field's.
- **Field = 20736** = 2^8 × 3^4 = 144×144 = 128×162. Single outermost frame containing 18 tesseract partitions (#6337). Coordinates ARE addresses (no hash lookup).
- **Value-blindness** (#7171): light index carries coords + hashes + counters only, never payload meaning. Rank features are system-intrinsic (slot/cluster/access/size), never content vectors.
- **Lossless is absolute** at field/storage/address layer (#7053). Lossy KV/serve output allowed only with top-1 vs fp16, KL, per-task perplexity receipts; default = fp16-indistinguishable variant.
- **Compiled FINAL_LAYOUT must end linear-contiguous per tensor** (#7073) or ship a resolver (GGUFBox / geo_field_query.c style).

## 1. Pipeline (high level)

```
model.gguf
   │  offline conversion
   ▼
geo_inference_bridge.h ──► .geo.meta (GeoTensorMap)
   │
   ▼
.gcube (DiamondBlock) / .tesspack (scatter pack)
   │  runtime loading (mmap or fread)
   ▼
geo_rail_hub_pull(tensor_name)
   │  addressing: tensor_offset → (pipe_id, tick) via geo_cell_addr.h
   │  sync: FiboSpine 1728 pipes × 12 ticks → jet_bridge_hop → P5H freeze @12
   ▼
pointer to weight data + n_elems + dtype  →  llama.cpp / vLLM
```

## 2. Steps & what each does

| Step | Component | Does | Stored as |
|---|---|---|---|
| Parse | `geo_inference_bridge.h` | GGUF tensors → GeoTensorMap | `.geo.meta` |
| Pack | scatter packer (`tesspack`) | tensors → field slots (capo chunking) | `.tesspack` / `.gcube` |
| Load | `geo_rail_hub.h`, `geo_zerocopy.h` | mmap or fread into buffer | mmap region / heap |
| Address | `geo_cell_addr.h`, stride-37 | slot → cell (bijective, gcd(37,20736)=1) | in-memory |
| Sync | FiboSpine, jet_bridge_hop | 12-tick drive, freeze @12 | in-memory |
| Serve | `geo_cube_serve` | READ at position × (scale_now/scale_then) | pointer return |
| Cold KV | `kv_cold` + KVD delta | dead slots [n_pos, n_ctx) = safe injection | KVCB base + suffix |

## 3. Storage formats

- **GGUF** — source model (adapter path; DWGLS is format-agnostic FIELD, works with any bytes)
- **.geo.meta** — GeoTensorMap (tensor name → offset/shape/dtype)
- **.gcube** — DiamondBlock format (mmap-friendly, linear-contiguous per tensor)
- **.tesspack** — scatter-packed tensors (capo chunking); zero-fills tensors NOT found in pack (known limit, #6229)
- **KVCB / KVD** — cold KV base + token-suffix delta (KV is a USER of ANN, separate field, #7587)

## 4. Key primitives (core/)

| Primitive | File | Role |
|---|---|---|
| stride-37 | `tess_resolver.h` | bijective slot→cell (36 orbits × 576) |
| HJ (local view) | `geo_jump.h` / `geo_hyper_jump.h` | orbit-walker, 24 orbits × 6 |
| GJ (global view) | stride-37 | placement bytes (not single cycle) |
| LetterCube | `tess_lettercube.h` | weight → letter pair (24 pairs × 864 = 20736) |
| LetterFold | `geo_letterfold.h` (NEW) | deterministic 6-state fold + route integrity witness |
| breathing_fs | (deferred) | ceiling-load = contract (free, no alloc) |
| chain_compile | `tests/test_chain_compile.c` | affine-modular hop → multiplier+offset descriptor |
| anchor_route | `anchor_route.h` | ANN router (64 buckets, cosine ordering) |
| Wang latch | `geo_wang_latch.h` | tombstone (totem) open/shut |
| totem/roster | (naming) | door marker + membership store (#7799) |

## 5. Current status (2026-11-27)

- GeoJump 4×4 / Peano / 48-block / 144-tower: verified ✅
- Read-Write Identity (ratio=1 and ratio≠1): proven on real GGUF ✅
- chain_compile: nested-moduli gate + reduce-hop reversible ✅
- LetterFold (fold + integrity + tamper): 40/40 PASS ✅ (NEW, this session)
- Compression trap closed: rearrangement ≠ compression on real data ✅ (#6198, memory #8462)
- Deferred (not wired): rail_sync, fibo_spine, rewind, 0.5 rescale, 3456, RDH, LBlock, breathing_fs into serve path, chain_compile into bake pipeline, light-index + ANN-over-index + fault-through-HJ/GJ serve path

## 6. Plan (future sessions)

### P0 — wire LetterFold into a consumer ✅ DONE (2026-11-27)
- Target: anchor route (`anchor_route.h`) — added `anch_route_witness()`, `anch_verify_route()`, `anch_route_strict_check()` (header-only, value-blind, thread-safe).
- Include: `geo_letterfold.h` added to anchor_route.h.
- Tests: `tests/test_anchor_route_witness.c` — 9/9 PASS (witness nonzero, verify ok, tamper detected, reorder detected, empty edge cases, strict cycle accept/reject).
- Existing `test_anchor_route` still 5/5 PASS (no regression).
- Remaining for full P0: persist witness in anchor file header (format change, deferred to P0b) and verify on load in `anch_load`/`ord_load`.

### P1 — chain_compile → bake pipeline
- Wire `chain_compile()` into tesspack bake so multi-hop reshape/jump chains reduce to one multiplier+offset per tensor.
- Gate: nested-moduli check (refuse expanding hops); test parallel-read (N threads × same descriptor → identical bytes).
- Status: descriptor immutable already; serving layer still uses pointer/mask for membership (separate).

### P2 — breathing_fs into serve path
- Ceiling-load (contract) path; benchmark latency <20% gate (#7829).
- Wire fibo_spine scheduling vs sequential; create geo_rewind.h (972-slot temporal buffer).

### P3 — light index + ANN-over-index (memory layer)
- Cold KV bytes in storage (KVCB + KVD); RAM holds light index = (name_hash + HJ/GJ coord + P4 feedback stats), never full K/V.
- ANN ranks index entries only, never touches cold bytes (HJ-jet doctrine #7027).
- Missing: light-index struct, ANN-over-index, fault-through-HJ/GJ serve path, watcher (mtime/count → rebuild+retrain+atomic swap).

### P4 — deferred systems (later phase)
- rail_sync, fibo_spine, rewind, 0.5 rescale, 3456 residual structure, RDH blueprint → code, LBlock direction-aware hilbert, EHCP zero-delete.

## 7. Constraints to remember

- Never modify llama.cpp before Phases 1-4 of temporal KV research pass (#7825, #7826).
- Deploying ANN change needs: make → backup batch.exe → copy → kill → keepalive --once (#7977).
- Q8_0 blocks are 32 bytes / 2-byte scale; read at block-aligned offsets only (#8073).
- Embedding contract: nomic-embed-text-v2-moe, dim 768, prefixes "search_document: "/"search_query: " (#8316).
- Verify fail = rejection, not independent (84 lost to changing this policy).

## 8. How to continue

- Read `.trail/learnings/` on the task before exploring (trail skill).
- Use `trail ask` before grepping/reading source.
- Run `trail check` before commit/push/PR.
- Save learnings with `trail note` when a bug's cause took failed attempts, or an approach was dropped, or a choice+why.
- New non-trivial logic leaves one small test or assert-based self-check.
