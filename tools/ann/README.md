# tools/ann — ANN line (seed identity engine)

Separated from the tensor/lookbook lines on purpose (owner, 2026-12-31):
one decode book (256 = token 64 × second-axis 4), sections by use.

- **ANN line (this folder):** split pools — outer letter pool 52 +
  inner card pool 12×4=48. Identity/fingerprint only: search at seed
  level (3 coarse + 12 inner pairs per view; full name 54 symbols,
  independent 30), answer at vector level via the ANN itself.
  Inner pair engine: PAIRMODE in gen_swarm.py (token stage coarse,
  symbol stage refine; partner derived, never stored).
- **Tensor line (not here):** letter × color = 256 lookup for model
  weight bytes (experiments/lcc-wire-2026-12-30, geo_cube_serve).
- **Lookbook line (not here):** card × symbol = 256 inner-face reading.

Files:
- `gen_swarm.py` — builds `mockup_swarm.html` (swarm canvas + 2-layer
  cube, inner-pair toggle). Data: bge corpus at
  experiments/totem-thai-2026-12-21/null_test/bge_docs.npy (repo-relative).
- `mockup_swarm.html` — generated output (open in browser).
- `gen_mockup.py` / `mockup_seed_field.html` — v1 light-field mockup.
- Provenance: experiments/small-gpu-embed-2026-12-30 (same engine,
  experiments copy kept as the working original).
