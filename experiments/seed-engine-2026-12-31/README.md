# seed-engine — ANN line (seed identity engine)

Separated from the tensor/lookbook lines on purpose (owner, 2026-12-31):
one decode book (256 = token 64 × second-axis 4), sections by use.

- **ANN line (this folder):** split pools — outer letter pool 52 +
  inner card pool 12×4=48. Identity/fingerprint only: search at seed
  level (3 coarse + 12 inner pairs per view; full name 54 symbols,
  independent 30), answer at vector level via the ANN itself.
  Inner pair engine: PAIRMODE in gen_swarm.py (token stage coarse,
  symbol stage refine; partner derived, never stored).
- **Tensor line (not here):** letter × color = 256 lookup for model
  weight bytes.
- **Lookbook line (not here):** card × symbol = 256 inner-face reading.

Rule (owner, 2026-12-31): DWGLS repo work stays normal in DWGLS
(committed); only the SEED-CREATING part lives here at D:/tools/ann
so the ANN stack does not get confused with tensor/lookbook work.
Generated .html outputs are NOT kept here (regenerable; the committed
copy lives at DWGLS tools/ann_seed_swarm.html).

Files (creators only):
- `gen_swarm.py` — seed creator v2: builds the swarm mockup
  (swarm canvas + 2-layer cube, inner-pair toggle) into DWGLS
  tools/ann_seed_swarm.html when run from the repo copy; this copy
  writes next to itself. Data: bge_docs.npy (see DOCS path inside).
- `gen_mockup.py` — seed creator v1 (light-field mockup generator).
- Provenance: DWGLS experiments/small-gpu-embed-2026-12-30 is the
  working original; DWGLS tools/ flat copy is committed (1a64a43).
