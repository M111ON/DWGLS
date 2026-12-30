# Hourglass Push — Lens/Scalar Mechanism Receipts (2026-12-30)

## Objective

Test the owner's mechanism chain end-to-end on real hardware: data stays
put (GPU-resident, uniform boxes); the only thing crossing between CPU
and GPU is a scalar (round scale/shift); boxes push each other by index
rotation (`a-1 | b+1`, total constant); dormant boxes are never touched;
adjacent windows merge free; deletion is a manifest entry, not data
loss; a time-frozen torus batch can run past one revolution if the
consumer completes the tail slot before refill; overflow beyond ring
capacity is eaten after dump; repeated work re-emits its stored receipt
instead of re-running.

## Method

All GPU tests: RTX 5060 Ti, nvcc (pip cu13) `sm_120`, sources in
`experiments/hourglass-push-2026-12-30/` (each header states its build
recipe). CPU-side math test: `hourglass_push.c` (gcc, `-Icore`).
Verification style: device-side read counters, sentinel bytes for
"never presented", checksums, host-truth sums computed independently.

## Receipts

| Test | Source | Result |
|---|---|---|
| Push-through ladder + negative (host math) | `hourglass_push.c` | 207,360 pairs reversible; push past edge appears mirrored on far side; gear_lock 128×162=20736 |
| Lens push on VRAM buffers | `vram_lens_push.cu` | same-side/cross-side/negative roundtrip exact |
| Scale-only crossing (final model correction) | `vram_lens_scale.cu` | ~0.02 ms/round regardless of delta incl. negative; vs 0.193 ms shipping the buffer |
| Symmetric-rule regeneration | `vram_regen.cu` | zeroed slice rebuilt on-device from rule, checksum identical, 0 PCIe bytes |
| Dormant boxes never touched | `vram_dormant.cu` | sentinel 186624/186624 and 124416/124416; block-reads 729 = launches only |
| Granularity ×1/4 and ×3 (box size trade) | `vram_fine.cu` | fault-in 0.253 ms (12 ops) / 0.050 (3) / 0.018 (1); compute unchanged; fault tax is per-op (~0.017–0.02 ms floor) |
| Final form: resident-only + merge | `vram_final.cu` | 0 transfers after setup; separate == merged == truth at shift 0 and +777; block-reads 1536 = launches only |
| Symmetric delete via one manifest | `vram_delete.cu` | both faces byte-identical after delete; replay idempotent; regen restores checksum 2579765760 exactly |
| Torus laps (2nd time) | `vram_torus.cu` | 4 laps safe under reads==writes tail invariant; forced overrun loses exactly one generation |
| Chunk overflow 14 into 12-ring | `vram_chunk.cu` | dropped ids 0..23 in order, 24/24, ring never exceeds capacity |
| Memo ledger (repeated debt) | `vram_memo.cu` | computes stuck at 24 unique while skips → 24; all 48 emits match f(id) |

## Honest bounds (what was NOT shown)

- **Speed is not restored by the lens.** Per-token compute still costs
  what it costs on the face that runs it (measured: Spark full-GPU
  ~190 tok/s vs CPU 54.5; ngl splits collapse). The mechanism bounds
  residency and traffic; it does not reduce mandatory compute.
- Test data is pattern (`value = slot id`, rule-regenerable for free).
  Real weights regenerate by decoding the pack (bridge cold load
  12.2 s measured today) — delete→regen on real tensors is NOT yet
  exercised on device.
- All GPU buffers are MB-scale; timings at this size are launch-bound.
  GB-scale fault/transfer rates under this mechanism are unmeasured.
- Memo reuse is exact-id match only. Real analogue: KV prefix reuse
  (`tools/kv_cold_prefix.c`), already in repo.
- No concurrency tested (single buffer/stream per test).
- Failures that were test-harness bugs, recorded in the experiment
  README: per-block vs per-box counter expectation; `e` variable
  colliding with the CK macro's `cudaError_t e`.

## Verdict: promotion to main system?

**Not yet into `core/`/`tools/` as a serve path.** The mechanism is
proven as a mechanism, but per the wiring gate it needs a consumer and
real-data evidence first. Promotion requires, in order:

1. Real-tensor test: delete a tensor slice from a real `.tesspack` on
   device, regenerate from pack, checksum equal — the pattern-data
   receipts above must be re-earned on real bytes.
2. GB-scale measurement: fault-in/transfer rates at model scale under
   the scalar+ring discipline.
3. Consumer wiring: `tesspack_server` currently materializes (~15 GB)
   and emits empty output under b13532; the bridge path
   (`tesspack_bridge.c`, tokens 248/248, logits diff 0 measured today)
   is the candidate root to wire the resident+scalar discipline into.

Until 1–3 land, this stays as a tested experiment record
(`experiments/hourglass-push-2026-12-30/`), which is where it is now.
