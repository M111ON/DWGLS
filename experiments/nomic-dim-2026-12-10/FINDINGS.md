# nomic dim probe - the same text at different widths

Date 2026-12-10 · `nomic_dim_probe.py` · results `results.txt`
Model: nomic-embed-text-v2-moe via the :18095 sidecar (Matryoshka 768/512/256).
32 words (English + Thai), prefix `search_document:`, L2-normalised, then cut to d dims and re-normalised.

## Findings

1. **The sidecar ignores a `dimensions` request field** - it always returns 768 values. Any width
   reduction is client-side truncation of the Matryoshka vector.
2. **Retained energy is word-independent**: the mean norm of the first d dims of a unit 768-d
   vector is 0.929 (640), 0.837 (512), 0.735 (384), 0.627 (256); the spread across words at 512
   is only 0.820-0.849. The cut is a property of the model's basis, not of the word.
3. **The similarity structure degrades gracefully**: Pearson r of the pairwise-similarity matrix
   against 768 is 0.995 (640), 0.989 (512), 0.981 (384), 0.959 (256), 0.896 (128), 0.62 (32).
4. **Top-5 neighbour overlap**: 0.931 (640), 0.938 (512), 0.894 (384), 0.825 (256), 0.750 (128),
   0.669 (64).
5. **What changes is often not a semantic error**: at 256 the changed nearest neighbours were
   dog: puppy -> หมา, ice: water -> น้ำ (the Thai synonym), sun: moon -> star, rose: star -> sun.

## Practical reading

- 512 dims = 67% of the bytes for r=0.989 / top-5 0.938 - nearly free.
- 256 dims = 33% of the bytes for r=0.959 / top-5 0.825 - usable, measurable loss.
- <=128 dims starts losing neighbours; 32 is a different space.

Caveat: 32 words only, one prefix, no retrieval task - this measures representation stability,
not recall.

## Query pattern vs document pattern, and Qwen3-Embedding-0.6B (same day, after the owner asked)

The first run used ONE pattern for every model (`search_document: `), which is nomic's
document pattern - not a query pattern, and not Qwen3's format at all. Rerun with each model's
own query pattern (`search_query: ` for nomic; `Instruct: ...\nQuery: ` for Qwen3), plus Qwen3
with no prefix:

| model / pattern | width | at 2/3: r / top-5 | at 1/3: r / top-5 |
|---|---|---|---|
| nomic, document | 768 | .989 / .938 | .959 / .825 |
| nomic, query | 768 | .977 / .856 | .934 / .725 |
| Qwen3, plain | 1024 | .989 / .938 | .962 / .875 |
| Qwen3, instruct query | 1024 | .982 / .875 | .937 / .831 |

- Both servers ignore the `dimensions` request field (always return the full width).
- Both models are Matryoshka: at 2/3 width r >= .977, at 1/3 r ~ .93-.96, below 1/8 it degrades.
- The **query** embedding loses more under truncation than the document embedding in both
  models - the instruction/query pattern concentrates information in more dims.
- Caveat unchanged: 32 words, no retrieval task.
