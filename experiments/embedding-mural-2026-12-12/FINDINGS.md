# Embedding mural - epicycle descriptor demo (2026-12-12)

Return point from the structure talks: render embeddings as epicycle chains into one
magic-context-style mural PNG. This is the first demo.

## What was built

`mural.py` - one tile per embedding, three views of the SAME vector:

1. **epicycle chain over ALL harmonics** - circle per k at the running position,
   radius `|a_k|`, rotated by `arg(a_k)`; the trace is the analytic signal
   `z(t) = sum_k a_k e^{ikt}`. At the sample points `Re z(2*pi*n/N) = v[n]`
   **exactly**, so the drawing IS the embedding, not a summary.
2. **waveform** - the trigonometric interpolant of the embedding.
3. **magnitude bars** - `|a_k|` for every harmonic, top-k highlighted.

Plus doc id and a text snippet per tile (the text-dump part), a per-row digital-root
checksum band, and a JSON sidecar that is the source of truth (the PNG is only a view).

## Receipts (`python experiments/embedding-mural-2026-12-12/mural.py`)

```
docs            64 / 5183   dim 256/768   highlight k 8
dft roundtrip   max|err| = 9.107e-17  (irfft(rfft(v)) == v)
top-k energy    mean 0.233  min 0.197  max 0.287
png             1790x2478  234957 bytes   (build/mural_demo.png)
sidecar         53916 bytes               (build/mural_demo.json)
deterministic   True  (render twice, bytes equal)
checksums       [4, 5, 3, 4, 1, 9, 7, 8]  consistent True
```

## Findings

- **The spectrum is FLAT**: top-8 harmonics carry only 23% of the energy (k=16 38%,
  k=32 60%, k=64 85%, k=96 97%). Embeddings are whitened, so a few harmonics cannot
  summarize them - the epicycle view must use all harmonics to be honest.
- Consequence: every tile looks similar at a glance; the mural is an **observer**
  (matches `docs/SPECTRAL-SIGNATURE-2026-12-11`: magnitude did not beat random
  projections for routing). It shows structure, it does not compress or route.
- Determinism and checksum consistency are asserted from the coefficients, never
  from pixels.

## Next (if continued)

- Try ordering tiles by anchor route so similar docs sit next to each other.
- Try a second view per tile based on phase only (offset-invariant magnitude vs
  phase), since phase is the part that proved exact.
- Scale up: `--n 5183 --cols 144` with a smaller `--tile`.
