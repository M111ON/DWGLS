# vector_equation_probe — results

Date: 2026-11-28 · script: `vector_equation_probe.py` · raw: `vector_equation_probe_results.json`
Model: Qwen2.5-0.5B-Instruct-Q8_0 (read-only). 96 random rows (length 896) from 4 tensors, dequantized.
"Equation" = K terms of an orthonormal DCT. lowK = first K frequencies (no index cost); topK = K largest terms (needs K indices too).
Value shown = mean cosine(original, reconstruction). Gaussian baseline = random vectors of equal length.

| K (of 896) | real weights lowK | real topK | Gaussian lowK | Gaussian topK | smooth random-walk lowK |
|---|---|---|---|---|---|
| 28 (3%) | 0.17–0.18 | 0.44–0.45 | 0.178 | 0.445 | 0.979 |
| 56 (6%) | 0.25 | 0.56–0.57 | 0.248 | 0.568 | 0.990 |
| 112 (12.5%) | 0.35–0.36 | 0.70–0.71 | 0.352 | 0.707 | 0.995 |
| 224 (25%) | 0.50–0.51 | 0.85 | 0.500 | 0.850 | 0.998 |

All four tensors (token_embd, blk.0.attn_q, blk.12.ffn_up, blk.23.ffn_gate) match the Gaussian baseline to the 2nd-3rd decimal.
Reordering the 896 positions by stride 37 changes nothing (cos 0.175-0.50, same as natural order).

## Reading
- A single weight row is spectrally indistinguishable from white noise: no short per-vector equation (Fourier / Gabor / epicycle family) can recompute its values.
  Even the best-K upper bound needs 25% of the terms (+ their indices) for cos 0.85.
- The same method gives cos 0.98 at 3% terms on a smooth curve, so the method works; these vectors just have no smooth structure.
- Not tested: structure ACROSS rows (low-rank / shared basis), other layers (norms, late layers), non-DCT bases, downstream task error.
