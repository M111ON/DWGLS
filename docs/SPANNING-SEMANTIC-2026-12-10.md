# SPANNING-SEMANTIC-2026-12-10

**Folder:** `experiments/spanning-semantic-2026-12-10/semantic_span_probe.c`
**Status:** experiment, probe only (no consumer). Receipts: `semantic_span_results.txt`.
The probe also wires the state-card -> totem route -> KV-base chain end to end at the file level.
**Origin:** item 2 of the 2026-12-10 handoff - "tree over the semantic bucket graph (anchor centroids as nodes) needs a real anchor file; totem registry to retire locks; decide the step-cost model before re-ranking families".

## Prior-art verdict

- `exists` - `experiments/spanning-field-2026-12-10/spanning_field_probe.c` (the same tree/lock/key/churn mechanism on the 20736 lattice), `tools/maze_walk_cli.c` and `experiments/ann-climate-2026-09-24/sift/probe_beam_descent.c` (kNN graph over anchors, greedy descent), `core/anchor_route.h` (centroid table + file format), `tools/semantic_route_bench.c` (anchor route + HJ resolve on synthetic data).
- `close-but-different` - no probe runs the spanning-tree mechanism on the **real** anchor-centroid graph with locked routes, a totem registry and churn. The lattice probe cannot be extended directly: it hardwires `N = 20736` static arrays, a box-coordinate model and a grid-distance cost; the semantic graph has `N = K` runtime nodes, centroid-L2 edges and a lookup cost. The mechanism functions (Kruskal, lock set, key encode/replay, churn) are re-implemented in a specialised probe rather than refactoring a working, consumer-less lattice probe into a library.
- Wiring gate: no consumer is named, so this stays in `experiments/`, never promoted to `core/`.

## The real anchor file

`I:\tools\ann\data\memcore\kv_anchors.bin` - loaded through `anch_load`, which verifies the
`ANCR` magic and the FNV-1a checksum over the centroid bytes:

```
K = 64 anchors, dim = 768, ntrained = 65699
centroid L2 over all 2016 pairs: min 0.2236, mean 0.4862, max 0.8278 (3.70x spread)
```

The spread matters: the bucket graph is not a uniform lattice, so a naive
"bucket index order" graph is semantically meaningless (measured below).

## Step-cost model (the decision)

**A hop between semantic buckets costs one bucket lookup: O(dim) centroid arithmetic,
independent of how far apart the centroids are.** So `steps` is the operative cost and
`stretch` (Euclidean path length / straight-line centroid distance) is a diagnostic only.
This is the opposite call from a sensor/seeker walk, where moving costs distance. It also
means the long-range-axis result from the lattice doc ("HJ/stride cut hops but inflate
stretch") does not transfer: on the semantic side there is no travel to inflate.

## Method

- Nodes = the K centroids. Edge weight = centroid L2.
- Families: kNN(6), kNN(16), complete, bucket ring `i -> i+1`; every family is unioned with the
  Euclidean MST so it is connected.
- Trees: Kruskal (by weight), onion (BFS from the bucket nearest the centroid mean, root 32),
  snake (DFS preorder).
- Metrics over ALL K(K-1)/2 = 2016 pairs: mean/max tree steps, mean stretch.
- Recall: 64 registered bucket pairs, their epoch-0 paths locked, keys encoded as indices into
  each node's fixed sorted neighbour list (so a key can only break, never misdirect), 2000
  churn epochs (cycle flip, locked edges never removed, acceptance `1/(d^2+1)` with d
  normalised by the mean edge length).
- Totem registry: retire half the locks, keep (start, key, END), churn again, replay.
- Invariants after every epoch: K-1 edges, connected, locked edges intact.
- Replay determinism: two identical fresh runs must hash identically.

## Receipts

Route cost per family x tree (mean steps / max / mean stretch):

| family | graph | kruskal | onion (BFS) | snake (DFS) |
|---|---|---|---|---|
| kNN6+MST | 384 e, deg 32 | 6.61 / 15 / 3.73x | **2.88 / 5 / 2.10x** | 5.32 / 13 / 4.41x |
| kNN16+MST | 1024 e, deg 61 | 6.61 / 15 / 3.73x | **2.03 / 4 / 1.63x** | 2.03 / 4 / 1.63x |
| complete | 2016 e, deg 63 | 6.61 / 15 / 3.73x | **1.97 / 2 / 1.60x** | 1.97 / 2 / 1.60x |
| bucket ring+MST | 64 e, deg 2 | 21.67 / 63 / 19.45x | 21.67 / 63 / 20.90x | 21.67 / 63 / 19.38x |

Register -> lock -> churn -> recall (kNN6, 2000 epochs):

```
register 64 pairs -> 64 keys, mean 6 steps max 12, 57 locked edges (90.5% of the 63-edge tree)
churn                     : 179 flips applied
recall locked             : valid 64, stale-invalid 0, misdirected 0
recall control (no lock)   : valid 54, stale-invalid 10
locked edges intact       : 57 / 57 (bad 0)
```

Totem registry (retire half the locks, churn 500 more epochs):

```
totems written            : 32, locks left 48 (edge locks are refcounted)
old key replay            : valid 20 / stale 12
re-route from the registry: valid 32, END correct 32 of 32
```

## End-to-end wiring: state card -> totem route -> KV base

The second half of item 2, at the file level (the llama-dependent `hold`/`resume` is untouched and already
proven in `tools/kv_cold_*`).  The chain uses three existing headers:

- `core/geo_light_index.h` - `LIXEntry`, the 40-byte state card (name hash, GJ slot, HJ cluster,
  store offset/size, access, flags, CRC-32).  Coordinates and hashes only, never payload.
- `core/kv_cold_base.h` - the payload: `KVCB` base file + `KVD` token-suffix file.
- `core/anchor_route.h` - the bucket the query lands in.

Registration writes every piece to disk (32 sessions, 194,071 payload bytes, base 4-8 KiB, suffix 4-15
tokens), then churns the tree and retires half the locks.  Recall reads only the files: totem records
(start bucket, key, END, base hash, live hash), the card log (replayed through `lix_log_replay`, so every
CRC is checked), and the KV base + suffix.  It then replays the route (or re-routes from the registry when
the key went stale), finds the card by name hash, loads the base, verifies the base hash, unspills the
suffix and rebuilds the live state.

```
register      : 32 routes locked, 32 cards, 194071 payload bytes, totems saved OK
churn         : 502 flips, 16 locks retired, tree 63 edges, connected
recall        : 32 totems loaded, 32 cards replayed (CRC-32 checked)
route replay  : valid 22 (END ok 22) · stale 10 · re-routed from registry 10
state chain   : card 32 · base verified 32 · suffix reapplied 32 · live byte-exact 32 of 32
tamper base   : kvcb_load ACCEPTS (no internal checksum) · base hash MISMATCH -> REFUSED
tamper suffix : live hash MISMATCH -> REFUSED
```


Bonds (pointer pairs as extra route edges, measured on the churned tree, all pairs):

| bonds | 0 | 8 | 16 | 32 |
|---|---|---|---|---|
| mean steps | 6.80 | 4.99 | 4.55 | 3.81 |

Lock saturation (kNN6, 1000 epochs each):

| registered routes | locked edges | share of tree | flips applied |
|---|---|---|---|
| 8 | 27 | 42.9% | 404 |
| 16 | 38 | 60.3% | 296 |
| 32 | 50 | 79.4% | 186 |
| 64 | 57 | 90.5% | 88 |

Final line: `invariants ... OK` and `replay determinism: IDENTICAL (flips 1016 / 1016)`.

**Cross-platform check (molab, Linux, gcc 14.2, 2026-12-10):** the same probe on the same
anchor file reproduced every structural receipt identically - centroid stats, all 12 family x tree
route rows, register/recall/registry counts, lock saturation, the wiring chain (194071 payload
bytes, 22 valid / 10 stale / 10 re-routed, 32/32 live byte-exact) and the tree hash
`2804894daba652ed`. Only the bond sweep's starting tree differs from an older pre-refcount run,
which is the refcount change, not the compiler. Record: `docs/MOLAB-RUN-2026-12-10.md`.

## Findings

1. **Onion wins on the semantic graph too**, and the win is bounded by the graph diameter:
   2.88 (kNN6) -> 1.97 steps (complete), against 6.61 for Kruskal. The BFS root is the bucket
   nearest the centroid mean; every route to it is exactly the radial distance.
2. **Graph quality is the main lever, not the tree family**: kNN6 -> kNN16 halves the onion
   route (2.88 -> 2.03). Kruskal is identical across families because they all contain the
   same Euclidean MST - only the extra edges change BFS/DFS.
3. **Bucket index order is semantically empty**: the ring family is 7.5x worse than kNN6
   onion (21.67 vs 2.88). Any routing that follows anchor ids in numeric order is following
   an artefact, not similarity.
4. **The lock discipline transfers exactly**: 0 stale locked keys vs 10/64 stale unlocked
   ones, 0 misdirected everywhere (a key indexes a fixed neighbour list, so churn can break a
   step but never deliver the walk to a different bucket).
5. **The totem registry is the durable record, the key is not**: after retiring half the locks and
   churning, only 20 of 32 old keys still replay (the ones whose edges another route still holds),
   yet the registry's END address re-routed to a valid key 32/32 with the correct END. This is the
   ANN naming decision in practice - a totem is evidence of a walked door, not a deletion marker,
   and the address is the identity.
6. **Lock saturation arrives fast at K=64**: 64 registered routes lock 90.5% of the tree and
   cut churn 4.6x (404 -> 88 flips). The practical limit is the share you are willing to
   lock, exactly as measured on the lattice.
7. **Edge locks must be refcounted, not a set.** Routes share tree edges. With a plain lock set,
   retiring one route clears an edge another route still needs: measured 1 of 32 keys replaying
   after half the routes were retired. With a refcount per edge, 22 of 32 replay - only the retired
   routes' exclusive edges are released. A totem registry that drops locks on retirement is
   therefore only correct with reference counts.
8. **KVCB/KVD have no payload checksum, so the card layer is the guard.** `kvcb_load` validates
   magic/version/size only, and it accepted a base file with one flipped byte. The base hash in the
   totem and the live hash over base+suffix are what refuse the corruption; without them the
   resume would silently serve wrong KV. (Same rule as the anchor file: integrity lives with the
   address record, not with the payload container.)

## Next forms

1. **Wire the same chain to the real llama resume**: the file-level chain is done (above); what
   remains is calling `kvcb_hold`/`kvcb_resume` on a live `llama_context` instead of the synthetic
   base, so the totem's base id points at a real sequence state and the suffix is teacher-decoded.
   The card and route layers need no change - that is the point of the separation.
2. Run the same probe on the roster-bearing tables (`kv_anchors-roster.bin`) so bucket
   membership can define additional graph edges (members shared across buckets) instead of
   centroid kNN only.
3. A labelled query -> answer set before any recall-quality claim: self-queries through the
   anchor table are not a recall measurement (memory #8511).

## Repro

```powershell
cd I:\DWGLS-native-fs\experiments\spanning-semantic-2026-12-10
gcc -O2 -std=gnu11 -I..\..\core -o semantic_span_probe.exe semantic_span_probe.c
.\semantic_span_probe.exe "I:/tools/ann/data/memcore/kv_anchors.bin"
```
