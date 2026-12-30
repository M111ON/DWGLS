# Totem layer contract (draft, 2026-12-21)

Status: draft. Evidence: SciFact (5,183 docs x 768, nomic-embed-text-v2-moe), synthetic 20k, probe/gate/merge scripts in this folder.

| Item | Requirement | Evidence |
|---|---|---|
| Safety cap | alpha <= 1/4 always provable; W=1e9 gives alpha == cap exactly | synthetic + SciFact |
| Working force | cap = 1/16 (2^-4), ramp alpha = cap*S/(S+c), c = 0.5 (provisional) | acceptable recall ~0.88-0.90 |
| Mixing | mix at score level: (1-a)*cos768(q,x) + a*(tbar . x_d). Do NOT use 256 shortlist + plain 768 rescore | gear variant == baseline (.7933) |
| Gate | g = max(0,(cos-theta)/(1-theta)); theta = per-dimension percentile p90-p99 of UNRELATED pairs (256 needs higher theta than 768) | alpha repeat ~3.5x new at p99 |
| Tiers | hot totems 768, promoted totems 256 (renormalise at use) | top-10 overlap .97, recall delta <= .013 |
| Stored form | (s = sum w*unit(t), W = sum w, ids) in 256-d; never store a renormalised direction or naive mean | order-invariant, replay-safe |
| Merge | only near pairs, group size <= 4 | larger groups dilute direction |
| Signal | create/reweight totems only on real acceptance; no signal = no totem | control arm had no effect |
| --no-totem | read and write disabled together; must equal baseline 100% | synthetic pass (SciFact not yet) |
| Recall floor | owner to set a number before tuning | open |

## Open checks (priority order)
1. Real acceptance signal incl. ~30% wrong feedback on SciFact
2. Feedback loop (totems built from totem-influenced answers) on real data
3. Theta calibration when the registry grows (~1,400 totems); bucket pre-selection
4. Statistical confidence (bootstrap / larger set / second embedder)
5. Fixed-point alpha (shift by 4) bound and cross-machine determinism
6. Promotion policy (cold criterion, hysteresis, idempotent promote)
7. Drifting preferences and decay of old totems
8. Provisional constants: c, merge group size, per-totem W cap

## Update 2026-12-21 (accept_loop.py, 10 seeds, 3 rounds, click 0.8, 256-d, cap 1/16)
- Checks 1+2 done on SciFact: benefit is small but positive and survives wrong feedback; no concentration (top-5 totems hold 5-8% of weight, falling); new-query recall unchanged (delta within +-0.004).
- Repeat-query top-1 delta after round 3: +0.021 (noise 0), +0.012..+0.016 (noise 0.3), +0.007..+0.008 (noise 0.5, within seed noise). Gate p99 keeps alpha(new) ~half of p90.
- Still open: 3-8 above, plus real acceptance weights and a second dataset/embedder.

## Update 2026-12-21 (path_prefix.py) - owner clarification: totems are path-addressed
- Totem address = the path a query walked when its answer was taken out (created only after real use). A short prefix (3 letters of the outer cube) is enough to focus; lookup is a prefix match, not a cosine scan over all totems. Earlier flat-registry results are therefore an approximation.
- Sim (8-way 3-level k-means tree = 512 cells, 5 seeds, 30% wrong feedback): prefix L=3 match only (no cosine gate) gave the best repeat gain (+0.033 top-1 exact repeat, +0.036 near repeat), new-query recall +0.001; flat cosine gate +0.012 / +0.027. L=1 is non-specific (alpha at cap for everyone, 0 gain on repeat). Cosine gate on top of the prefix lowers coverage and gain.
- Cost: near repeats (noise cos~0.9) miss their cell ~17% of the time at L=3 -> needs sibling/back-off lookup. Only 45% of new queries share a cell with a totem (alpha_new 0.024 vs 0.006 with cosine).
- Not modelled: the real tree/cube path, candidate restriction by path, path creation cost. Gate p-theta item is replaced by prefix depth + back-off.

## Correction note 2026-12-21 (read before trusting the path_prefix numbers)
- path_prefix.py used a self-built 8-way k-means tree over doc vectors and "near repeat" = query + random noise (cos~0.9). Near-repeat cell hit at L=3 was 83% there. Measured on the real kv_anchors.bin (K=512, walk-in-spanning-2026-12-21): near repeats keep the same L=3 prefix only 55% (66% with back-off). Treat 83% as a best case, not a result. Target is >=95%.
- Walk order matters: best-first by query distance, not BFS over the tree; paths must be built at full dimension (256-d entry match only 36.7%).
- All totem results so far are English SciFact with nomic-embed-text-v2-moe. Thai queries are NOT tested. Totem gains are measured only for repeated/similar queries (feedback), not general retrieval quality.
- Cross-encoder acceptance-signal test (rerank_eval.py) was started on Aventador and cancelled (CPU too slow; do not run torch there). No result. Do it with the owner's own reranker or on another machine.
- Open: Thai baseline (recall of nomic on Thai queries) before judging totem benefit; 512-token cap for long docs (chunking affects which doc a totem points at).
