# regen determinism (2026-12-02)

Question: can a second side regenerate the 2304-cell table from (seed, address) bit-exactly?
Setup: N=2304 cells x 64 words, CPU (MSVC /O2) vs GPU0 vs GPU1 (both GTX 1050 Ti, sm_61, same card model),
block 128 vs 32, nvcc 12.6, 3 flag sets. Raw output: result.txt. Re-run: build_run.bat.

| variant | default (fmad on) | --fmad=false | --use_fast_math |
|---|---|---|---|
| INT (splitmix64)            | all equal | all equal | all equal |
| FLT sinf/expf/sqrtf/powf    | CPU != GPU (2304/2304); GPU0 == GPU1 | CPU != GPU; GPU0 == GPU1 | CPU != GPU (up to 20480 ulp); GPU0 == GPU1 |
| float sum, sequential       | CPU != GPU (1682/2304) | all equal | CPU != GPU (fmad back on) |
| float sum, tree             | CPU != GPU (1528/2304) | all equal | CPU != GPU |

Findings
- Integer-only generator: bit-identical on CPU, both GPUs, any block size. Safe to regenerate.
- Float transcendentals: CPU libm vs CUDA libdevice never match, even with fmad off. Do not regenerate with sinf/expf/powf across CPU/GPU.
- Float +,*: matches CPU only when fmad is off (explicit --fmad=false, or no contraction on both sides). With default flags the compiler fuses mul+add on GPU only.
- Launch shape (block 32 vs 128) did not change results here: each cell is computed by one thread in fixed order. Does not cover atomics or cross-thread reductions.

Limits
- Both GPUs are the same model/driver, so GPU0 == GPU1 is the weak case. Different architectures / driver versions are untested.
- One seed. INT equality is expected by construction (pure integer ops are defined by the language), so it is a sanity check, not strong evidence.

Next
- Use INT / fixed-point as the canonical generator for the satree table; keep float only as a checked, per-device-validated option.
- Handshake: exchange N plus the total hash of a test generation (INT total hash for seed 0x5A7B4E2304 = dc9af84513bbb57a).
