# HANDOFF 2026-12-31 (year-end) — contour / GearShift overlap+parallel / shift / time / colour knob

Owner session: "เรากำลังแกะสลักกันอยู่" — carved the tesspack container + bridge
load path down to first principles, then proved each principle on real packs.
All numbers below are same-session measured (order-swapped pairs where cache
state could confound). Repo: D:/DWGLS-native-fs, branch feat/geo-native-fs.

## Commits landed today (pushed)

- `7c556d1` GearShift=2 priority prefetch (sync) — earlier today.
- `6a2f2f7` feat(bridge): TESS_GEARSHIFT=3 overlap prefetch producer thread.
- `f4c488d` feat(bridge): parallel GearShift=3 producers via TESS_PF_WORKERS (default 4).

## 1. Contour: container fits content exactly (no padding waste)

Probe `contour_probe.py` (workspace root). LFM `lfm25-fixed155.tesspack`
5,155,871,111 B vs GGUF 5,155,564,768 B: diff 306,343 B = 0.0059%, accounted
EXACT (unaccounted=0): 1682 capos x 136B pin overhead = 228,752 + index
77,011 + residual 516 + hdr 64. Capo padding waste = 0 (compact last capos
v2). Old pre-compact packs waste 5.36% in last-capo padding — repack, don't ship.

## 2. GearShift=3 overlap + PF workers (bridge load)

`tools/tesspack_bridge.c`. Mode3: producer thread(s) fill tmap cache in
priority order while llama `init_from_user` callback consumes; PF gate
(callback waits only on PF_LOADING tensor, claims PF_DIRECT otherwise).
PF workers (f4c488d): `pf_one` per tensor + `pf_run` steals next index
under `g_pf_mu`; thread-safe by construction (load_pack reads mmap only,
per-call tmp/sink, all shared updates locked). `TESS_PF_WORKERS` default 4,
clamp 1..8 (=1 reproduces old single producer).

Measured (LFM fixed155, CPU buft, GGUF baseline in-run, order-swapped):
workers1 load 9543/9341 ms -> workers4 3297/3171 ms (2.9x), workers8 2361 ms.
ALL runs RESULT PASS bitwise vs plain GGUF (tokens A=8 B=8 IDENTICAL).
Bridge load still slower than plain GGUF load (~1.1 s): scatter decode cost.
Logs: `build/run_lfm_par{1b,4b,1c,4c,8}.txt`, runner `build/run_par.ps1`.
Build: Makefile target `tess-bridge` (gcc msys64, -DGGML_TYPE_SIZE_DECL,
headers D:/llama/llama.cpp-b13532-src, DLLs build-msvc-cuda/bin).

## 3. Shift = add/sub on a shared constraint (probes)

`experiments/shift_probe.c` (workspace): two views (base,off) vs
(base+1MiB, off-1MiB) on real LFM pack, 1806 index entries:
addr_mismatch=0, full bytesum mismatch=0 per capo. Shift-resolve
1.2 ns/op, 0 bytes moved vs memcpy 20736B 131 ns/copy (~110x).
Principle: mechanism is a read-only shared rule (blueprint + addressing
formula); engines project views of the same bytes; data never moves.

## 4. Time variable (owner directive 2026-12-31)

- `experiments/time_probe.py`: current packs (v1/v2) carry NO time-event
  section; v3 scale-log header field exists but count=0. Time must be added.
- `experiments/time_index_probe.py` + `time_events.bin` (TIDX v1 sidecar)
  + `time_verify.py`: time-event section built from TWO REAL versions of
  the same model pack (t0=fixed155, t1=NEW): 1806 common places, 1757
  changed placement, 49 identical. Resolver (place,t) from section only:
  0 mismatch x2 times vs ground-truth indexes; jump 120 ns/op (python)
  vs linear scan 31 us/op (~260x). Payload cross-time: 1624 changed
  same-size capos, sampled 44 -> byte-identical despite moving.
- Owner rules settled: time = event ordinal in the shared event chain
  (t=0 genesis blueprint), NOT wall clock; time walks only where events
  happen and freezes where state is unchanged (gated per place).
- Existing clocks: fibo dial clock is real
  (`collection/geopixel/hbv_bundle/core/geo_fibo_clock.h`, countdown rings
  17/72/144/720, no total). It cannot feed `core/infra/geo_rail_sync.h`
  directly: rail angles are 0..359 deg, ready = exact 0; ring144 step =
  2.5 deg (.5 fractions never hit exact), ring17 does not divide 360.
  Proposed bridge: use ring72 as rail time source (360/72=5 exact).
  NOT implemented yet.

## 5. Colour knob (single-parameter capacity)

`tests/hbv/lcc_pair16.py` is already generic: code16 = ((token*S)+symbol)*C+colour,
defaults S=4 C=256 (unchanged). Probe `experiments/color_knob_probe.py`:
- Byte gear 64xV: V4=256 (8b), V8=512 (9b), V16=1024 (10b), V64=4096.
- Pair16 exhaustive (all 65536 codes): roundtrip identity at
  (4,256)(8,128)(16,64)(32,32)(64,16)(256,4); seedbytes sha identical;
  token layer preserved across every cut (S*C=1024 const) -> old seeds
  still decode the letter layer identically.
- Real LFM pack bytes (524288 codes): exact at 3 cuts.
- Ceiling: raising S alone 4->8 keeping C=256 = 131072 codes > pair16;
  codec refuses. Beyond 65536 total codes needs a wider gear unit.

## Architecture principles settled today (owner-stated, verified where noted)

- Container = contour gauge: pins measure real content once at pack time;
  cost is per-capo pin overhead, zero padding waste. (measured)
- Gear = contour gauge + silk screen (layers of short codes) + epicycle
  (nested addressing: capo base + tensor offset + in-block digit; detail
  from nesting depth, smooth over long chains).
- Hold the key, not the weights: blueprint + formula project the same
  bytes to every engine; copy count = 1 (origin), views are free. (measured)
- Nodes don't know / don't see each other; blindness is a deliberate
  constraint, and the constraint is what forms strong undisturbable
  pair/bond (match on rule/phase, not identity).
- "A in cabinet #1, B in cabinet #2": naming is the whole act; imagined
  objects are lower-dimensional (label+address+formula), so cabinets may
  overlap in physical space without colliding; logical neighbours can be
  code-distance extremes (stride scatter) and still be paired.

## Still missing (next work, in order)

1. Drop the last staging copy in bridge: stream tmp->dst direct on
   callback claim (today: tmp -> sink(cache) -> dst). Also intra-tensor
   capo-parallel for single huge tensors (tail).
2. Production time section: packer writes TIDX/time-event section at pack
   time (probe sidecar proves format+resolve); use scale-log v3 field or
   new section; engines resolve (place,t).
3. Fibo->rail_sync bridge adapter (ring72 x5 degrees); neither header is
   wired into serve today. rail_sync needs a time input or it is unusable.
4. Dissolve bridge central registry (`tmap` knows every tensor) toward
   per-node self-resolution from key+rule (field side already works this way).
5. Wider gear unit beyond 16-bit pair (17b+) so colour knob can exceed
   65536 total codes; keep token layer anchored for backward compat.

## Evidence pointers

- WORKSTATE.md lines 190-195 (workspace repo) — contour, GearShift3,
  PF workers, shift probe, time directive+probe, colour knob.
- Logs: D:/DWGLS-native-fs/build/run_lfm_par*.txt, run_lfm_m*.txt.
- Probes: workspace experiments/{shift_probe.c,time_probe.py,
  time_index_probe.py,time_verify.py,color_knob_probe.py}, contour_probe.py.
- Not to redo: do not re-run contour measure (done, exact); do not
  re-measure mode2/mode3 sync (done); workers A/B done order-swapped.
