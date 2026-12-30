# Hourglass push — principle probe (2026-12-30)

Owner principle: a ladder window pushed past its top does not lose the
overflowed point — it reappears on the other face of a two-sided axis
(DRAM <-> VRAM pair bound by a gear counter). The push is reversible even
when pushed negative (Minkowski-like: crossing the boundary flips face).

## What was built

`hourglass_push.c` — standalone probe, int-only, built with
`gcc -O2 -Wall -Icore`. Model: signed axis over one 20736 field, folded
into a period-2N triangle wave; face A = [0,N), face B = [N,2N) mirrored.
Push = add mod 2N; unpush = subtract. Ladders checked: `1<4<16<64` (x4),
`4<12<48<144` (x3, the 12-push), `4<16<48<192` (x4,x3,x4).
Gear binding via `core/infra/gear_lock.h` (CPU world 128, GPU world 162).

## Receipt (2026-12-30, this machine)

```
ladders: 1<4<16<64 ok=1 | 4<12<48<144 ok=1 | 4<16<48<192 ok=1
overpush: pos 20730 +100 -> face B pos 20641 (mirrored)
full push: pos 20730 +20736 -> face B pos 5 (mirrored N-1-i)
negative: pos 5 -100 -> face B pos 94, and +100 returns to face A pos 5
roundtrip sweep: 207360 (slot,push) pairs all reversible incl. negative
gear_lock: cpu_worlds=1 gpu_worlds=1, product 20736, cycle 144
PASS: 0 failures
```

Note: first run failed 2 checks — the probe author's expected constants
forgot the mirror (`2N-1-m`); the fold logic was right, expectations
corrected, rerun PASS. The sweep is the independent oracle (inverse push).

## Boundaries

- This proves the ADDRESS arithmetic (fold/push/roundtrip), not a runtime
  residency policy. The runtime instance measured the same day: idle trim
  pushes 15GB out of the working set to the disk face and refaults it
  unchanged (+0.37s) — see tesspack_server TESS_IDLE_TRIM.
- `experiments/Hourglass-2026-10-01/hourglass_probe.py` is the older
  Gate-1 layout-bijection test; this probe tests the push/fold principle
  itself.

## VRAM lens push receipt (2026-12-30, RTX 5060 Ti)

`vram_lens_push.cu`: 5.06 MiB reserved on device (64 boxes x 20736 floats,
value = slot id). In-face lens offset +1000: 0 mismatches. Cross-face push
of the last field-box (20736 floats) D2H mirrored into host shadow:
0 mismatches, 0.012 ms (launch-bound at 81 KiB, not saturated PCIe).
Push-back H2D + full checksum: byte-identical (13758750720.0 == before).
Negative window -500: 0 mismatches. PASS.

Build recipe that works on this machine: VsDevCmd (BuildTools 2022) +
pip nvcc `D:\tools\cuda-venv\Lib\site-packages\nvidia\cu13\bin\nvcc.exe`
(the one that built llama.cpp-b13532). D:\CUDA\v13.3 nvcc fails with
"Host compiler targets unsupported OS" against MSVC 14.44 in all modes
tried (manual INCLUDE/LIB, junction path, clang ccbin, -allow-unsupported).

## Lens-scale crossing receipt (2026-12-30, corrected mechanism)

`vram_lens_scale.cu`: both faces hold the identical field resident
(device + host pinned shadow, host stored mirrored). Nothing moves; the
only crossing value per round is the scale delta (a-1 | b+1). Six rounds
(+1000, -500, +20736, -20737, +123456, -654321; cumulative offset to
-530366) — device window vs mirrored host window agree on every sampled
element (0 mismatches). Steady-state round kernel ~0.02 ms regardless of
delta magnitude. Contrast: bulk D2H of the whole 5.06 MiB buffer = 0.193 ms
at 27.4 GB/s — bulk cost grows with size, scalar crossing does not.
This corrects the earlier layer-relocation reading: override-tensor
pinning of top layers measured WORSE (50.3 vs 54.5 tok/s all-CPU) because
it moves data; the lens mechanism moves only the scale scalar.

## Regen-after-loss receipt (2026-12-30, same-rule both faces)

`vram_regen.cu`: slice [442368,546048) zeroed on device (checksum
13758750720.0 -> 12683848320.0), then regenerated LOCALLY by re-applying
the rule — 0.039 ms, zero bytes over PCIe, checksum identical to before.
Transfer-restore of the same slice measured 0.048 ms (both launch-bound
at this size; the point is recoverability without the other face, not
speed). For real weights the "rule" is pack scatter-decode, so regen
cost = refault cost (bridge cold load 12.2 s, warm 2.75 s) — loss is
recoverable because the rule + pack are the shared source on both faces.

## Dormant-box proof (2026-12-30, decisive test)

`vram_dormant.cu`: 12 boxes on device, only window boxes resident (real
values), the rest SENTINEL (-999). CPU only picks the window scalar and
faults boxes in/out; the GPU kernel increments a device-side read counter
per block read. Receipt: round1 (boxes 0..2) sums match truth, sentinel
in boxes 3..11 = 186624/186624 (100% untouched); round2 rotated to boxes
3..5, sentinel in 6..11 = 124416/124416; round3 evicted boxes 0..2 to
sentinel and faulted them back — sums identical. Total block reads = 729
= 81 blocks/box x 3 boxes x 3 rounds, ZERO from dormant boxes. PASS.
Note: first run FAILed only on the counter expectation (per-block, not
per-box counting; corrected to 729) — sentinel/sum proofs held throughout.

## Granularity x4 receipt (2026-12-30, boxes shrunk 4x, count x4)

`vram_fine.cu`: same total buffer, same visible fraction (3/12). Coarse
12x20736 win3: fault-in 0.075 ms (3 ops), compute 0.134 ms (first-kernel
warmup). Fine 48x5184 win12: fault-in 0.165 ms (12 ops), compute 0.017 ms.
Dormant sentinel full in both (186624/186624). Reading: fault-in cost
scales with box COUNT (per-op overhead, 12 ops for same bytes = 2.2x),
compute over same bytes is unchanged. Finer granularity buys window-edge
precision (less overfetch when the needed set is not box-aligned) at the
price of more presentation ops — benefit direction not exercised by the
uniform pattern data.

Expand-boxes rerun (same file, 3-size ladder, order fine→mid→big):
fine 48x5184 win12 fault 0.253 ms (12 ops); mid 12x20736 win3 fault
0.050 ms (3 ops); big 4x62208 win1 fault 0.018 ms (1 op, launch floor).
Compute over same bytes identical (0.019 ms mid/big; fine's 0.211 ms is
first-kernel warmup — it ran first). Dormant sentinel full in all three.
Fault cost tracks presentation-op count (~0.017-0.02 ms/op floor at this
size), so enlarging boxes toward the natural always-needed-together unit
removes the per-op tax; the counter-cost is window-edge overfetch when a
round needs less than one whole big box.

## Final form receipt (2026-12-30): resident-only, scalar-crossed, mergeable

`vram_final.cu`: all 12 boxes loaded to the device ONCE. Per round the
host sends only the shift scalar; the kernel reads
`d[(i+shift) mod TOTAL]` — data never moves, negative shift wraps to the
far side, shift=+TOTAL is the identity revolution. Adjacent windows
merge: separate launches (2x128 blocks) == one launch over the union
(256 blocks) == host truth, at shift 0 AND shift +777. Device block-read
counter = 1536 = launches only; host->device transfers after setup = 0.
PASS. This is the owner's final form: storage stays put on the GPU,
the lens push is index rotation, merging adjacent windows is free.

## Symmetric delete receipt (2026-12-30): one manifest, both faces

`vram_delete.cu`: CPU sends ONE 12-byte manifest (boxes 2,5,9) to the
device. GPU kernel deletes those boxes in its own buffer; HOST deletes
the same boxes in the RAM mirror from the same list. Audit byte-compare:
both sides identical, sentinel cells = 62208/62208 (3 boxes), checksum
2579765760 -> 1872678528. Re-applying the manifest changes nothing
(replay-safe — deletion recorded, not double-applied). Regenerating the
deleted boxes from the rule on-device restores checksum 2579765760
exactly. Delete is a tombstone entry in the manifest, never data loss,
because the rule/pack is identical on both faces.

## Torus laps receipt (2026-12-30): 2nd-time batch ring, snake tail

`vram_torus.cu`: 256-slot ring on device, time frozen into rounds.
Per lap: tail invariant checked on device (reads==writes for every slot
before refill — nothing unprocessed gets overwritten), then produce
generation g, then batch-process the whole ring once. Laps 0..3 all
match host truth per generation. Deliberate overrun (produce gens 4 and
5, process once): the processed sum is gen 5, gen 4 is lost — exactly
one generation, predictable and detectable by the same invariant
(reads == writes-1 after the bite). Running past the revolution is
safe iff the consumer has completed the tail slot before the producer
rewrites it; the freeze makes that checkable per round.

## Chunk overflow receipt (2026-12-30): 14 into a 12-ring, dump-then-eat-on

`vram_chunk.cu`: ring capacity 12, arrivals 14 then 10. Eat up to 12,
process, dump immediately (recorded out, slot cleared), eat the -2
overflow on the freed ring; next round's +2 headroom merges the carry.
Dropped sequence is exactly ids 0..23 in order, dropped_count 24/24,
nothing left staged. Overflow is handled by ring turns (dump frees the
slots the remainder eats into), never by exceeding capacity.

## Memo receipt (2026-12-30): repeated debt is not re-run

`vram_memo.cu`: device ledger (seen bitmap + stored result per id).
Arrivals: ids 0..13, 14..23 (24 computes), then repeats 0..9 and 5..18.
Computes stay 24 while skips grow to 24; every emitted value equals
f(id) in arrival order (48 emits). Repeated work re-emits the stored
receipt. Scope: EXACT id match only — near matches do not qualify; the
real-world analogue in this repo is KV prefix reuse
(`tools/kv_cold_prefix.c`: shared prefix base, decode only the suffix).
Debug note: two FAIL runs were a test-harness bug — audit variable
named `e` collided with the CK macro's internal `cudaError_t e` (the
memcpy destination resolved to the macro's local). Mechanism values
(computes/skips/emitted buffer) were correct throughout; renamed and
PASS clean.
