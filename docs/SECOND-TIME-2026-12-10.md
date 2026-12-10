# SECOND-TIME-2026-12-10

**Folder:** `experiments/second-time-2026-12-10/second_time_probe.c` · **Status:** experiment, no consumer
**Header under test:** `core/infra/fibo_spine.h` (Fibo Spine + P5H Ribcage + Jet Bridge)

The owner's "2nd time" idea: a turn-based barrier where the inside assembles while the outside
clock keeps running, so nobody waits. This probe drives the real header and checks the frame
algebra, the residual handoff, and the outside clock.

## Receipts (gcc MinGW, 18 passed / 0 failed)

- tick 12 never appears on the orchestrator clock.
- Bridge fires when the clock reaches frame 11; re-entry frame is 1 (13 mod 12).
- The call after the bridge lands on frame 2.
- The outside clock (`tick_count`) advances on every call - it never stops for the bridge.
- 1728 jet-bridge hops produce 1728 distinct residual addresses (nothing overwritten);
  bridged pipes report `current_tick = 1`; resident count 1728 inside, 0 after every return.
- The bridge costs the outside clock nothing: `tick_count` does not move between hop and
  return, regardless of inside work.
- Ribcage freeze at the barrier covers every bridged pipe entry, sets
  `residual_off = bond_key`, increments `freeze_count` and flags the pipes FROZEN.

## Two findings - the cycle is not 12

1. **Bridge period is 11 calls, not 12** (bridges at call 11 and 21). The orchestrator clock
   visits frames 1..11 in steady state; frame 0 exists only as the initial state and at the
   first bridge reset. Because the jump is 11 -> 1, frame 0 is never seen again.
2. **`PIPE_FLAG_BRIDGED` is never cleared in global mode**, so only the first bridge resets the
   pipes to frame 0. After that the pipes follow the orchestrator and run the cycle 2..11
   (10 frames). Per-pipe mode does clear the flag at wrap; global mode does not.

So the documented "1728 pipes x 12 ticks = 20736 slots" is not what the steady state does:
the effective cycle has 10-11 frames, and 1-2 of the 12 tick states are unused.

## What is NOT proven

That real threads on CPU/GPU overlap. The header comment claims the bridge window is used for
async work while the GPU processes; that is a serve-path runtime property, not something a
single-threaded unit test can show.

## Recommendation

Pick one convention and make the code agree: re-enter at **0** (`12 mod 12`, the natural ring
wrap, matches the pipe reset and uses all 12 frames) or at **1** (the documented `13 mod 12`,
an 11-frame cycle). Then clear `PIPE_FLAG_BRIDGED` when the pipe wraps so every bridge resets
its pipes. Note that `tests/test_fibo_checkpoint.c:91-92` codifies today's behaviour
(`global_tick == 2` after 12 calls), so changing the convention changes that test.

## Repro

```powershell
cd I:\DWGLS-native-fs\experiments\second-time-2026-12-10
gcc -O2 -std=gnu11 -I..\..\core -I..\..\core\infra -o second_time_probe second_time_probe.c
.\second_time_probe.exe
```
