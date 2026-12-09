# SPANNING-FIELD-2026-12-10

**Folder:** `experiments/spanning-field-2026-12-10/spanning_field_probe.c` · **Status:** experiment, no consumer
**Origin:** owner's field_pack experiment (`I:\OpenBot\Data\Shared\experiment\container-pack\field_pack.py`),
which layers a spanning-tree walk over a byte container. Direction stated by the owner: the
approach is **semantic-side**, not full-tensor - inspired by the Mural feature of magic-context
(text dumped into an image, recovered later, costing thousands of tokens). The property worth
keeping is **non-redundant redundancy**: full connectivity, exactly n-1 edges, no cycle - and the
tree itself is never stored, only `(seed, epoch, locked pointers)`.

## What the probe measures

The mechanism run on the field's own dimensions: N = 20736 = 144² = 18 tes x 8 cube x 144,
with six axis families (all connected graphs):

- flat4 / flat8: the 144 x 144 window as a torus grid, 4 and 8 neighbours
- box6: the field's real box axes (ring 144, cube 8, stack 18)
- box6 + HJ: adds the real `hj3_jump` (geo_hyper_jump.h) inside each 144 ring
- box6 + stride37: adds the real `v6_slot` stride-37 map (kis_codec_v6.h)
- box6 + HJ + stride37: all axes

Per family: seeded Kruskal tree, 300 random route samples, 64 locked routes, 1000 mover-weighted
flip epochs (acceptance 1/(d²+1)), then the invariant and replay checks.

## Receipts (2026-12-10, gcc MinGW, two independent process runs byte-identical)

| family | graph edges | mean route | max | flips applied | stale unlocked keys |
|---|---|---|---|---|---|
| flat4 | 41,472 | 330.0 | 720 | 170/1000 | 10/64 |
| flat8 | 82,944 | 279.9 | 591 | 209/1000 | 19/64 |
| box6 | 62,208 | 308.7 | 726 | 211/1000 | 21/64 |
| box6+HJ | 82,512 | **145.1** | 323 | 227/1000 | 31/64 |
| box6+stride37 | 82,746 | **116.3** | 280 | 211/1000 | 30/64 |
| box6+HJ+stride37 | 103,050 | **100.1** | 199 | 206/1000 | 46/64 |

Every family, every run: tree = 20735 edges (n-1), connected, locked edges 100% intact, replay
hash identical within a process AND across two independent process runs (0 diff lines).

## Findings

1. **The multi-axis claim holds numerically.** Adding the field's own long-range axes cuts the
   walk 3.3x: box6 alone 308.7 steps -> with HJ 145.1 -> with stride-37 116.3 -> both 100.1.
   HJ alone nearly halves it. More axes = shorter walk on the same n-1-edge tree.
2. **Stored cost grows with pointers, not with n.** One epoch snapshot of the tree as packed edges
   is 82,940 B; the replay metadata (seed, epoch, 64 pointer pairs) is ~832 B - about 100x
   smaller - and the tree is rebuilt in seconds from that. (At a 64x64 container manifest the
   measured ceiling was 234 pointer pairs; it scales with the manifest area H*W.)
3. **Locks are epoch-proof, routes are not.** Locked routes survive every flip; unlocked old
   route keys go stale (10-46 of 64 depending on family), yet the END address still reads the
   correct byte - the route is a way, the address is the identity.
4. **`epoch` counts attempts, not flips**: only ~20% of epochs applied a flip (acceptance
   1/(d²+1) is strict and many cycles are fully locked). Deterministic either way, since failed
   attempts still consume the rng stream.
5. **Stale count rises as routes get shorter** (10 -> 46 across the table). Measured, mechanism
   not established - do not build on it yet.

## Honest reading against the owner's goal

- What the tree buys: a compact, reproducible **route record** (provenance of a walk) costing
  O(pointers) instead of O(n), and a lock discipline that keeps registered routes stable under
  churn. What it does not buy: faster reads - reading is direct addressing, the tree is not on
  the read path.
- The semantic layer this maps to: cells = semantic slots (anchor buckets in the 144² window),
  tree = the walk rule materialized at query time (cf. memory #6365: routing emits ephemeral
  coordinate paths; storage owns bytes), locks = registered memory routes (tombstone = the
  record of a walked path), epoch = churn budget.
- The base tree is seeded Kruskal, which is deterministic but **not uniform** (measured in
  `docs/UST-FLIP-2026-12-08.md`: Wilson is uniform at the noise floor, Kruskal deviates ~6x).
  For routing this is fine; it only matters if a claim of "uniform" is made.

## Next forms to try

1. Checkpointed replay: cache the tree every k epochs, apply the delta - O(Δ) instead of O(epoch x n).
2. Tree over the semantic bucket graph (anchor centroids as nodes) instead of the raw lattice.
3. Tombstone registry: retire locks, replay from the registry.
4. Real payloads: session state cards in the container, recall through registered routes after churn.
5. Baseline comparison: direct address read with no tree at all - keep the tree only where its
   route record is actually consumed.

## Repro

```powershell
cd I:\DWGLS-native-fs\experiments\spanning-field-2026-12-10
gcc -O2 -std=gnu11 -I..\..\core -o spanning_field_probe.exe spanning_field_probe.c
.\spanning_field_probe.exe
```
