# Focus inference assembly (round204, 2026-12-29)

Assembled loop: CPU chooses, GPU computes, result returns in the
canonical 20736 box. 20736 is the shared equation/address field
(12^4 = 144^2 = 2^8*3^4), never a transfer size.

| Piece | File | Role |
|---|---|---|
| Point-focus view | `core/geo_tent_view.h` | view size = max(0, peak-dist); field never mutated by viewing; decimals are derived (size/peak), store stays integer. Tent sum = peak^2 interior (conserved while pointer moves). |
| Blueprint traits + chooser | `core/geo_focus_traits.h` | per-entry Type Traits extended with address/size/tier digit [2][3][4][6]/register state; plan picks exact byte sizes (not box-rounded); address computed O(1) (base+offset), no per-box table. Owner CPU:GPU = 1:12. Exact divisors of 20736: only 2^a*3^b (a<=8,b<=4), 45 values. |
| Slot policy (pure CPU) | `core/geo_focus_cache.h` | LRU over fixed VRAM slots; pinned slots never evicted (owner pin rule, different from Saturn FIFO eviction); prefetch places without a demand miss; fail-loud refusal when every slot is pinned. |
| CUDA runner | `tools/focus_infer204.cu` | executes the policy: miss = upload exact bytes, hit = no PCIe traffic; fold launched per block right after upload (safe at any K); result written as one 20736 box, disk places raw; readback + GPU-view checks. |

## Evidence (this machine, RTX 5060 Ti)

- Unit: `tests/test_focus_assembly_204.c` ALL PASS (tent ladder +
  conservation, addr144 bijection, 45 divisors, chooser, LRU/pin/
  prefetch, dense-thrash vs reuse). Existing
  `tests/test_hilbert4x4_203.c` still ALL PASS.
- Policy replay on the real MoE trace (2112 accesses) reproduces the
  round195 CUDA prototype exactly: K176 misses=958; K352 rep0
  hits=1612, misses=500, uploaded 3300.95 MB.
- Runner on the real Qwen2.5-0.5B field (12 blocks, 3.5 KB..4.6 MB):
  fold GPU==CPU 16/16 at every K; active VRAM K2/K4/K12 =
  8.8 / 17.7 / 53.0 MiB with identical results; first step ~80 ms
  (page-fault cold), later steps ~1-2 ms.

## Honest limits

- Dense cyclic access at K < working set still pays full transfer
  per step (measured rounds195/206: resident 0.49 ms/step vs
  prefetch-bound 4.51 ms/step, checksums identical). Saving is free
  only under reuse/sparsity (MoE) or known-ahead prefetch.
- No end-to-end llama tok/s with these slots yet; the runner is a
  GEMV/fold proxy on real field bytes, not llama.cpp wiring.
- Prefetch here queues on the compute stream (early placement, no
  overlap). A second copy stream is the extension point.

## Extension points

- New views: supply a dist() to the tent math (grid/ring already in).
- New types: add Type Traits rows without touching the chooser.
- New policies: replace the LRU victim loop; pin semantics stay.
- Oversize models: CAPO base add/sub swaps whole fields O(1);
  32-bit offsets cap near 207k boxes (~4 GB) — use 64-bit addr.
