# KV-LIGHT-BASE-2026-12-11

Owner idea (2026-12-11): keep state in a light form first, convert to the heavy
form only when needed. Applied to COLD-KV: the base clipboard is the heavy part
(F16 KV of the prompt), while its TOKEN log is exact input.

**Change:** `tools/kv_cold_delta.c` now also spills the base tokens (`cold_base_tokens.kvd`,
the existing KVD format) and rebuilds the base by prefill on a fresh context, then
compares it with the held base by `memcmp` - binary truth, not similarity.

## Receipts (Qwen2.5-0.5B-Instruct-Q8_0, CPU, F16 KV, flash off)

```
tokens: base=29 d1=33 d2=33 total=95
HOLD: base 29 tok 357300 B -> build\kvslots\cold_base.kvcb
LIGHT: base as 29 tokens -> rebuilt BIT-EXACT (357300 B, 1863 ms) vs stored KV 357300 B
CHAIN1: PASS (resume base+d1 vs live, 763200 B)
CHAIN2: PASS (file path base+d1+d2 vs live, 1169100 B)
SIZES: base=357324 B d1=148 B d2=148 B | cold-stored=357620 B vs live-full=1169100 B (3.3x)
LIGHT-SIZES: base-KV=357324 B vs base-token-log=132 B (2707x smaller) | rebuild 1863 ms
PASS: spill→reconstruct bit-exact, chained
```

## Reading

- The heavy base is reconstructible from the light log at **zero information loss**
  on this kernel: bit-exact, and the resumed chain still matches the live path.
- The trade is explicit: **132 B + 1.86 s of prefill** versus **357 KB instantly**.
  This is a policy knob (store light, or keep hot bases heavy), not a compression.
- Caveat: 29-token prompt, 0.5B model, CPU. The rebuild cost is the prefill the
  base was created to avoid; it only pays off when the base is cold and storage is
  the scarce resource.

`DIAG1` (next-token live vs fresh full decode) prints DIFF by design - split and
fused batch histories leave different scratch bytes; it is a diagnostic, not part
of the verdict.
