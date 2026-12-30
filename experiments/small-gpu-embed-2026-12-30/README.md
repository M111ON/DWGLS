# Small-GPU precomputed embedding — lightness vs reliability (2026-12-30)

Target: small GPU card — owner confirmed **AMD RX 550 (Polaris, 4 GB, Vulkan)**.
Idea: embeddings are computed ahead (offline) and stored quantized, so the
small card only holds the stored corpus and scores queries. Question: how
light can the stored corpus be, and is the ranking still trustworthy?

Run: `python experiments/small-gpu-embed-2026-12-30/measure.py`
(measured on this box, CPU/numpy — RX 550 is not attached here; capacity
numbers are arithmetic on stored bytes and transfer to any 4 GB card,
runtime throughput on the RX 550 itself is NOT measured here.)

Data (already on disk): `experiments/totem-thai-2026-12-21/null_test/`
`bge_docs.npy` (10000x1024 f32) + `bge_real.npy` (300x1024 f32 queries).
Both row-normalized (mean norm 1.0000); exact top1 cosine mean 0.705
(min 0.447) — docs/queries are in the same space.

Reliability = recall@10 / overlap of the quantized ranking vs exact-f32
ranking on the same vectors (qrels not available; this isolates
quantization damage, which is the trust question for precomputed-light storage).

## Receipts

| stored form | B/vector | 1M docs | recall@10 | worst decile |
|---|---|---|---|---|
| f32 exact | 4096 | 4.10 GB | 1.0000 | 1.00 |
| f16 | 2048 | 2.05 GB | **1.0000** | 1.00 |
| int8 per-vector | 1028 | 1.03 GB | **0.9943** | 1.00 |
| f32 truncated dim256 | 1024 | 1.02 GB | 0.6013 | 0.40 |
| f16 truncated dim256 | 512 | 0.51 GB | 0.6017 | 0.40 |
| binary sign 1-bit | 128 | 0.13 GB | 0.7813 | 0.60 |

## Verdict for a 4 GB RX 550

- **f32 does not fit**: 4.10 GB for 1M docs before any runtime buffers.
- **f16 is lossless for ranking here** (recall@10 = 1.0000, 300/300 queries
  identical top-10 sets) at half the bytes — 2.05 GB per 1M docs.
- **int8 per-vector is the sweet spot**: 1.03 GB per 1M docs (quarter of f32)
  with recall@10 0.9943 and worst-decile queries still perfect.
- Dimension truncation to 256 (this encoder is not Matryoshka-trained for it)
  destroys ranking (0.60) at similar bytes to int8 — do not truncate.
- Binary signing is 32x lighter but loses ~22% of top-10 — only as a coarse
  prefilter with exact re-rank, never as the final ranking.

## Live embedding test (same session, real model run)

`live_test.py` against a throwaway llama-server
(`D:\llama\llama-b13532-cuda13.5\llama-server.exe`,
`D:\llama\multilingual-e5-small-q8_0-fixed.gguf`, --embedding -c 512,
port 18123; server killed after the test):

- 8 docs embedded live: dim **384**, all row norms = 1.0000.
- Determinism: same text embedded in a separate request -> cosine
  **0.999963** (near-identical, not bit-exact on GPU).
- Topic matching with prefix contract (passage:/query:): **3/3 top1**
  (bread->#2 cos 0.879, shares->#1 cos 0.859, photosynthesis->#4 cos 0.875).
- Without prefixes: also 3/3 top1 on this easy, well-separated toy set,
  cosines similar (0.892/0.874/0.882). Honest bound: this toy set is too
  easy to expose prefix-contract damage — no degradation claim either way;
  the contract rule (#8316) still stands for harder sets and index/query
  pairs that must share one space.

Live-model note: e5-small q8_0 GGUF is ~118 MB class; the stored-vector
lightness numbers above are for bge 1024d. At 384d, f16 storage is
768 B/vector (0.77 GB per 1M docs) — the small-card conclusion strengthens.

Caveats: single corpus/encoder (bge 1024d), queries = stored bge_real set,
no qrel-based relevance judgment; RX 550 Vulkan throughput (tokens/s,
search latency) must be measured on a box that actually has the card —
llama.cpp Vulkan on Polaris or a plain Vulkan compute matmul are the paths.
Embedding-contract rule still binds (#8316): query must be embedded by the
same model/dim/prefixes/precision as the stored corpus, or results are
silently garbage regardless of storage lightness.
