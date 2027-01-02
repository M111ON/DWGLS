# HANDOFF-CURRENT — read this FIRST

> Fixed entry point for any session / any platform. Overwrite at the end of each session.
> Do NOT search the repo to find state — this file IS the state. Read only the links you need.

updated: 2027-01-02  ·  repo: D:\DWGLS-native-fs (this box; older notes may say I:)  ·  branch: feat/geo-native-fs  ·  HEAD: 0bbe8fc (SHORTREF experiment uncommitted, review findings open)
<!-- claims:start -->
## Session claims (parallel agents) — a claim only blocks its own task
| agent | claimed (UTC) | ttl h | task |
|---|---|---|---|
| opencode-qoFVBOL4 | 2027-01-01T17:24:46Z | 3 | commit SHORTREF + WP3 CPU resolver 2027-01-02 |
<!-- claims:end -->

## Session 2027-01-02c (SHORTREF committed + WP3 CPU resolver real slice)

**State in one line:** SHORTREF WP1/WP2/WP3 committed (`0204551`, `05677a4`, not pushed); WP3 CPU resolver proven on a real .tesspack. Engine1 (WP6), GPU resolver, and production wiring remain open.

- WP3 `resolver/box_resolver.c`: seek-reads only located ranges, CRC-verifies each vs locator; statuses hit/EMPTY/NOT_FOUND/RANGE/CRC_MISMATCH all tested (12/12).
- Real slice: `make_real_registry.py` builds a registry pointing into `build/tiny_diff.tesspack` capos directly (no copy). 22 capos resolve + CRC ok; control bytes 2,348 / pack 1,033,561 = **0.227%**; resolve-only ~0.94–1.26 µs/box; resolve+read+bitwise-CRC ~1.2 ms/box (table CRC is a later optimization only if cold path demands).
- Next: WP6 Engine1 spec+fixture (coarse ring count, dual-line normal/peak-taming, `S1 <= 1.20x raw` gate) — needs design decision, not yet implemented. GPU/memory-view resolver is separate later work.

## Session 2027-01-02b (SHORTREF review findings fixed: CRC-64 + validation gaps)

**State in one line:** All 2027-01-02 review findings fixed and re-verified green (C 66/0, fixture mode 67/0, selector 26/0, Python oracle 70/0); still experiment-only, uncommitted.

- **Checksum changed FNV-1a -> CRC-64/ECMA-182** with tess params (poly `0x42F0E1EBA9EA3693`, init/xorout all-ones, same as `tess_crc64` in `core/geo_tess_container.h:579`). Known-vector tests both sides: empty=0, `"123456789"`=`0x62EC59E3F1A4F00A` (CRC-64/WE catalogue). Fixtures regenerated (all trailers/content checksums changed).
- `sref_resolve_descriptor_box` now rejects snapshot mismatch (`SREF_E_SNAPSHOT`); decode rejects nonzero header reserved (@56), nonzero record reserved (@80/@88), record source_id != header source_id; wavelet record with nonzero timeline_ref rejected; zero-box descriptor rejected at encode/decode. Python oracle mirrors all of these.
- Fixed the two vacuous oracle mutation checks (now strip content_checksum like the valid comparisons; unmutated would now correctly compare equal).
- Still open (unchanged scope): expected_len/expected_checksum verification belongs to WP3 resolver; real .tesspack/GPU proof not started. RDH/LCC/Y6 rejected as integrity checksums (address/signature/rank categories); xxHash deferred unless WP3 measurement demands it.

## Session 2027-01-02 (independent review of SHORTREF experiment code)

**State in one line:** Re-ran all suites green (C 56/0, selector 26/0, Python 66/0) but adversarial probes found 1 load-bearing bug + 4 validation gaps; receipts are reproducible yet overstate what is proven. No code fix applied in this review round.

Findings (all reproduced by execution):
1. **FNV-1a offset basis wrong (bug):** `1469598103934665603ULL` (19 digits) in `contract/shortref_contract.h:180` and identical wrong constant in `verify/oracle_contract.py:51`. Standard is `14695981039346656037` = `0xcbf29ce484222325`. Repo fnv("")=`0x14650fb0739d0383`, fnv("a")=`0x44bd8ad473cd9906` vs standard `0xaf63dc4c8601ec8c`. Both implementations share the wrong constant, so the "independent" oracle cannot catch it. Fix changes all registry trailers/content checksums/fixtures.
2. **Snapshot not checked on resolve:** `sref_resolve_descriptor_box` checks registry_version + engine fingerprint but not `snapshot_id` (descriptor `0xDEAD` vs registry `0x20270101` resolved OK).
3. **expected_len/expected_checksum never verified** in the C resolve path (99999/0xBAD accepted). WP3 resolver duty, but current "resolve" claim overstates.
4. **Reserved bytes not validated:** record reserved u64s (offset 80/88) and registry header reserved u64 (@56) accept nonzero after reseal, in both C decode and Python oracle. Record `source_id` != header `source_id` also accepted both sides.
5. **Two vacuous oracle checks:** `oracle_contract.py:364,369` compare full records incl. `content_checksum` against placeholder constants while fixtures carry real store FNVs — they pass even unmutated (proven by execution).
6. Minor: zero-box descriptor encodes/decodes (selector rejects empty); wavelet record may carry nonzero `timeline_ref`; Python oracle lacks C's count/capacity/max-box bounds; `sref_selector_build_groups` trusts sorted input (safe via `prepare()`).

Sound parts (verified by reading + rerun): LE wire helpers, exact-length framing, canonical sort + duplicate rejection, checksum-before-semantic order in decode, empty-record zero discipline, offset+length overflow check, selector canonicalize/group spans and descriptor-byte invariance across profiles.

Next action (owner call): fix FNV constant + regenerate fixtures/receipts, add snapshot check, reserved-byte/source checks, repair vacuous oracle checks, add known-vector FNV test (empty/"a"). Then re-run all suites.

## Session 2027-01-01 (SHORTREF WP1/WP2 contract slice + old L-Block recheck)

**State in one line:** SHORTREF descriptor/registry contract and CPU factor selector are implemented as experiment-only slices with green C/Python receipts; real-pack/GPU resolver and Engine1/2 remain open. The 2026-12-30 L-Block depth2 item was already implemented in `6501c21` and was re-verified green.

Done (uncommitted files under `experiments/shortref-2027-01-01/`; no production `core/`, `tools/`, or `Makefile` changes):
- **WP1 contract/registry:** `contract/shortref_contract.h` + `contract/test_contract.c` + 13 fixture files including synthetic `box_store.bin`; C normal mode **56/0**, fixture-writer mode **57/0**. Wire: descriptor `76 + 4*n` bytes with exact-length framing; registry `64 + 96*n + 8` FNV-1a trailer; explicit `EMPTY` / `NOT_FOUND` / `RANGE` / `VERSION` / `ENGINE` / `CHECKSUM` / `REGISTRY` errors.
- **WP2 selector:** `selector/selector.h` + tests **26/0**. Proposed D6 grouping: 2:3 block=6, 4:3 block=12; factor profile changes group spans only, canonical `box_ids` and encoded descriptor bytes are identical.
- **WP4-contract partial:** `verify/oracle_contract.py` independent Python parser/expected table/store-byte/content-checksum/semantic-mutation checks **66/0**; report `verify/REPORT.md`.
- Docs added: experiment `README.md`, `contract/contract.md`, folder READMEs. The top-level `docs/SHORTREF-DESIGN-2027-01-01.md` and `SHORTREF-WORK-PACKAGES-2027-01-01.md` were already untracked draft v0.3 and remain owner-review documents.
- Old geometry lane rechecked: `experiments/lblock-snap-2026-12-30/ad_walk.py` PASS (16-cycle, 2 start ports); all 4 triangle/honeycomb Python probes ALL PASS (5 Python probes total including ad_walk); `build/test_hilbertT.exe` ALL PASS.

Prior-art verdict: **new experiment** for `(short_ref, box_id)` registry/selector — grep found no existing implementation; `core/bub_hyper_request.h:32` `BubRequest` is geometric reconstruction, not a control-plane registry locator. Old factor ladder `12×6×8×6×6` is a doc concept, not selector code.

Next actions:
1. **WP0:** D1–D3 remain proposed defaults only; do not freeze a production ABI until owner/tech-lead decision.
2. **WP3/WP4 real slice:** make a CPU file-backed resolver against the synthetic store, then point the independent oracle at a small real `.tesspack`; measure control bytes vs payload bytes and resolve latency (AC8). GPU/memory-view proof is separate G2 work.
3. **WP6 Engine1:** spec+fixture for coarse ring count, dual-line normal/peak-taming pass, peak flags/attenuation, setting record; enforce standalone decode and `S1 <= 1.20× raw`. WP7 timeline follows.
4. **WP9/WP5:** dispatcher policy and production wiring only after resolver/benchmarks and G2+E3; do not wire the experimental contract into bridge/server yet.
5. Untracked side probe `experiments/gear-walk-2026-12-31/` has a measured negative naive-residual result (64 values: tooth table 231 B vs raw 64 B; best 16-value chunks 68 B vs 64 B; 65536 values 71,948 B vs 65,536 B). It has no README; either record it as prior art or fold it into Engine2 timeline research.

Gotchas:
- Taskboard `127.0.0.1:8390` was down; offline `tools/handoff.py` claim was used and released after the slice.
- PowerShell `*>` can write UTF-16 receipts; current receipts were regenerated with UTF-8 text.
- `docs/SHORTREF-*.md` say draft/awaiting approval; WP1/WP2 used the design doc's permission to draft proposed defaults inside `experiments/` only.
- No commit was made; user has not said commit/push for this slice.

## Session 2026-12-30 (LCC trace · L-Block snap/AD · triangle-field spec)

**State in one line:** LCC index addressing upgraded + cross-representation trace measured;
L-Block snap walker proven at 2x2 only (depth2 recursion negative, missing port state);
AD seam alone proven to orient a block (8/8, depth1+2 descriptors); owner triangle/octa
rolling spec collected but not yet implemented. Record: `docs/LBLOCK-SNAP-2026-12-30.md`.

Done (commits, all pushed):
- `a0a55a1` LCC: `core/tess_lettercube.h` additive index API (`LCKey`, full inner 0..863),
  test_lettercube 21/21 (mutation-checked) into GEO_FAST; bf16↔Q trace corr
  0.99998/0.99981/0.99890, quant error per-type not per-pair, FT touch per tensor.
- `2ff9ca3` snap probe: 2x2 one-hot self-location + mirror/rot tag direction decode,
  quadtree blind decode to 8x8, 0 collisions.
- `76df671` stateless walker: exactly 2/64 rules Hamiltonian at 2x2
  ((1,1,2) CW = drawing order); 0/64 at depth2 in both rule families (honest negative).
- `93eae86` AD probe: exactly one missing seam per block; (offset, axis, entry->exit)
  descriptor bijects over 8 orientations at depth1 and depth2; rule decoder recovers (mirror,rot).
- `9766358` session record doc; `cde1c1d` gitignore lcc-wire models (~2.9GB);
  `008e340` prior-art gate + claims (rules/AGENTS/handoff.py, other workstream, verified by use).

Owner spec collected (NOT yet tested/implemented): triangle field = octa core + tetra
faces, rolling walk, 0 = face contacting octa (orientation, not step count); walking
states exactly two 1s (110/101/011), 111/000 reserved front-back/top-bottom axis markers,
gear addition (210/102) an open question; field skeleton = 3 octahedra, xyz squares,
8x3=24 per axis, numbers 3/4 usable everywhere; two worlds +/- must balance (x2=48,
nothing vanishes — moved, not deleted); **no zero** — 0 must gain offset/delta or
infinite loop (already `.agents/rules.md:66`); 0..1 reserved (memory #7808; source file
on I: not verifiable from this box) for micro/nano scale + int/decimal slice split.
Peano record (square) differs: 4-point U-turn motif cutting Hilbert every 3 points
(`core/isometric_map.h:114`); owner triangle rolling is a separate variant.
Scope guards: AD two-gear system is 2D-plane only, from >4x4 fields (2x2/4x4 are
hand-defined base cases [owner]); Hilbert 3D is a separate branch, not mixable.

Next actions:
1. Port-typed depth2 walk: feed coarse-AD descriptor as quadrant entry state into
   `experiments/lblock-snap-2026-12-30/snap_walk.py` recursion; retest 4x4/8x8.
2. Triangle rolling probe (experiments/ first, wiring gate): two-1s states +
   111/000 axis markers; test gear-addition hypothesis before any core promotion.
3. Runtime activation tap only if a divergence hunt needs it (weights registry
   localizes suspects; it cannot give per-token causality).

Gotchas:
- `experiments/lcc-wire-2026-12-30/safetensors_diff.py` has an UNCOMMITTED pure-python
  numpy-fallback edit (not this session's): syntax OK but `to_f32` still calls numpy
  directly — fallback unverified, do not commit as-is.
- Untracked scratch from other sessions (`.agents/ts.py`, `probes/`, bench results,
  `.agents/skills/`) left untouched per history rule.

## Session 2026-12-12 (beam reverse · sparse codec · structure talks)

**State in one line:** beam multi-view reverse work closed as a sparse codec (not a dense
compressor); a long structure session produced verified arithmetic links; the next piece of
work is the **Fourier/epicycle embedding mural**.

Done (commits on this branch):
- **Beam reverse** (`experiments/beam-revival-2026-09-30/projection_ambiguity.py`,
  `beam_reverse_probe.py`, `beam_views_probe.py`, `beam_view_scaling.py`, `beam_roundtrip.py`,
  `kv_frames_probe.py`; handoff `docs/HANDOFF-BEAM-REVERSE-2026-12-12.md`):
  3 projections are ambiguous by parity (A={000,011,101,110} and B={111,100,010,001} project
  identically); real Q8_0 weights restore only 1.2% exactly with 3 views (random data 1.1%);
  the 4th diagonal view lifts it to 15.6% and cuts ghost cells 58%; 36 cubes give only **9
  distinct views** (72.8% exact, ghosts 0.03); 14 views reach 96.8%; a full roundtrip codec is
  lossless (0 mismatches) but 1.85x on dense weights -> it is a **sparse** codec: 5.7x at 0.5%,
  4x at 1%, 2.3x at 10%, break-even ~28-30% density; spatial structure adds nothing. Temporal KV
  zero-pattern does not lock across tokens (Jaccard 0.003) -> append-only, not frame similarity.
- **Succinct probe** (`experiments/succinct-field-2026-12-12/`, `docs/SUCCINCT-FIELD-2026-12-12.md`):
  Elias-Fano over stride-37 slot sets is lossless and 76x under a bitmap at 0.1%, 0 bits for
  full-capo holes; bitmap wins above ~12%.
- **Most-perfect 144**: parked (`docs/HANDOFF-MP144-2026-12-12.md`); the n=4 example passes
  most-perfect but fails point-reflection antipodal sums -> the two properties are independent.
- **Structure talks** (verified arithmetic, no new code): 162-128=34=2x17, 162-144=18,
  144-128=16 (x2=32 -> the 8:9 dual-lane ratio); cell 144 = 4x4 x 3x3 = 2^4 x 3^2 and
  20736 = 2^8 x 3^4 (the reason a base-3 tower carries the digital-sum-9 invariant that base 2
  cannot); 1..11 paired k<->12-k (with 0/12 and the fixed point 6) sums to 24 = a mod-13
  involution, 13 levels -> 625 = 5^4 cells; 2D->4D tesseract reshape: hexagram+6 rhombus
  subdivided = 24 triangles, two sets = 48 = the 24 square faces triangulated, with the 3D
  frame LOCKED as index (2-faces are the level 2D and 4D share; the rotate view is the frustum
  2x2 > 4x4 > 16x16 = exponents 2,4,8, i.e. 256 = 16x16 is the grid config that needs no twin);
  Fan24 = CRT (24 = 8x3); the pent spiral lives on a sphere, where 5-fold is allowed.
- **Sankaku + pyramid** (`docs/SANKAKU-PYRAMID-2026-12-12.md`, `experiments/sankaku-2026-12-11/puzzle/`
  + `experiments/pyramid-path-2026-12-12/`): the 27^3 vs 144^2 clue gap is the S support,
  not the dimension (H(S) = 12.98 / 13.01 / 15.89 / 16.70 for 144^2 / 12^4 / 20^4 / 27^3; in
  2D S = cross^2 is a perfect square 100% of the time, which caps the support at n^2). A
  labelled clue beats an unlabelled one by log2(multiplicity) (E[m] 586 -> 41,735 from 6^2
  to 8^3), and at k=5 three labelled clues solve the puzzle exactly. Pyramid Path 1-27
  solver: one monotone solution, but the transcription from the image fails its own
  14-times-each checksum, so it is reported as contingent. Two-lane (meet in the middle)
  costs 6.6M nodes vs 2.24M one-way, because the bottom has 27 entry points and the top has 1.
- **DWGLS launcher** (`tools/dwgls_launcher.py` + `dwgls_launcher.html`): the owner's own
  `I:/FGLS_new/fgls_launcher.py` pattern (one HTML page + a stdlib control plane) pointed at
  `tesspack_server.exe` instead of llama-server. End to end verified: 18 packs scanned,
  qwen2.5-0.5b pack on :8080 (ngl=0, ctx=2048), chat proxy answered (7 prompt tok, 24 gen,
  prompt eval 9536 ms, gen 2496 ms), stop closed the port. This is the first UI that is
  actually wired to the engine.
- **bottom-up x hyper_jump** (owner direction 2026-12-12): the way back needs no reverse index at
  all - `hj3_jump` is a 6-cycle (24 orbits) and `hj4_jump` a 4-cycle (36 orbits), so the inverse of
  one step is just 5 (resp. 3) more applications of the same jump. Verified in
  `tests/test_hyper_jump.c` (50/0). Consequence: `geo_bub` is NOT needed for the return path; it is
  only needed if the KV zone ever asks "what is resident under this branch".

Next actions:
1. **NEXT (return point): Fourier/epicycle embedding mural** - draw embeddings as epicycle
   chains (DFT radii + phases) into a magic-context-style mural PNG. See the note
   "Embedding mural via Fourier/epicycle descriptors" and `docs/SPECTRAL-SIGNATURE-2026-12-11`.
   Magnitude is an observer only (it did not beat random projections for routing), so the
   mural is a display/observability layer, not a routing gain.
2. Beam sparse codec: wire only where density is low (KV sparse frames, slot sets); never on
   dense weights.
3. Elias-Fano: use for sparse slot sets below ~12% density; bitmap above.
4. **Engine as one artifact (parked by owner 2026-12-12, do after the mural)**: the launcher
   exists (`tools/dwgls_launcher.py`), next is embedding the `.tesspack` at the end of the exe
   (magic + `TPAK_OFF64` already support finding it) and folding the other verbs (`query`, `pack`)
   into the same binary - the llamafile shape.
5. All local commits are pushed as of 2026-12-12 (afa28c8/b4c236c and this session's).

Gotchas:
- `experiments/ann-vs-spanning-2026-12-10/build/` + `data/` are git-ignored (74 MB, regenerable);
  only FINDINGS.md + scripts are committed.
- Another workstream has uncommitted edits in `.agents/rules.md`, `AGENTS.md`,
  `tools/handoff.py` (claims feature) - do not stage them as yours.
- PowerShell here: `head` is not a command; use `Select-Object -First N`.

## Session 2026-12-11 (Colab T4 · delegated experiments · wiring)

**State in one line:** the REPO line is drained by measurement (REPO-1 no-op, REPO-2 superseded,
REPO-3 done, REPO-4 parked); the Linux/Colab drift is fixed and pushed; three delegated probes
landed with receipts.

Done (all pushed, HEAD f3c7ed1):
- **Colab T4 full suite** (`docs/COLAB-RUN-2026-12-11.md`): TIER1 169/173 + TIER2 4/4. The 4 fails
  were: saturn_ring (only missing CUDA flags - passes on T4 with `-I/usr/local/cuda/include
  -L/usr/local/cuda/lib64 -lcudart`), concurrent_mdim (needs `fieldA.bin`, its writers are
  Windows-only), pair_table + window_ladder (fixes existed but were **uncommitted**). After the
  push, a Colab re-check gave pair_table 20/20 and window_ladder 38/38.
- **Linux portability** committed (`2932634` 4 files, `ed08cea` tesspack_assemble POSIX stubs).
- **REPO-1 windowed residency = measured no-op** (`docs/REPO1-RESIDENCY-2026-12-11.md`): qwen2.5-0.5b pack, peak WS 106 MB, private 35 MB over a 64-token gen. Do NOT implement
  `TESS_WinMap` in tesspack_server for this lever; reopen only on a GPU/committed path receipt.
- **REPO audit** (`docs/REPO-LINE-AUDIT-2026-12-11.md`): REPO-2 superseded by the demand-fill path,
  REPO-3 already consumed by `tools/moe_expert_route.c:430`, REPO-4 parked (#8250).
- **beam** (`c2ef667`): `test_beam_addressing` + `test_deterministic` added to GEO_FAST (was 0 in any
  group); `tesspack_verify_pure_c` header checks hardened. GEO_FAST now 72/0.
- **Experiments** (each with a doc): spectral magnitude signature (exact shift invariant
  256/256 phase recovery, but no routing gain: 0.879 vs random-proj 0.887 / prefix 0.924) ·
  Matryoshka gear (256-d shortlist B=100 reaches the 768-d ceiling at 35.3% MA) ·
  KV light-first (132 B token log rebuilds a 357 KB base bit-exact) · checkpoint ladder
  (2,207x-3,067x, bit-exact at 10/30/120/360/1440) · anchor gear (routing MA saved but recall at
  equal budget drops - a gear must not make a hard partition) · climate slide as phase
  (magnitude invariant <=1.1e-12, phase 144/144, but synthetic records only).
- **Primitive alphabet** (`docs/PRIMITIVE-ALPHABET-2026-12-11.md`, copy in `I:\keep\intel\`):
  P1-P11 with invariants + receipts, preserving vs breaking composition rules.

Next actions:
1. **WIRE-A `geo_bub`** - parked for a KV-zone use (owner 2026-12-11); no honest serve consumer (card rev 3).
   Update 2026-12-12: the old blocker (internal node with all 4 children cannot be represented) is
   gone - `BUB_POPS_FULL` (0x1E) makes popcount 4 valid and a non-one-hot nibble stays decodable.
   What is still missing is only a consumer that needs the ancestor path (the KV-zone return path).
2. **saturn_ring in the suite** - needs CUDA include/lib in the group flags on Linux (Makefile is shared; today the override works).
3. **concurrent_mdim** - FIXED 2026-12-12: the test now builds its own minimal GGUF field (`make_fixture` in `tests/test_concurrent_mdim_read.c`, 8 tensors + `kis.layout.body_off/fpos`) when `build/fieldA.bin` is absent, so it runs on any platform and the 1.87 GB `build/field*.bin` are no longer needed (they were deleted).
4. **MoE selective scatter** - decide: streaming-only (commit charge + cold IO, #6353) or a custom MoE op for resident RSS.
5. **BAKE-2** - still BLOCKED on owner order-1.
6. Optional policy: adopt light-first at fine ring checkpoints (ladder probe proves it).

Gotchas:
- `make` is not on the pwsh PATH: use `C:\msys64\usr\bin\make.exe`.
- The Linux group runner hides compile errors (`2>/dev/null || true`); a 0/N run means "did not compile", not "all failed".
- `llama-build` from Drive has no public headers and its binaries are `-march=native` -> Illegal instruction on Colab.
- Colab MCP sessions are not persistent; a closed notebook session is gone.

## Session 2026-12-08..10 (spanning field + geometry records) - do not redo
- **molab Linux run** (`docs/MOLAB-LINUX-TEST-2026-12-08.md`): full suite on the RTX PRO 6000 box - 210 pass / 4 fail (all box limitations) · userfaultfd lazy fill landed for POSIX (`core/breathe_commit.h`, verified 5/0 on WSL2 kernel 6.18, eager fallback in the gVisor sandbox) · GPU llama stack built and benched (7B dense, 30B-A3B MoE 271 t/s tg).
- **Ring checkpoint ladder** (`docs/RING-CHECKPOINT-LADDER-2026-12-08.md`): the 10 < 30 < 120 < 360 < 1440 repeater over the 1440 frame ring (x3,x4,x3,x4), all 1440 ordinals checked; the time identity 86400 x 24 = 1440^2 = 20736 x 100 recorded. Implementation still open (decisions 1-4 in the doc).
- **UST-flip** (`docs/UST-FLIP-2026-12-08.md`): Wilson is uniform at the noise floor, Kruskal deviates ~6x; tau(8x8) = 126231322912498539682594816 (two independent implementations agree).
- **Spanning field** (`docs/SPANNING-FIELD-2026-12-10.md`, `experiments/spanning-field-2026-12-10/`): onion (BFS) tree wins both metrics (box26 54.3 steps / 1.88x); bonds are the strongest lever (256 bonds -> 46.2 steps); locked routes survive churn and keys can only break, never misdirect; checkpoints and flip-WAL replay bit-identically; DFS order is the only good bake order (4.8 lines vs 52.0 BFS); real tensor roundtrip identical for every order. Delegated probes: `experiments/recall-2026-12-10/`, `experiments/checkpoint-2026-12-10/`.
- **Geomatrix scale** (`docs/GEOMATRIX-SCALE-2026-12-10.md`): the 12^4 ladder is subdivision, not shrink/expand; 162 = icosphere F4 vertex count (128 cells per vertex); hexagonal cylinder 3456 x 3 = antipodal half; dodecahedron 12 x 1728, 3456 x 6; L3 field 1440^2 noted with its caveat (1620 is the zero-fill, V(8) = 642).
- **Xray/hourglass recheck** (`docs/XRAY-HOURGLASS-RECHECK-2026-12-10.md`): entropy_xray is an ordinal hash (retirement correct); hourglass fold GATE 1 FAIL again on real weights; stride codec PASS; the notebook's void-ledger model independently compiled 20/0 and 31/0; parking asymmetry measured; 0 is a value (keeping zeros inverts, dropping them loses).
- **Second time** (`docs/SECOND-TIME-2026-12-10.md`, `experiments/second-time-2026-12-10/`): the fibo_spine barrier mechanism holds (18/0), but the effective bridge period is 11 calls not 12, and `PIPE_FLAG_BRIDGED` is never cleared in global mode.
- **OpenBot field_pack** (`I:\OpenBot\Data\Shared\experiment\container-pack\`): the pasted `field_pack.py` was completed and run (reader replays the tree from the manifest, locked routes survive, END is the address); `HANDOFF-FIELD.md` written there with its own next steps.

- **molab run 2026-12-10** (`docs/MOLAB-RUN-2026-12-10.md`): full suite on the Linux RTX PRO 6000 sandbox after 4 portability fixes (`core/infra/dramtile_store.h` sys/stat.h · `tests/test_pair_table.c` __rdtsc · `tests/test_window_ladder.c` uint64_t · `core/kv_cold_base.h` hold/resume behind `LLAMA_H`) - first run **170/177** (7 box-limited), then with two real GGUFs fetched from HF and symlinked at a literal `I:/model/` **175 pass / 2 fail**; the 2 left are `test_saturn_ring` (no CUDA toolkit) and `test_concurrent_mdim_read` (needs a `build/fieldA.bin` baked by the llama-linked serve tool). On Linux the Makefile needs `CFLAGS`/`LDFLAGS` overrides (`-no-pie` and `-lws2_32` are Windows-only) or the group runner hides the compile error and reports every test as RUN FAIL. Spanning-semantic probe receipts are identical across MinGW gcc 8.1 and Linux gcc 14.2 (tree hash `2804894daba652ed`).

- **ANN vs spanning field on SciFact (fresh nomic embeddings)** (`experiments/ann-vs-spanning-2026-12-10/FINDINGS.md`): 5183 docs, 300 qrels queries, 768-d, one vector set for every method; the exact ceiling is identical in two independent implementations (.7933 recall@10). Flat anchor pruning beats the spanning tree at matched bucket counts up to b=16; tree best-first edges ahead only at large b (K=64 b=32: .7936 vs .7836 · K=8 b=4: .7786 vs .7686). The live ANN at its defaults scores .4797 at 62.5% budget vs flat .7686 at 52.1% scan - a CONFIG observation (auto K=8, default walk pruning, row-based budget), not a verdict; a tuned ANN run is the next step. ANN repo state: `I:\tools` (git, branch main, HEAD 1429db3, dirty tree), live binary `I:\tools\ann\build\ann_search.exe` sha 214F0FB085FA (2026-12-05 04:41) = `ann_search_next3.exe`, `ann_search_batch.exe` absent so ann_keepalive falls back to it.

### Next actions added 2026-12-10
0. **Spanning field, semantic side - probe DONE 2026-12-10** (`docs/SPANNING-SEMANTIC-2026-12-10.md`, `experiments/spanning-semantic-2026-12-10/`): real anchor table `I:\tools\ann\data\memcore\kv_anchors.bin` (K=64, dim=768, ntr=65699, checksum-verified); step-cost model decided (hop = one O(dim) bucket lookup -> `steps` operative, `stretch` diagnostic); onion tree wins (2.88 steps kNN6, 1.97 complete, vs 6.61 Kruskal); bucket-id ring order is 7.5x worse (numeric order is not similarity); 64 locked routes: 0 stale / 0 misdirected vs 10/64 stale unlocked; totem registry: all 32 retired keys went stale but re-route from the registry gave the correct END 32/32; bonds 8.87 -> 4.06 steps; lock saturation 42.9% -> 90.5% (8 -> 64 routes) cuts churn 404 -> 88 flips; replay hash identical. Remaining from item 2: wire recall end-to-end with a real state card + KV base (next form 1 in the doc). **Update 2026-12-10 (second slice): the file-level chain is wired and green** - LIXEntry card (CRC-32) -> totem route (22 valid / 10 stale, 10/10 re-routed) -> KVCB base + KVD suffix -> live state byte-exact 32/32; tampered base byte and tampered suffix token are both refused (KVCB/KVD carry no payload checksum). Also measured: edge locks must be refcounted (plain set: 1/32 keys replay after retiring half; refcount: 22/32). Remaining: the live llama `kvcb_hold`/`kvcb_resume` resume and a labelled query->answer set.
1. **fibo_spine convention decision**: re-enter at 0 or 1, and clear `PIPE_FLAG_BRIDGED` on wrap (`docs/SECOND-TIME-2026-12-10.md`). Changes `tests/test_fibo_checkpoint.c:91-92`.
2. **Spanning field, semantic side**: tree over the semantic bucket graph (anchor centroids as nodes) needs a real anchor file; tombstone registry to retire locks; decide the step-cost model (O(1) hop vs distance) before re-ranking families; wire recall end-to-end with a real state card + KV base.
3. **Ring ladder implementation**: decisions 1-4 in `docs/RING-CHECKPOINT-LADDER-2026-12-08.md`.

## State in one line
**Integration phase (2026-12-07)**: หยุดเพิ่ม geometry ใหม่ — เช็ค/ต่อของที่พิสูจน์แล้วให้มี consumer ก่อน. วัดได้: `core/` 251 headers → serve-reachable 82 · non-test-not-serve 91 · ไม่มี consumer 78. กฎใหม่ "WIRING GATE" มีผลทั้ง `I:\DWGLS-native-fs` และ `I:\tools` (`.agents/rules.md` §Wiring gate · `I:\tools\AGENTS.md` §0 · memory #8555).

## REPO-1 slice (2026-12-07, commit 2568aaf) — do not redo
- `tools/tesspack_server.c`: packed tensor → **demand-filled region** (`breathe_reserve_fill`) + pinned capo index cube (`TessMultiCubeView`); page fault de-scatters only that page from the pack. No whole-tensor unfold. ONION / source-GGUF / zero paths unchanged.
- `core/breathe_commit.h`: Windows = pagefile section mapped twice (main `PAGE_NOACCESS` until filled through the writable alias, then protection flips; same-page faults spin on per-page state). `breathe_decommit` = discard + re-hide (refill on next touch). POSIX stays eager.
- Receipts: `make demand-tensor` → `test_demand_tensor` 9/9 on `qwen2.5-0.5b` pack (0 pages at reserve · 1 MiB read exposes ~1 MiB · full read == resolver oracle · decommit/refill byte-exact · 8 concurrent readers 0 bad). Mutation check: fill disabled → 3 FAIL. `make test-smoke` 16/0.
- Server A/B (same prompt, same 16 tokens as baseline): assemble 6822 → 18 ms · RSS after load 1429 → 76 MB · steady commit 835 → 198 MB · working set 1440 → 1669 MB.
- Still open (independent): llama Q4_K repack penalty (S3) · GPU user-buffer abort (S4) · windowed pack residency to cut the steady-state working set.

## Residency + ring slice (2026-12-07, commits a6dc612 · 4dad850) — do not redo
- `test_ring_compat` (E0): stride-37 full cycle on 1440/1152/2304/1728/720/576/3456; all split 12 faces + 3 rails; 1440 and 720 do NOT tile the 20736 capo (remainder 576), 1152 x18 / 2304 x9 / 1728 x12 / 576 x36 / 3456 x6 do. GEO_FAST 70/0.
- `test_serve_window` (E1): window context (pinned capo index cube + phase offset k) over `breathe_reserve_fill`; oracle independent (synthetic field from F(logical), capo bytes built with inverse stride 16813). Proves k=0, k=one capo, interleaved contexts, invert bounds, slide refused while live, past-the-end loud error. 10/0; mutation (+1 logical) → 4 red.
- `breathe_decommit` now batches one discard + one `VirtualProtect` per region (per-page calls flushed the TLB ~190k times → multi-minute hang on a 763 MB decommit).
- `TESS_IDLE_DECOMMIT` + `TESS_IDLE_TRIM` in the server: after a response, decommit the demand regions, then `EmptyWorkingSet`. Measured on qwen2.5-0.5b (pack on SSD): idle WS 1677 → 1176 MB (decommit) → **1 MB** (trim); next request returns the same 16 tokens, prompt eval 1230 vs 1162 ms. On HDD/cold cache the refault is the cost. `TESS_PACK_DISCARD` had no effect on Windows read-only views (kept for POSIX `madvise`).
- Blocked/next: a capo-phase offset in serve needs a defined multi-model pack layout (index capo ids per model) — owner decision. E4/E5 (fibo prefetch, rail gate) need a measured decision problem before wiring.

## Later on 2026-12-07 (2c22e46 · 564ac2e · 64083a2)
- `docs/HEX48-2026-09-28.md` (`2c22e46`): ปิดช่อง experiments index · verdict ของ `claim_check.py` (hexagon fan → เพดาน 32) แยกจาก 48 อีกสองแบบที่ owner จำได้ (12 จุด × 4 levels · 3 towers × 4×4)
- **BAKE-1** (`564ac2e`): `tools/bake_rdh_scan.c` + `make bake-rdh-scan` · qwen3-0.6b + qwen2.5-0.5b: remainder 0 ทุก tensor (no gap/overlap), coverage 22.9% / 21.7% → RDH เป็น signature ไม่ใช่ unique index · D2 evidence: cell size หารลงเสมอ, 48/144 ไม่ลง, 256 ลงเฉพาะโมเดลนี้
- **bub** (`64083a2`): pop set เป็น parameter (`0x0E` default = เดิม, `0x1E` = full) หลัง owner อนุญาต 2026-12-07 · `test_bub` 31/0 · WIRE-A gate 3 ยังเปิด (ไม่มี serve consumer ที่ซื่อสัตย์) · sidecar/LoRA: `llama_adapter_lora_init` + `llama_set_adapters_lora` มีจริงทั้งใน `llama.h` และ export ของ `build/llama_zc2/llama.dll`
- **LoRA sidecar** (`63ddbe4`): `tesspack_server` รับ `TESS_LORA` / `TESS_LORA_SCALE` / `TESS_LOGIT_HASH` · adapter `colab-pack/verify_lora.gguf` บน qwen2.5-0.5b pack: prompt-logits hash เปลี่ยนที่ scale 1 (`cfa4db89…` → `e48b90fe…`), token เปลี่ยนที่ scale 4 · base weights และ pack bytes ไม่ถูกแตะ · ข้อควรระวัง: `llama_set_adapters_lora` assert ถ้า `scales == NULL` (`llama-context.cpp:3849`)
- **Records** (`a381c0e`): `docs/SV-EMBED-2026-12-02.md` ปิดช่องสุดท้ายของ experiments index · `docs/MOLAB-GPU-CHECKLIST-2026-12-07.md` สำหรับทดสอบบน RTX PRO 96 GB
- **test-tess ปิดครบ** (`4f23a2d`): `scale_factor=0` ทำให้ `% 0` → SIGFPE (core bug ไม่ใช่แค่ test เก่า) แก้เป็นถือ 0 = W=0 · group runner rebuild เมื่อ `core/*.h` ใหม่กว่าก็ binary → `make test-tess` **32/0** (เดิม 30/2 ที่ถูกเรียกว่า "ของเดิม")
- **molab Linux run** (`docs/MOLAB-LINUX-TEST-2026-12-08.md`): รันทั้ง suite บน RTX PRO 6000 96GB box ผ่าน marimo kernel — **210 pass / 4 fail** โดย 4 ที่เหลือเป็นข้อจำกัดของกล่อง (ไม่มีไฟล์โมเดล, ไม่มี llama headers) · แก้ portability 8 จุดระหว่างทาง (`8f64602`, `223122f`, `1111425`, `b7187c7`) · GPU llama stack ทำงาน (llama-bench CUDA, sm_120)

## Wiring phase (2026-12-07) — อ่านอันนี้ก่อน
- Sheet หลัก: `docs/WIRING-CHECKLIST-2026-12-07.md` · handoff เต็ม: `docs/HANDOFF-2026-12-07-wiring.md`
- บอร์ด: `task-t2f01ba0c` WIRE-0 (pinned, = ตัว gate) · `task-tf35979ef` WIRE-A (bottom-up container, core แล้ว เหลือ consumer) · `task-t30e131ed` WIRE-B (islands → product include) · `task-tf36e218b` BAKE-2 (rev 3, ยัง BLOCKED รอ owner)
- Commit วันนี้: `70b0823` octa frame + `tess_resolver` O(1) inverse · `ef9d8f3` L-block 3D · `b534f52` Moore closed-loop · `931cdac` bottom-up container เข้า core + checklist
- Receipts: `test_octa_frame` 284/0 · `test_lblock3d` 450/0 · `test_moore` 720/0 · `test_bub` 20/0 · geo-fast 68/0 · geo 71/0 · walk 17/0 · tess 30/**2 (ของเดิม)**

## State ปิดท้ายรอบก่อน (2026-12-02, ยังจริง)
Saturn-Assist (spare-GPU VRAM as DRAM extension) now has a working sync path: handshake + range patch + regenerate on the receiver, verified GPU0->GPU1 in-process and as two processes over TCP loopback. Geometric Arrow (2026-11-29) is unchanged and parked; ANN items below still stand.

## Tensor proof (2026-12-06) — doc hardening, receipts: docs/TENSOR-PROOF-2026-12-06.md
- CONFIRMED (tensor side): focus read 1:1 lossless (token_embd.weight 4,254,208 Q8_0 blocks byte-identical vs GGUF); read moves no bytes (pack sha256 unchanged); pass-through (cell 34 B = raw Q8_0 block; pack/source 1.13x); lock-free correctness 1/2/4/8 readers; Haunt model (test_haunt_swap 81/81 — 1 active shadow, peak ws 0.93 MB for K=8, swap O(1), view read == fread oracle).
- QUALIFIED/FALSIFIED: "N pointers = Nx throughput" is CACHE-GATED (2-core G4400, L3 3 MB): set > cache = flat ~13-14 GB/s any T; set <= cache = 30-55 GB/s. Haunt reframes it — shadows are not concurrent readers. "no cache / no eviction" FALSIFIED (window views 0.8 MB vs whole-file mmap 256.3 MB; next window 0/173 pages after unmap).
- Mutation check done (core +1 shift -> red, reverted). P6 reshape = view switch on the real pack (test_reshape_pack 11/11: 5 views bijective, read==direct, seq 1.6-2.0x faster than strided; --break detected). Tools: tools/tensor_multireader_bench.c, tests/test_haunt_swap.c, tests/test_reshape_pack.c (make tensor-multireader / haunt-swap / reshape-pack); rebuilt build/tess_window_bench_proof.exe, build/test_cube_wire_proof.exe. No commit made.

## Last stretch (2026-12-02) — done, committed locally
- f3fe19a core/satree_remote.h + tests/test_satree_remote.c + experiments/regen-determinism-2026-12-02/
- 5137db8 core/saturn_regen.cuh (kernel: regenerate ranges into VRAM slots) + bench/saturn_regen_bench.*; C++-safe casts in saturn_assist.h; SR_HD macro in satree_remote.h
- 500db7f bench/gpu_p2p_bench.* (route check)
- 40047fd bench/saturn_sync_e2e.* (GPU0->GPU1, one process)
- 13acd10 bench/saturn_sync_proc.* (sender/receiver as two processes over TCP)
- Doc of record: docs/SATURN-ASSIST.md (sections 6b, new file rows, roadmap item 3 marked done in-process)

## Measured facts (single runs on this box; do not re-measure blindly)
- Determinism (regen-determinism-2026-12-02/FINDINGS.md): integer generator (splitmix64) is bit-identical on CPU, GPU0, GPU1, any block size/flags. Float sinf/expf/powf differ CPU vs GPU always; float +,* match CPU only with --fmad=false. Probe hash for seed 0x5A7B4E2304 over 2304 cells = dc9af84513bbb57a. Untested: different GPU architectures / drivers / machines.
- Regenerate vs copy into VRAM (bench/saturn_regen_result.txt): copy tops out ~750 MB/s (PCIe x1); regen ~100 GB/s (VRAM-write bound), floor ~25-45 us/call. Only a few 256 B cells tie or lose.
- P2P: cudaDeviceCanAccessPeer = 0 both ways; cudaMemcpyPeer 0->1 is staged via host (~690-730 MB/s large, ~380 MB/s at 1 MB). Both cards report gen3 x1. VRAM->VRAM is no faster than host->VRAM.
- Sender/receiver, 2 processes over TCP loopback (bench/saturn_sync_proc_result.txt): PATCH round trip 0.19-0.23 ms (4 KB cells), 0.23-1.3 ms (64 KB), 0.31-12.3 ms (1 MB), wire 124-4044 B; RAW baseline 0.8 ms-1.2 s for the same cells. Full-table per-cell hash compare: 0 bad everywhere; wrong seed on receiver is detected (in-process e2e). Loopback flatters RAW.

## Design rules that fell out
- Regenerate only data that is a pure function of (seed, addr): integer generator only. Embeddings are NOT such data: keep resident/copied (roadmap 1-2).
- Cell size is part of the content: SETUP message makes the receiver reject mismatched cell_bytes.
- Shapes are local; only N (and W, probe) are exchanged. Ranges are plain linear addresses.
- sa_slot_read/write move ONE slot (return SA_ERR_ARG on multi-slot ranges) — always check the return value; use cudaMemcpy on d_base+start*slot_sz for a range.

## Next action (do this first)

**สายงานหลัก (repo serve/wiring):**
1. **REPO-1** `task-tc151486c` (rev 4) — frame-granular handoff landed in 2568aaf (see the slice section above). Remaining acceptance: CPU tps within 5% of llama-cli needs llama's Q4_K repack layout (S3) or the file loader; GPU ngl99 blocked on user-buffer placement (S4). Next lever: windowed pack residency to cut the 1669 MB steady working set.
2. **WIRE-A consumer** `task-tf35979ef` — `core/geo_bub.h` ยังไม่มีคนเรียก (ปิด gate 3)
3. **REPO-2** dramtile → **REPO-3** `jet_select` (0 include) → **REPO-4** multi_view/breathing residency
4. **BAKE-1** `t3adb1bb8` (report-only, เริ่มได้) → **BAKE-2** `tf36e218b` **รอ owner**: ลำดับ order-1 (4 cells / 4 L orientations) ของ recursive-Hilbert/Moore-through-centroids จากรูป

**ค้างจาก 2026-12-02 (Saturn สายเดิม, ยังไม่ทำ):**
5. Cross-machine run: `build\saturn_sync_proc.exe rx <dev> <port> <cell>` เครื่องหนึ่ง, `tx <dev> <port> <cell> <host>` อีกเครื่อง (ได้คำตอบ cross-architecture determinism ด้วย)
6. Roadmap 4: auto sync policy (timer / dirty threshold) + fail loud on `faulted`, รายงาน dropped carry data บน `sa_recover`
7. ยังไม่ต่อ: transport reconnect/failure, concurrent traffic, vecstore (roadmap 1), GPU top-k (roadmap 2) — พวกนี้คือ consumer จริงของ resident VRAM
8. ตัดสินกับ Win: push commit local? (branch มีของค้างของ tool อื่นด้วย — commit เฉพาะไฟล์ของตัวเอง)

## Working-tree notes
- Untracked, not mine/not committed: tools/Saturn_Assist/ (check before deleting; an older prototype tools/winfsp_vram.c also exists, see SATURN-ASSIST.md §7), experiments/regen-determinism-2026-12-02/det_*.lib/.exp (build leftovers, safe to delete).
- Build: nvcc needs vcvars64 of VS2022 BuildTools (cl.exe not on PATH); bench/*.bat do this. CUDA at I:\cuda_temp, gcc at C:\mingw64.

## ANN side — carried over from 2026-11-29, do NOT re-decide
- task-t29c9f48b (owner D1–D4): D1 centred address, D2 f16 index, D3 verify-then-dedupe DONE 63,982→54,064, D4 geometry-only. Centred routing = no gain; win is address length.
- task-t6e921e01: route BUDGET is the real knob (buckets inert). buckets=56/budget=48000/floor=0 → text 0.9899 tol 0.9941 @70.7ms.
- Tetrakis + bottom-up: FAILED ANN tests → parked (do not retry without new mechanism).
- Authoritative next-step card: task-t4d538012.
- Still open there: progressive widening instead of full-scan fallback; confirm whether a LABELED query→answer eval set exists before tuning anything.

## Geometric Arrow (2026-11-29) — unchanged
SoA coarse search 1.58x–1.90x under cache pressure; Breathing 43–98% RSS saved depending on budget; SoA does NOT speed up inference. Nothing pending; do not extend without a measured job. Report: docs/GEOMETRIC-ARROW-REPORT-2026-11-29.md

## Tools quick ref
- trail (was graft) = code navigation · ann = semantic search · taskboard = sticky notes (:8390/task) · chat-pool = cross-session inbox (needs register; immature)
- Full tool detail: .agents/opencode.md (OpenCode only)

## Gotchas
- Embedding sidecar: nomic-embed-text-v2-moe F16 on :18095, -c 2048 (metadata says 512, runtime is 2048)
- Switching embedding model = full corpus re-embed; never mix models in one index
- Board = sticky notes, no semantic dedup, and card body cannot be rewritten (only title/status/note/owner) — search before post
- DWGLS field is value-blind: it will not filter garbage; quality control is at ingest
- VRAM shared with a resident model must be budgeted: load the model first, then init the store (GPU0 already holds ~1 GB; GPU1 is the spare, VRAMFS_DEV=1)
## ses 2027-01-02 (molab + BIGGER model) — อ่านหัวไฟล์นี้ก่อนเมื่อเปิด ses ใหม่

**State:** epicycle probe เสร็จและวัดครบใน `experiments/shortref-2027-01-01/engine1/epicycle/` (ยัง uncommitted, ไม่มี production code); checklist ต่อเนื่องที่ ctx_note #50.

**Next (molab + โมเดลใหญ่):** ด่านแรกคือ port Q4_K/Q6_K dequant (โมเดลใหญ่ตระกูล Q4_K_M เปิดไม่ได้ตอนนี้) → full-model write-back arbiter ด้วย GPU producer → เลือก ring set ที่สเกลจริง → รวมเข้า engine.

**Gotchas:** K=64/L=8 aliasing · `6144 = 24×256` (memory #9850) · `swarm_seedlock` เป็น POC · llama-cli: `D:\llama\llama.cpp-b13532-src\build-msvc-cuda\bin\llama-cli.exe` (`-m -p -n --temp 0 -st -ngl 0`) · กฎ append ไม่ clobber งาน ses อื่น (ไฟล์นี้ใช้ร่วมหลาย ses — ไม่ลบของเดิม).

**Pairing:** marimo notebook `nb-qp4hwr7mdrpan7ca` บน https://sb-bc5883fee9e29773.sb.molab.run/ — ใช้ `uvx marimo@latest pair execute --notebook nb-qp4hwr7mdrpan7ca` โดยตั้ง `MARIMO_TOKEN` ใน env ของ shell (ไม่เก็บ token ในไฟล์นี้).

**Update 2027-01-02 (ทดลองตัดสินแล้ว — molab pairing ses):** port Q4_K/Q6_K dequant เสร็จและ verify เทียบ gguf-py oracle แบบ exact 0.0 บน real blocks (Ornith-1.5-35B-Q4_K_M + LFM2.5-8B-A1B-Q4_K_M, 2048 blocks/ชนิด/โมเดล) — ด่านแรกผ่าน; สคริปต์ `q4k_bigmodel_probe.py` / `q4k_decide2_probe.py` / `q4k_decide3_probe.py` และ ledgers `Q4K-BIGMODEL-LEDGER.md` / `Q4K-DECIDE2-LEDGER.md` / `Q4K-DECIDE3-LEDGER.md` (+ receipts) ใน `experiments/shortref-2027-01-01/engine1/epicycle/` (uncommitted, experiments only). ผลตัดสิน: uniform `{1..8}` ไม่ผ่าน (model ratio 1.227x Ornith / 1.234x LFM > เพดาน 1.20x); slide q2 ตก (corr ร่วงบาง tensor); ทางที่อยู่ EXPECT (<1.0x) ทั้งโมเดลคือแยกตามชนิด tensor — Q4_K ใช้ `123+slideq4` (30b/code, corr .85-.86) และ Q6_K ใช้ `12348+slideq4` (50b/code, x0.952 ต่อ tensor) => โมเดลรวม ~0.86x; ถ้า downstream ให้ MAE เป็นหลัก ทางเลือกคือ conjugate sets `123567` (36b, MAEn ~0.65-0.71) / `1235678` (42b, x1.167 ต่อ Q4_K tensor) — ยังไม่มี config ไหนชนะทั้ง corr และ MAE, ตัวตัดสินขั้นสุดท้ายคือ full-model write-back arbiter (CPU encode12348 ทั้ง Ornith ~10.1 ชม. บนเครื่องนี้ => ต้องใช้ GPU producer; dequant ทั้งโมเดลแค่ ~0.06 ชม.). molab notebook: ไม่มีไฟล์โมเดลอยู่จริง (path ใน cells เดิม stale); repo `unsloth/Qwen4-35B-A3B-GGUF` มี UD-Q4_K_M 2 shards บน HF (ยังไม่โหลด); dequant self-test cell `JOEe` บน notebook ผ่าน vs gguf-py (maxdiff 0.0 ทั้ง Q4_K/Q6_K). ไม่มี commit ในรอบนี้.

**Arbiter update 2027-01-02 (write-back dose ladder — ตัดสินแล้วว่า rendered-weights ใช้แทนน้ำหนักจริงไม่ได้ในงบ bits ที่ทดสอบ):** สคริปต์ `q4k_writeback_arbiter.py` / `q4k_splice_diag.py` / `q4k_dose2_diag.py` + ledgers `Q4K-WRITEBACK-ARBITER-LEDGER.md` / `Q4K-SPLICE-DIAG-LEDGER.md` / `Q4K-DOSE2-LEDGER.md` ใน epicycle/ (uncommitted). ผลบันได dose บน LFM2.5-8B-A1B-Q4_K_M (requantize เก็บ scales เดิม, packing error แค่ MAEnorm 0.088/0.091 — pipeline ไม่พัง): splice tensor เดียว (blk.0.ffn_gate) ทั้งสองแขน generate ยัง coherent ตอบถูก (คณิตได้ 421, prefix 66 ตัวอักษร) แต่ splice matrix ทุกก้อนใน blk.0 (5 tensors, 60.8M ค่า) พังทันทีทั้งสองแขน (generate ว่างออก EOS) และ slice 14 tensors (blk.0+1+blk.2-attn, 132M ค่า) พังเช่นกัน (A: ข้อความวนซ่างไร้สาระ, B: ว่าง) — render error ต่อ tensor (MAEnorm 0.57-0.66, corr .81-.85) ใหญ่เกินกว่าจะแทนน้ำหนักจริงแบบกระจุกตัวที่ layer ต้นๆ, การเลือก corr-vs-MAE config ไม่ใช่ปัจจัยตัดสิน. ทางที่เหลือ: Engine2 codes-as-storage (decode เป็น render/playback ซึ่ง lossless ในโดเมน codes อยู่แล้ว) หรือวิจัย residual side-stream เพื่อดัน fidelity ขึ้นมากก่อนค่อยกลับมาที่ write-back. โมเดล LFM ถูกโหลดลง molab แล้วที่ `/marimo/models/LFM2.5-8B-A1B-Q4_K_M.gguf` (cell `jpDv`, ขนาดตรงต้นฉบับ) พร้อมทำ GPU producer ต่อ. ไม่มี commit ในรอบนี้.

**Virtual-walk update 2027-01-02 (owner directive: GPU virtualize โลกน้ำหนัก + เดินด้วยรหัส 15 ตัว — ทดลองแล้ว):** สคริปต์ `virtual_walk_probe.py` + ledger `VIRTUALWALK-LEDGER.md` ใน epicycle/ (uncommitted). World = แถวของ LFM `blk.0.ffn_gate` (7168×2048, packed 8.26MB); ladder L0(15 dims)/L1(64)/L2(256) → shortlist 100 → rerank exact 2048: speedup จริง **3.9×/2.1×/1.5×** (exact 0.9ms/query เพราะ world เล็กอยู่ใน cache) และ recall@10 = **0.04/0.15/0.42** — 15 มิติสุ่มของแถวน้ำหนักไม่ใช่ fingerprint ที่ใช้ได้ ต่างจาก embedding ใน mockup ที่มิติคือพิกัดความหมายจริง; touched bytes ต่อ query = 224KB vs world 8.26MB (**0.027×**) คือตัวเลขที่สเกลไปโมเดลเต็ม (5.16GB) ได้. FIELD_Host ที่ลองสดรอบนี้ใช้ `llama-cli` ผิด entry (env `LZ_FIELDHOST` มีผลเฉพาะ `gguf_lazy_serve`) ผล 293 vs 251 t/s เป็น device route ทั้งคู่ — ทิ้งผลนั้น ใช้ receipt round193 เดิม (FIELD_Host ~57 vs device ~400 tok/s, ต้องทำแบบ focus-upload/evict เท่านั้น ห้าม stream ทั้ง field). สรุป: กลไก virtualize+walk ใช้ได้ แต่รหัส 15 ตัวต้องเป็นรหัสที่ออกแบบจากข้อมูลจริง (anchor centroid/projection แบบ DWGLS) ไม่ใช่ตัด 15 มิติแรกของน้ำหนัก; dense decode ยังต้อง resident ทั้งโมเดลใน VRAM. ไม่มี commit ในรอบนี้.

**Cube54 update 2027-01-02 (owner design: รหัส 54 ตัว = นอก 30 (หน้า15+หลัง15) + ใน 24 derived — ทดลองโครงจริงแล้ว):** สคริปต์ `virtual_walk_cube_probe.py` + ledger `VIRTUALWALK-CUBE-LEDGER.md` ใน epicycle/ (uncommitted). โครงผ่านเชิงกลไก: เช็กครบ 54 ได้ทุกฝั่ง (front/back active สลับกัน), inner 24 ตัว derived จากสูตร mirror ไม่ต้องเก็บ (inner_ok=1.00 ทุก target), exact-match collisions = 0 (fingerprint ไม่ซ้ำ). แต่ **รหัสจากมิติตรงๆ ของแถวน้ำหนักกรองไม่ได้**: recall@10 ของ shortlist-by-codecount = 0.01-0.03 ทั้งแบบ spread30 และ top-variance30 (สอดคล้อง probe รอบก่อนที่ใช้ cosine บน 15 มิติได้ 0.04) — ความคล้ายของแถวน้ำหนักกระจายทั่ว 2048 มิติ ไม่มี subset 15/30 มิติไหนรักษา neighborhood ไว้ (ต่างจาก embedding ที่มิติคือพิกัดความหมาย). สรุป: โครง cube 54 ใช้ได้ แต่ช่องรหัส (token หยาบ 6bit ของใหญ่3 / symbol ละเอียด 2bit ของเล็ก12) ต้องเติมด้วยรหัสที่ออกแบบจากข้อมูลจริง (anchor centroid/projection แบบ DWGLS) ไม่ใช่ค่ามิติดิบ. ไม่มี commit ในรอบนี้.

**Designed-code update 2027-01-02 (owner ถามว่า "รหัสที่ออกแบบจากข้อมูลจริง" ทำยังไง — ทดลองให้ดูแล้ว):** สคริปต์ `virtual_walk_designed_probe.py` + ledger `VIRTUALWALK-DESIGNED-LEDGER.md` ใน epicycle/ (uncommitted). โลกเดิม (LFM blk.0.ffn_gate 7168×2048) เดินด้วยรหัส 15/30 ตัวสี่ตระกูล: RAWDIM recall@10 = 0.06/0.07, RAND projection (ทิศสุ่ม ไม่เอาข้อมูล) = 0.07/0.12, **PCA (ทิศหลักจาก covariance ของข้อมูลเอง) = 0.43/0.64**, ANCH centroid-distance = 0.17/0.23 (39ms ไม่ประหยัด). สเปกตรัม PCA: top30 ถือพลังงานแค่ 16.1% แต่เพื่อนบ้านใกล้สุดตัดสินกันในทิศหลักเป็นหลัก — ทิศจากข้อมูลกู้ recall จาก 0.04 ขึ้น 0.64 ที่ 30 รหัส (control สุ่มได้แค่ 0.12 แยกชัดว่าตัวช่วยคือการออกแบบจากข้อมูล ไม่ใช่การฉาย); ยังต่ำกว่า embedding (~0.9) — คันต่อไปคือ PCA54/residual ไล่ชั้นถ้าจะดันสูงกว่านี้. ไม่มี commit ในรอบนี้.

**Color-depth update 2027-01-02 (owner: (52+12)x4=256 เพิ่มอีก 8 สีได้ 2048 — ทดลองแล้ว):** สคริปต์ `virtual_walk_color2048_probe.py` + ledger `VIRTUALWALK-COLOR2048-LEDGER.md` ใน epicycle/ (uncommitted). รหัส PCA ที่ 256 ระดับ (int8) recall@10 = 0.43 (15 รหัส) / 0.64 (30 รหัส) เทียบ float ceiling 0.44/0.66 — **เพิ่มเฉดเป็น 2048 ระดับ (11 บิต) ไม่ซื้ออะไรเลย (0.63)** ความละเอียดต่อรหัสไม่ใช่คอขวด สิ่งที่ซื้อ recall คือจำนวนทิศ: 15→30 รหัส 0.43→0.64; RAND30 คุมไว้ที่ 0.12 ทั้ง float และ 2048. สรุป: อย่าเพิ่มระดับต่อตัว ให้เพิ่มจำนวนรหัส (PC31..54 ตามโครง cube) แทน. ไม่มี commit ในรอบนี้.

**64x32 update 2027-01-02 (owner: เอา 4*8 ตรงๆ เป็น 64x32 — ทดลองแล้ว):** สคริปต์ `virtual_walk_64x32_probe.py` + ledger `VIRTUALWALK-64X32-LEDGER.md` ใน epicycle/ (uncommitted). 2048 แยกเป็นหยาบ64 (token) × ละเอียด32 (symbol4×shade8 รวมช่อง): cosine บนรหัส 2048 = **0.63** (เท่าเดิมเป๊ะ — factorization ไม่เปลี่ยน grid), ใช้เฉพาะส่วนหยาบ 64 ก็ได้ **0.61** (ช่องละเอียด 32 ซื้อเพิ่มแค่ 0.02), ส่วนกฎนับ equality (tokcount/pairfact/fullcount) ยังพังเหมือนเดิม 0.01-0.03 ทุกแบบ. บั๊กที่เจอระหว่างทาง: เก็บรหัสเป็น unsigned (+1024 offset) แล้วทำ cosine ตรงๆ recall ตก 0.63→0.24 — ต้องลบ offset เป็น signed ก่อนเดินเสมอ (mockup ใช้ signed int8 ตรงๆ). สรุป: แยก 64×32 ได้ไม่เสียหายเชิงตัวเลข แต่ fine bits มีค่าไว้ตัดสินตัวตน/collision ไม่ใช่ไว้เดิน; ตัวเดินคือ cosine บน signed codes. ไม่มี commit ในรอบนี้.

**Recover update 2027-01-02 (owner ถามว่าจะทำอะไรให้ได้ส่วนที่เหลือกลับมา — ทดลองสามปุ่มแล้ว):** สคริปต์ `virtual_walk_recover_probe.py` + ledger `VIRTUALWALK-RECOVER-LEDGER.md` ใน epicycle/ (uncommitted). บนโลกเดิม: เพิ่มรหัส PCA54 = 0.66 (อิ่มตัวจาก PCA30 0.64), PCA96 = 0.57 (**ถดถอย** — ทิศท้ายเป็น noise เจือจางคะแนน), PQ แบบแยกส่วน (30/54) = 0.49/0.54 (แย่กว่า linear), ส่วน **ขยาย shortlist M100→500 = 0.84** คือปุ่มที่ซื้อ recall ได้จริง (แลกเวลารีรั้งค์ exact) — งบโครง cube 54 จึงไม่ใช่คอขวด คอขวดคือขนาด shortlist; ms ในสเกลนี้อยู่ในระบอบ cache-resident (world 8MB) ตัวเลขที่สเกลได้คือ bytes/row (รหัส 30-54B เทียบ world row 1152B). หมายเหตุ: ที่ M=ทั้งโลก = exact scan กลับไปต้นทุนเดิมเป๊ะ ส่วนที่เหลือ 16% คือราคาของการตัดทิ้ง. ไม่มี commit ในรอบนี้.

**Recursive/int-dec update 2027-01-02 (owner: เอาตัวมันใส่ตัวมันเอง + แยก int/decimal จะช่วยไหม — ทดลองแล้ว):** สคริปต์ `virtual_walk_recursive_probe.py` + ledger `VIRTUALWALK-RECURSIVE-LEDGER.md` ใน epicycle/ (uncommitted). เลือกทางย่อ: **codes-of-codes (PCA บนเมทริกซ์รหัส)** META30 float = 0.64 เท่า BASE เป๊ะ (span เดิม ข้อมูลไม่เพิ่ม), META30 codes = 0.62, META15 = 0.41 ≈ PCA15 — recursion ไม่สร้างข้อมูลใหม่ ใช้ได้แค่จัดชั้นความเร็ว. **int/decimal แยกแล้วเห็นชัดมาก:** INT64 (ศูนย์ bin หยาบ 64) เดินเดี่ยวได้ **0.65** (เท่าเต็ม 0.64), DEC-only (เศษใน bin) = **0.01** (ไม่มีสัญญาณเพื่อนบ้านเลย), JOINT สร้างคืน = 0.66 (เพดาน float), AVG(int,dec) = 0.27 (decimal เป็น noise เจือ int พัง). สรุปเชิง design: ชั้นเดิน = ส่วน int หยาบ, ส่วน decimal เก็บไว้สร้างค่าจริงเป๊ะอย่างเดียว (ตรงบทกับ Engine2 exact store) ห้ามเอาไปเฉลี่ยปนกับคะแนนเดิน. ไม่มี commit ในรอบนี้.

**Non-Q update 2027-01-02 (owner: ไปลองกับไม่ Q ได้ไหม — ทดลองแล้ว):** สคริปต์ `virtual_walk_nonq_probe.py` + ledger `VIRTUALWALK-NONQ-LEDGER.md` ใน epicycle/ (uncommitted). คู่ควบคุมเป๊ะ: น้ำหนัก nomic ก้อนเดียวกัน (3072×768) จากไฟล์ F16 เทียบ Q8_0 — recall@10 แทบ identical ทุกตัว (RAWDIM15 .25/.26, PCA15 .56/.56, PCA30 .76/.76, INT64 .74/.74, DEC .05/.01): **ต้นทางเป็น Q หรือไม่ไม่เปลี่ยนข้อสรุปใดๆ โครงสร้างข้อมูลคือตัวตัดสิน**. token_embd F16 (8192×768, ฝั่ง embedding) = PCA30 0.70/INT64 0.71 ไม่ได้สูงกว่าน้ำหนักแบบกระโดดในการวัด self-row นี้ (768 มิติ walk ดีกว่าเคส 2048 มิติ .76 vs .64 เพราะสัดส่วนรหัสต่อมิติสูงกว่า). ไม่มี commit ในรอบนี้.

**Img-model update 2027-01-02 (owner: เอาโมเดล img gen ใน D:\homefield-2.0.2 มาลอง — ทดลองแล้ว):** สคริปต์ `img_walk_probe.py` + ledger `IMG-WALK-LEDGER.md` ใน epicycle/ (อ่านอย่างเดียว ไม่แตะ homefield). โลกสามใบ battery เดียวกัน: **D1 FLUX I8 mlp_in (18432×3072, int8×per-row scale) walk พัง** RAWDIM .01/PCA30 .19/INT64 .19 — convrot ทำให้ค่าที่เก็บกระจายสม่ำเสมอโดยออกแบบเพื่อ quantize โครงเพื่อนบ้านเลยหาย; **D2 FLUX BF16 txt_in (3072×4096 ตัดมิติ) ไม่ Q:** PCA30 .39 แต่ **INT64 .84** (binning 64 คลิป outlier ให้คะแนนนิ่งกว่า int8 — ปรากฏการณ์ที่วัดได้ ไม่ใช่ทฤษฎี); **D3 VAE conv (512×4608 flatten)** walk ดีมาก PCA30 .92/INT64 .96 (conv มีโครงพื้นที่ low-rank แต่ world เล็ก 512 แถว shortlist 100/512 ช่วยดัน recall). DEC ต่ำทุกโลก (.01-.22) ตามเดิม. สรุป: งานสร้างรูปเป็น compute-bound และใช้ทุกน้ำหนักทุกขั้น — walk/prune เอาไปใช้กับ compute path ไม่ได้โดยโครง; มีค่าเฉพาะตอนค้นหา/เลือกก้อนใน model zoo และเฉพาะ tensor ที่มีโครง (conv/projection) ไม่ใช่ I8-convrot ที่ตั้งใจทำให้ขาว. ไม่มี commit ในรอบนี้.

**Audio update 2027-01-02 (owner: เอา whisper large + lomasub มาลองด้วย):** ที่เก็บจริงคือ `C:\Users\Elza\AppData\Roaming\OpenBot\runtimes\` (ชี้ด้วย meet-model.json=lomasub-open, voice-preference.json=whisper-turbo; whisper ชุดนี้เป็น **turbo** ตระกูล large-v3-turbo ไม่ใช่ large-v3 เต็ม) เป็น ONNX int8. สคริปต์ `audio_walk_probe.py` + ledger `AUDIO-WALK-LEDGER.md` (อ่านอย่างเดียว): whisper enc (5120×1280) PCA30 .41/INT64 .51; whisper dec (5120×1280) PCA30 .13/INT64 .19 (ฝั่ง decoder เดินอ่อนสุด); lomasub enc (3072×768) PCA30 .61/INT64 .64; lomasub dec (3072×768) PCA30 .50/INT64 .64; RAWDIM .06-.14, DEC .01-.04 ทุกก้อน. บันไดมิติชัด: 768 เดินดีกว่า 1280 (ตรงกับฝั่ง LLM 768 มิติ .76 > 2048 มิติ .64) และ **INT64 ชนะ PCA30 ทุกก้อนในรอบเสียง+รูป** (binning หยาบทนทานบนค่าที่ผ่าน quantize แล้ว). ไม่มี commit ในรอบนี้.

**Scale/rank update 2027-01-02 (owner critique 4 ข้อ — วัดตอบครบ):** สคริปต์ `scale_rank_probe.py` + ledger `SCALE-RANK-LEDGER.md` (uncommitted). **(1) สเกล: ข้อสงสัยถูกต้อง** — VAE conv 512 แถว (.92/.96) พอรวมทุก kernel 26,272 แถว (zero-pad มิติ คนละประชากรปนกัน ต้องอ่านแบบมีข้อแม้) เหลือ PCA30 .19/INT64 .09; โลกเนื้อเดียว 100k+ คือตัวตัดสิน: nomic token_embd 250,048×768 recall@M100 = .49/.41 (ตกจาก .76 โลกเล็ก) กู้ที่ M500 = .71, whisper token embed 51,866×1280 = .23/.23 (M500 .27). **(2) Use case เสียง: ไม่สร้าง** — whisper enc @M500 กู้ได้ .69 (แตะ rerank 9.8% ของโลก) ไม่พอสำหรับเลือกน้ำหนัก (miss = เลือกผิดก้อน) และ speaker search ทำงานบน utterance embedding ไม่ใช่น้ำหนัก (ANN ฝั่ง embeddings วัด .9 แล้ว คนละเรื่อง). **(3) Bytes/query วัดจริง:** INT64 ของเรา bin เฉพาะ 30 มิติ PCA (22.5 B/แถว packed) ไม่ใช่ bin ทุกมิติแบบเลขทฤษฎีของผู้ทัก (2048×6b=1.5KB/แถว ประหยัด 1.3× อันนั้นถูกสำหรับแบบ per-dim); วัดจริง nomic token_embd bytes exact/walk = 50.2× (M500 ~46× recall .71), whisper enc ~23× — ประหยัดจริงแต่จ่ายด้วย recall ที่สเกลใหญ่. **(4) เพดาน:** ตาราง energy@30 เรียง recall ได้คร่าวๆ ทั้งกระดาน (FLUX I8 E30 .053 → .20-.25 ต่ำสุด, VAE .532 → .92-.96 สูงสุด) แต่ **whisper dec พังกฎตัวแปรเดียว** (E30 .114 ≈ whisper enc .132 แต่ recall .13 vs .41) และ FLUX BF16 (E30 .258 แต่ PCA30 .39 ขณะ INT64 .84) — เพดานเป็น structure-bound จริงแต่มีอย่างน้อยสองปัจจัย (สเปกตรัม + โครง tie/clipping) วัด E30 อย่างเดียวทำนายไม่ครบ. ไม่มี commit ในรอบนี้.

## Handoff -> next session, 2027-01-02 (continue in molab with a BIGGER model)

**State in one line:** Epicycle line is probe-complete and measured end-to-end in `experiments/shortref-2027-01-01/engine1/epicycle/` (uncommitted, no production code): Engine2 timeline playback proven exact (25/25 tests + GPU full Qwen2.5-0.5B mismatch 0); forward weights->codes is lossy (angle-only corr .74) with measured fixes (rings to 8 incl. DC-via-freq8, per-ring slide q4, gon24 mother free). Continuous checklist: ctx_note #50. Owner rule for open choices: results decide, not owner picks.

**Done this session (all in epicycle/, ledgers + receipts/):** line2 variants (int32/int16 frames, B causal-mult wins int16 85.4 vs C 320.3 vs batch 769-invalid); per-kind gains (global alpha ~98% of gain work, embeddings weakest); spot-checks nomic Q8_0/F16 identical, embeddinggemma after BF16 (LFM Q4_K_M still unsupported); gon24[6square]/line/star/hexagram mothers (gon24 identical fidelity, star/line lose corr only); coarse-scan collisions (R3 ffn dup-extra 139,813/262,144 = 53%); ring sweep R1-8 (aliasing at L=8, R8=DC corr jump .8364, dup halved); decide-by-measurement (ring set 1-8 dominates fidelity at 48bit=0.71x payload; slide q4 corr .8423@30bit; line2 B/C downstream tie); write-back smoke (blk.0.ffn_gate spliced, llama-cli generation identical 'Paris.' — 1 tensor of 291, trivial prompt); carve viz `EPICYCLE-CARVE-VIZ.html`+`realcodes.js` (real data, recursive/freq/slide modes, rod rule equal-or-fixed-shrink, variable L — engine true L=8).

**Next actions (molab, bigger model):**
1. FIRST BLOCKER for Q4_K_M-class bigger models (LFM/Ornith/Spark): port Q4_K/Q6_K dequant from ggml-quants.c + verify on real blocks (probe currently F32/F16/Q8_0/BF16 only, fail-loud otherwise).
2. Full-model write-back arbiter: splice ALL tensors via GPU producer (CPU full pass too slow; 8B-class needs streaming, wave binary ~64GB otherwise), longer/harder prompts, token-match rate vs orig — the end-to-end verdict.
3. Ring-set adoption at scale: {1..8} vs {1,2,3,4,8} + slide q4, bits-vs-fidelity knee incl. line2-B side stream (int16 frame).
4. gon24 follow-up on token_embd/attn_q; lower Engine2 mother bound 64->24 if holds.
5. Integrate winning config into probe engine setting + extend tests (29/29 now); then promote decision (core/tools) only with consumer + owner go.

**Gotchas:** sf.K=64/R=3/L=8 defaults are framework choices, not laws (core: gear count unlimited; distinct rings max 8 at L=8, freq period 8, ring8 acts as DC). 6144 = 24x256 phase-slot capacity (memory #9850), not a ring count. swarm_seedlock.html (D:\Forest\swarm\) is POC only (exact seed-collision logic, win/moon = 0 collisions). Other site's D8 probe (research-shapes/polygon_gear_probe.py) is the codebook bit-cost side — complementary, same handoff file: append, don't clobber other agents' sections. llama-cli: D:\llama\llama.cpp-b13532-src\build-msvc-cuda\bin\llama-cli.exe (-m -p -n --temp 0 -st -ngl 0). Spliced test GGUFs were deleted; rerun writeback_smoke.py to reproduce. Nothing committed this session (HEAD still cce6e54, ahead 3 not pushed); ask before commit/push.

