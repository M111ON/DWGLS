# Climate-slide (144-ring) phase-shift probe — 2026-12-11

## Goal
Test the hypothesis (unmeasured, 2026-12-11 discussion):
> a “climate slide” on the 144-ring behaves like a PHASE shift, so |DFT(record)| is invariant to the slide while the phase carries the slide offset. If true, magnitude can be a slide-invariant content key and phase the slide readout.

## Actual API/constants read (from repo)
- `core/clim_record.h`
  - `CLIM_W_MAX 144u` (“shared KIS-ring scale, cf. SBR_RING”). `ClimRec.w` must be `< CLIM_W_MAX`. `clim_slide(ClimRec*, uint64_t delta)` does `offset += delta;` (sets `flags |= CLIM_FLAG_SLIDING` if nonzero), reseals checksum. `clim_apply` gives logical position `slot + offset`. This is a **linear window offset** slide over payload (window `[k,k+20736)`), not a circular rotation of a 144-length array.
  - `build/test_clim.bin` is a 40-byte ClimRec file (header + record), **not** a 144-length climate series.
- `core/scale_bridge.h`
  - `SBR_RING 144u`, W in `[0,144)` via `w % 144` / ring math. “144-ring” = 144 ring positions.
- `docs/ANN-CLIMATE-CAMPAIGN-2026-09-24.md` (context): discusses “climate” in the ANN campaign sense (timeline/window drift/shift themes) — no DFT/phase definition for a 144-ring record is defined there; the DFT phase-shift idea is the hypothesis under test.

## What was tested (explicit model)
Because no 144-length CLIM payload record array was found in `build/` or `tess_out/`, the probe used **synthetic deterministic records** of length `N=144` (indexed by ring position `i=0..143`) and modeled **“climate slide by offset s” as a circular shift**:
- `r_s[i] = r[(i - s) mod N]` (implemented as `numpy.roll(r, s)`).
- This is the standard DFT circular-shift law: `DFT{r_s}[k] = DFT{r}[k] * exp(-j*2π*k*s/N)`, so `|DFT{r_s}| = |DFT{r}|` and phase encodes `s`.

Probe code: `experiments/climate-phase-2026-12-11/probe.py`  
Results JSON: `experiments/climate-phase-2026-12-11/probe_results.json`

## Receipts (from probe run)
Constants: `N=144 (CLIM_W_MAX/SBR_RING)`. Slides tested: all `s ∈ {0..143}` (144 offsets). Data: 3 deterministic synthetic records (`structured_mix`, `random_seed20261211`, `sparse_impulses`).

| Record | slides tested | max \|mag_s − mag_0\| | phase recovery (argmax of IFFT(conj(X0)*Xs)=s) | mag unique keys (tol 1e-8) | slides collided into same mag sig |
|---|---:|---:|---:|---:|---:|
| structured_mix | 144 | 9.095e-13 | 144/144 (100%) | 1 | 143 |
| random_seed20261211 | 144 | 1.137e-12 | 144/144 (100%) | 1 | 143 |
| sparse_impulses | 144 | 9.095e-13 | 144/144 (100%) | 1 | 143 |

Notes from run:
- Magnitude differences are at floating-point noise level (~1e-12), well below 1e-6.
- Phase recovery via cross-correlation was exact for every tested slide in all three records (144/144).
- Under magnitude-only comparison (tolerance 1e-8), **all 144 slides of the same base record collapsed to 1 magnitude signature** (so 143 collisions per record) — i.e. magnitude does not distinguish slide offset; it is slide-invariant.

## Verdict (honest)
**SUPPORTED (under the circular-shift model of “slide” on a 144-ring record).**

- **|DFT| invariance:** supported in all tested synthetic cases (max |Δmag| ≤ ~1.1e-12 across all 144 slides).
- **Phase carries slide offset:** supported in all tested synthetic cases (cross-correlation recovered `s` exactly for all `s∈{0..143}`).
- **Collision cost (magnitude-only key):** for a fixed base record, every circular slide produces the same magnitude spectrum ⇒ magnitude is a slide-invariant key but **cannot distinguish which slide offset was applied** (all slides collide into the same magnitude class). This is the expected invariance cost.

### Important caveats (do not overclaim)
- This tests the **DFT circular-shift theorem** on length-144 ring-indexed sequences. It does **not** prove the same statement for `ClimRec.clim_slide`’s linear `offset += delta` over arbitrary payload windows except by analogy; the mapping between “window slide over data” and “circular shift of a 144-sample ring record” must be defined explicitly before transferring the conclusion.
- **No real CLIM-bearing 144-length data** was used (none found in `build/`/`tess_out/` beyond `test_clim.bin` metadata). Results are on synthetic deterministic signals only.
- If “climate slide” in your intended sense means a different operation than circular rotation of a 144-length ring sequence, this result is **not** directly applicable — and in that case the hypothesis would need a new probe tied to that exact operation.
