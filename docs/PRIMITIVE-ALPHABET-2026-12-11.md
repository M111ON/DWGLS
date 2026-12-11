# PRIMITIVE ALPHABET - 2026-12-11

A small alphabet of proven primitives, the composition rules that preserve their
invariants, and the ones that break. DNA gets life from 4 bases + a reading rule +
a selected subset; this field gets 20736 from `2` and `3`:

   128 x 162 = 2^7 x (2 x 3^4) = 2^8 x 3^4 = 256 x 81 = 20736
   144^2     = (2^4 x 3^2)^2   = 2^8 x 3^4 = 20736          (same integer, two views)
   12^4      = (2^2 x 3)^4     = 20736

Use this sheet to pick an existing primitive before inventing a new one (the
prior-art gate and wiring gate in `.agents/rules.md`).

## The alphabet (each entry has a receipt)

| # | Primitive | Invariant it guarantees | Receipt |
|---|---|---|---|
| P1 | Field 20736 = 144^2 = 2^8 x 3^4 | every address is one slot; all maps are mod 20736 | `core/geo_param_grid.h`, `TESS_TOTAL_SLOTS` |
| P2 | stride-37: `slot(i) = 37*i mod 20736` | bijection (gcd = 1); O(1) inverse 16813 (37*16813 = 30*20736 + 1) | `core/kis_codec_v6.h`, `core/geo_belt.h`, `test_ring_compat` |
| P3 | ring 144 / frame ring 1440 | 1440 = 12^2 x 10; 1440 does NOT tile 20736 (rem 576), 1152/2304/1728/576/3456 do | `test_ring_compat` receipt |
| P4 | fan 4 bottom-up tree (`geo_bub`) | leaf rows only; M derived; leaf iff all children 0 - M decodes with no flag bit | `core/geo_bub.h`, `test_bub` |
| P5 | octant 8 (mirror per axis) | `resolve_octant` is self-inverse (apply twice = identity) | `tess_octant_roundtrip`, `core/geo_octant.h` |
| P6 | D4 (8 orientations) + triality 3-cycle | op + inverse = identity; triality cycles HW/NAT/FLAT | `core/geo_d4_triality.h` (#6191) |
| P7 | CRT on Z24: `s -> (s%8, s%3)` | bijection (24 = 8 x 3) | #6191 |
| P8 | Hilbert 4x4 views | L1 = rot90ccw(L0), L2 = mirx(L1) - same path, three symmetries | `core/geo_tower_ladder.h` |
| P9 | multi-view bijections on 20736 | every view is a bijection; read any view, store once | `core/multi_view_container.h` |
| P10 | magnitude/phase split | `|DFT|` is invariant to circular shift; phase recovers the shift exactly | 256/256 anchor shifts, 144/144 climate slides (2026-12-11) |
| P11 | light-first | heavy state rebuilds from a light log bit-exactly when the heavy part is a deterministic function of the light part | `tools/kv_cold_delta.c`: 357,324 B KV vs 132 B tokens; ladder 2,207x-3,067x |

## Composition rules that PRESERVE invariants

| Rule | Why it holds | Receipt |
|---|---|---|
| product of coprime moduli (CRT) | bijections on independent factors compose | P1: 2^8 x 3^4; P7: 8 x 3 |
| nested moduli in a chain `N(j+1) | N(j)` | affine-modular hops collapse to one (a,b) per tensor | #7068; caveat #7078 |
| edge gluing on committed face graphs | topology is carried by the net, Euler V-E+F checked | `core/geo_net_walk.h` |
| prefix nesting (subdivide) | old address stays a prefix; merge is the exact inverse | `test_bub` 399/399 |
| exact split + deterministic rebuild | the heavy part is a function of the light part, so memcmp decides | P10, P11 |
| shortlist then rescore (gear) on a FLAT candidate set | low-dim ranking is a reordering of one set, not a partition | Matryoshka: B=100 at 256 reaches the 768 ceiling at 35.3% MA |

## Composition rules that BREAK invariants (measured)

| Rule | Failure | Receipt |
|---|---|---|
| gear as a PARTITION chooser | one wrong cluster loses the whole group; recall at equal budget drops | anchor gear 2026-12-11: a=8 0.6346 vs 0.7063 |
| magnitude as a bucket id | 0.879 overlap does not beat a random projection (0.887) or a prefix (0.924) | spectral probe 2026-12-11 |
| truncation as storage | a basis change never reduces entropy; truncated data is lossy | #6191, #8350 |
| permutation as compression | rearranging never reduces payload entropy | #6191, #8350 |
| chain compile with expanding hops | the chain may not be a bijection even when moduli look nested | #7078 |
| data-dependent branching in an address | the field stops being value-blind (MAP not COMPRESS) | `.agents/rules.md` core contract |

## Gate for a new design (same as the repo rules)

1. Name the existing primitive it extends, or say `new` with evidence.
2. State the invariant you want, then prove it with an independent oracle.
3. Mutation check: break one line in the implementation -> the test must go red.
4. Measure the claim (cost, not just correctness): a gear is not a win until the
   multiply-adds or bytes are counted.

The lesson of 2026-12-11: the alphabet is small and the composition is what
matters - but only the compositions that keep the invariant are usable. Richness
in address space is free; meaning still has to be selected and measured.
