# SPANNING-FIELD-2026-12-10

**Folder:** `experiments/spanning-field-2026-12-10/spanning_field_probe.c` · **Status:** experiment, no consumer
**Origin:** owner's field_pack experiment (`I:\OpenBot\Data\Shared\experiment\container-pack\field_pack.py`),
which layers a spanning-tree walk over a byte container. Direction stated by the owner: the
approach is **semantic-side**, not full-tensor - inspired by the Mural feature of magic-context
(text dumped into an image, recovered later, costing thousands of tokens). The property worth
keeping is **non-redundant redundancy**: full connectivity, exactly n-1 edges, no cycle - and the
tree itself is never stored, only `(seed, epoch, locked pointers)`.

## The axis set: 6 vs 14 vs 26

The owner's reading: xyz counts as 3 axes; the cube diagonals give 7 direction classes from a
corner (3 edges + 3 face diagonals + 1 body diagonal); the missing points are the **12 edge
midpoints** (the die-5 pips seen from the side), and `14 + 12 = 26 = 6 + 12 + 8` = the full
3x3x3 stencil minus the centre = **13 axes** (3 face + 6 edge + 4 body).

That 26 is the Moore neighbourhood of a cube cell, and it matches `lc_seed_gen.c` in
`I:\tools\ann\experiments\LC_tilecube` at the 3x3x3 level: its header says "Sacred numbers:
27 trits x 32 bits = 864 base seeds" and the code does `trit % 27` - 27 = 3^3 = the cube
*including* the centre, so 26 = 27 - 1. (The C source does not hardcode a 26-neighbour loop;
the match is the cube stencil arithmetic, not a shared implementation.)

## What the probe measures

The mechanism on the field's own dimensions: N = 20736 = 144² = 18 tes x 8 cube x 144, with
eight axis families (all connected graphs): flat4/flat8 (the 144 x 144 window as a torus grid),
box6 (the field's box axes), box6+HJ (real `hj3_jump`), box6+stride37 (real `v6_slot`),
box6+HJ+37, box26 (the full stencil), box26+HJ+37.

Two honest cost metrics per family, because a hop is not always a short move:

- **steps** - hops on the tree (the right cost if a hop is O(1), e.g. a semantic bucket lookup)
- **stretch** - Euclidean length of the route / straight-line distance, in the family's own
  coordinates with wrap-around (the right cost if moving costs distance)

Then: 64 locked routes, 1000 mover-weighted flip epochs (acceptance 1/(d²+1)), invariant and
replay checks.

## Receipts (2026-12-10, gcc MinGW; two runs differ only in the timing line - hashes identical, see `spanning_field_results_run2.txt`)

| family | graph edges | mean steps | mean stretch | flips applied | stale unlocked keys |
|---|---|---|---|---|---|
| flat4 | 41,472 | 330.0 | 6.27x | 170/1000 | 10/64 |
| flat8 | 82,944 | 279.9 | 6.44x | 209/1000 | 19/64 |
| box6 | 62,208 | 308.7 | 9.36x | 211/1000 | 21/64 |
| box14 (6 faces + 8 corners) | 145,152 | 215.0 | 9.56x | 210/1000 | 24/64 |
| box6+HJ | 82,512 | 145.1 | 62.63x | 227/1000 | 31/64 |
| box6+stride37 | 82,746 | 116.3 | 51.46x | 211/1000 | 30/64 |
| box6+HJ+37 | 103,050 | **100.1** | 79.70x | 206/1000 | 46/64 |
| box26 | 269,568 | 204.3 | **9.01x** | 242/1000 | 18/64 |
| box26+HJ+37 | 310,266 | 107.8 | 35.66x | 233/1000 | 34/64 |
| onion (BFS) | 62,208 | **70.7** | **2.53x** | 209/1000 | 15/64 |
| onion on box26 | 269,568 | **54.3** | **1.88x** | 151/1000 | 10/64 |

Multi-origin onion (8 origins = the 2³ box, box6 graph): the frontiers meet on 7,776 boundary
edges; exactly **7 merge edges** were needed (8 origins − 1) and the result is one tree of 20,735
edges, connected, with 79.1 mean steps / 3.12x stretch.

Every family, every run: tree = 20735 edges (n-1), connected, locked edges 100% intact, replay
hash identical within a process. Across two independent process runs every structural line is
identical and only the timing line differs (clock noise).

## Findings

1. **The two metrics disagree, and both are true.** Long-range axes (HJ, stride-37) cut hop
   count ~3x (308.7 -> 100.1) but *inflate* Euclidean stretch (9.36x -> 79.70x) because each hop
   is a long jump. The full 26 stencil keeps hops local and has the best stretch of the box
   families (9.01x). Which is "better" is decided by what a step costs, not by the graph.
2. **6 < 14 < 26 on hop count, but only slightly between 14 and 26** (box6 308.7, box14 215.0,
   box26 204.3): the 8 corners buy most of the gain, the 12 edge midpoints add little on a
   random spanning tree. Long-range axes beat all of them on hops (box6+HJ 145.1).
3. **Stored cost grows with pointers, not with n.** One epoch snapshot of the tree as packed
   edges is 82,940 B; the replay metadata (seed, epoch, 64 pointer pairs) is ~832 B - about
   100x smaller - and 1000 epochs of replay cost 0.04-0.06 s measured. (A 64x64 container
   manifest holds 234 pointer pairs, measured in `I:\OpenBot\Data\Shared\experiment\container-pack\HANDOFF-FIELD.md`;
   it scales with H*W.)
4. **Locks are epoch-proof, routes are not.** Locked routes survive every flip; unlocked old
   route keys go stale (10-46 of 64), yet the END address still reads the correct byte - the
   route is a way, the address is the identity.
5. **`epoch` counts attempts, not flips**: only ~20% of epochs applied a flip. The dominant
   cause is the strict acceptance 1/(d²+1); a cycle with no removable edge is rare (0-8 skips
   per 1000 epochs, measured as `skipped no-removable-edge`). Deterministic either way.
6. **The owner's Fruit mode (Snake + Onion) wins on both metrics.** A BFS tree from the origin
   (onion = layer order, snake = visit order) on the same box6 graph gives 70.7 mean steps and
   2.53x stretch, against 308.7 / 9.36x for a random spanning tree on the same graph - 4.4x
   fewer hops and 3.7x lower stretch, beating even the 26-stencil and long-range families. It is
   also the cheapest structure: no shuffle, no rng, pure BFS order. Its property is that every
   cell's parent is one onion layer closer to the origin, so a route to the origin is exactly the
   radial distance - the best possible for origin-centric recall and worse only for two random
   far-away points, which the numbers say it still handles better.

## Variants the owner asked for (second batch, same run)

**Adaptive stride** - sweep the long-range stride `s` (coprime with 20736, so the map stays a
bijection) on box6+HJ:

| s | 37 | 41 | 43 | 47 | 53 | 97 |
|---|---|---|---|---|---|---|
| mean steps | 100.1 | **91.9** | 99.1 | 118.8 | 131.1 | 116.1 |

The stride is a real knob (~1.43x spread) but no cliff: adaptive stride is worth tuning, not the
main lever. (At s=37 the code asserts `(i*37) % 20736 == v6_slot(i)` on all 20736 cells.)

**Index bonds** - registered pointer pairs become extra edges, so a route may use any of them:

| bonds | 0 | 16 | 64 | 256 |
|---|---|---|---|---|
| mean steps | 308.7 | 117.5 | 77.3 | **46.2** |

6.7x with 256 bonds = 1.2% of the cells. This is the strongest lever measured: one step no
matter how far, exactly as the owner predicted. Cost: the bond list must be stored and kept
consistent (it is the pointer registry).

**Bottom-up (quadtree spanning tree)** - recurse 1 < 4 < 16 < 64 inside each 8x8 block, then span
the 18x18 block grid: 20735 edges, connected. Mean 433.4 steps / 8.19x stretch vs random Kruskal
on flat4 330.0 / 6.27x. Bottom-up is possible and deterministic but does **not** win on either
metric here.

**Moving gate** - walker crosses edges whose colour must align with the slide; it loops until
the phase opens (deterministic, so no deadlock):

| gate period k | 4 | 6 | 12 |
|---|---|---|---|
| mean wait (ticks) | 1.4 | 2.2 | 5.2 |
| max wait | 3 | 5 | 11 |

Mean wait is an expected value of (k-1)/2 (measured 1.4 / 2.2 / 5.2 against 1.5 / 2.5 / 5.5 -
sampling noise) and the worst case is k-1, i.e. a route of L crossings costs at most L(k-1) ticks
and on average L(k-1)/2. Waiting is bounded; the gate only adds a constant factor.

**27-block view as identity** - the isometric reading of the 3x3x3 cube: a cube shows at
most 3 faces at once, 9 squares each = 27 drawn squares. Both counts are true in different
senses: the drawing has 27 squares (3 faces x 9), but only **19 of the 27 cells** are actually
visible - the 8 cells with all coordinates <= 1 are hidden behind the view direction (1,1,1)
(the classic 3n^2-3n+1 = 19). Measured, on the box26 tree at epoch 0:

| local signature | distinct patterns | max multiplicity |
|---|---|---|
| undirected 26-bit edge mask | 4,123 | 343 |
| directed 26-position trits (parent/child) | 5,504 | 343 |

A 27-block pattern names a **class** of cells (20736 / 4123 ~ 5 on average, up to 343), not one
cell - which is exactly what an LSH is for and exactly why it cannot be a persistent point id by
itself. Persistence still comes from the registry + lock (measured above: locked routes survive
every flip).

Numeric identity worth recording, not over-reading: `lc_seed_gen.c` builds `seed = (trit << 5) |
bit` with trit in 0..26 (3^3) and bit in 0..31 (2^5), so 864 = 2^5 x 3^3. Since
20736 = 2^8 x 3^4, 864 divides the field exactly 24 times (24 = the cube's rotation group):
`864 x 24 = 20736`. Same 3-smooth family; an identity, not evidence of a shared design.

The `row` / `chain` modes the owner mentioned are not in the LC_tilecube code I can see
(`lc_seed_gen.c` has selftest / bench / benchpure / multidim / gen / hamming); they would have to
come from another source to be checked.

**Lock saturation** - where does churn stop? (box6+HJ+37, 1000 epochs, routes locked on the
epoch-0 tree):

| locked routes | locked edges | share of tree | flips applied / 1000 |
|---|---|---|---|
| 64 | 1,633 | 7.9% | 206 |
| 256 | 3,572 | 17.2% | 225 |
| 1024 | 7,343 | 35.4% | 213 |
| 4096 | 13,143 | 63.4% | 171 |

The churn decays slowly: even at 63.4% locked edges the remaining unlocked part still has cycles
to flip. The hard boundary is 100% locked (no removable edge -> the tree freezes), so the
practical limit is the share of the tree you are willing to lock, not the epoch.

**Onion ball growth** - the size of one "grape bunch" around a root:

| radius | box6 ball | box26 ball |
|---|---|---|
| 0 | 1 | 1 |
| 1 | **7** | **27** |
| 2 | 25 | 125 |
| 4 | 128 | 648 |
| 8 | 704 | 2,312 |
| 16 | 2,880 (13.9%) | 4,752 (22.9%) |
| 32 | 7,488 (36.1%) | 9,360 (45.1%) |
| 64 | 16,704 (80.6%) | 18,576 (89.6%) |
| max (85 / 72) | 20,736 | 20,736 |

The r=1 ball is exactly the owner's 7-cross (6 + centre) on box6 and the 27-cube (26 + centre)
on box26 - the "expand one scale" unit is the first onion layer. Note 20736 = 27 x 768 exactly,
so a 27-cell bunch tiles the field 768 times with no remainder; 7 does not tile it (2962 + 2).

**Order locality** - if weights were baked in tree order, how many 64 B lines does one route touch? (300 routes on the box26 onion tree, mean 55.3 cells per route):

| order | mean lines per route (64 B) | mean pages per route (4 KB) | max lines |
|---|---|---|---|
| identity (natural box index) | 11.3 | 3.9 | 20 |
| stride-37 | 36.0 | 5.2 | 80 |
| onion (BFS) | 52.0 | 3.4 | 130 |
| **snake (DFS)** | **4.8** | **2.8** | **8** |

The two halves of the name do two different jobs: **onion** (BFS) is the growth order - it wins on route length - and **snake** (DFS, each subtree contiguous) is the placement order - it wins on locality by 2.4x over the natural order and 7.5x over stride-37. Baking in BFS order would be a mistake; baking in DFS order is the one that pays. All four orders are permutations (onion verified 20736/20736 distinct; stride is a bijection by gcd(37,20736)=1).

Real-payload check (`bake_order_probe.c`): reorder a real tensor per 20736-byte capo by each order, invert, compare every byte. On `output.weight` of Qwen2.5-0.5B Q8_0 (144,643,072 B, dtype 8, 6975 capos + 9472 tail): identity, stride-37, onion(BFS) and snake(DFS) are all **byte-identical, 0 bad capos**. So the tree order is a valid bake; the locality metric itself is permutation-determined and value-blind, so a real model cannot change it - what the real payload proves is that the bake is exact.

## Row vs chain: address identity vs route identity (`LetterCube Chain.html`)

The LetterCube toy (`I:\tools\ann\experiments\LC_tilecube\LetterCube Chain.html`) has two
modes, and they are exactly the two identities this probe keeps measuring:

- **row** (`rowOf(k,p)`, line 54): every cube in the same row (axis k + the other two
  coordinates) gets the same 4 joint letters and frame letter. A cube's letters are a pure
  function of its POSITION.
- **chain** (`gen(pos, prev, k)` defined at line 57; the inherit branch is line 60): a new cube
  inherits only the axis it moved along from the previous cube; everything else is fresh. A
  cube's letters depend on the PATH taken to it - the HTML itself labels it "ลูปอาจไม่ตรง"
  (loops may not close).

Counted on the 3x3x3 block (3n²(n-1) = 54 adjacent pairs, a snake fill makes 27-1 = 26 steps),
counting a PAIR as consistent when its shared face agrees:

| mode | consistent pairs | why |
|---|---|---|
| row | 54/54 | every axis is position-determined |
| chain | 26/54 guaranteed | only the 26 pairs along the walk inherit; other pairs can match by chance |

The HTML's own counter counts JOINTS, not pairs (5 per pair: 4 mini + 1 frame, `links()` lines
91-93), so it displays 270/270 in row mode. Both numbers are right in their own unit.

Mapping to the field: `tree_at(seed, epoch, pairs)` is row-like - a pure function of its inputs,
proved by identical replay hashes in independent processes - while the route keys are chain-like
(they go stale when the epoch moves, 10-46 of 64 measured, while the END address stays correct).
The registration lesson: persistent data must be registered row-wise (address + registry + lock),
never as a chain of local inheritances.

**What one isometric view actually shows** (owner's count, checked): for an n x n x n block the
view shows `3n^2` mini letters (3 faces x n^2 squares) plus all 3 frame letters - one per axis,
uppercase on the - side and lowercase on the + side (`chS`, line 50) - so `3n^2 + 3`: n=2 gives
12+3 = 15 (the owner's figure), n=3 gives 27+3 = 30. The letters and the cells are different
counts: those `3n^2` squares belong to only `3n^2-3n+1` distinct cells (7 for n=2, 19 for n=3),
because a cell can show up to 3 squares. The frame is always complete in one view (all 3 axes);
the minis are exactly half (12 of 24). Two opposite corner views cover all 24 minis + 3 frame,
so a point's complete 27-letter state needs exactly 2 views.

**Checkpointed replay (LSM: snapshot + log)** - a checkpoint stores everything a reader needs to
continue the exact rng stream (tree, rng state, mover, epoch). Measured on box6+HJ+37, 1000 epochs:

```
full replay 0..1000       : 0.05s  hash c268b0e6d6fa61f7
checkpoint at 500 + resume : 0.02s + 0.03s = 0.05s  hash c268b0e6d6fa61f7
resumed tree == full replay: yes
```

The resumed tree is **bit-identical** to a full replay (same hash as the family run), so a
snapshot is a correct LSM compaction point. Cost is linear (40-55 us/epoch depending on the run),
so at 1000 epochs the timing shows nothing - the win is asymptotic: with a checkpoint every X
epochs any epoch can be answered in at most X epochs of work regardless of how far it is. The
in-memory checkpoint is 2.8 MB (full adjacency); stored packed it is the 82,940 B edge list plus
16 B of rng/mover/epoch. The interval tradeoff was measured separately in
`experiments/checkpoint-2026-12-10/FINDINGS.md` (E = 10000): storage ≈ (E/X) × 81 KiB and replay
≤ X−1 epochs, with X = 500 the point where the whole checkpoint set (~1.6 MB) is noise next to
the 2.77 MB working adjacency while a query still answers in ~13 ms mean / 34 ms worst.

**Delta checkpoint (snapshot + flip log = WAL)** - instead of a full snapshot every X epochs,
keep one snapshot and log each applied flip (2 edges = 16 B, 8 B packed). Measured over epochs
500..1000 on box6+HJ+37:

```
113 flips logged: 1808 B at 16 B/flip
checkpoint + WAL hash c268b0e6d6fa61f7 == full replay c268b0e6d6fa61f7 : yes
per-epoch cost: WAL 3.62 B/epoch vs full snapshot 165.9 B/epoch at X=500
break-even: WAL pays while X < 22937 epochs
```

Below ~23k epochs between compactions the log is cheaper than another snapshot, and it replays
bit-identically because it records the applied flips, not the decisions (no rng needed to read
the tree at an epoch - the full checkpoint keeps rng only to continue the churn).

## The owner's images, read against this


1. **Attractor-field grid** (Grasshopper): circles on a fixed grid sized by distance to
   attractor points, plus a drawn curve. That is the continuous picture of the mover-weighted
   churn: attractor = mover, weight = 1/(d²+1), curve = a route. It also matches memory #8477
   (observer-centric projection): the grid is static, only the sizes are a projection of
   distance.
2. **Spacetime vector field**: a continuous flow field (two spiral sources) sampled onto a
   triangular lattice with marks. Continuous field -> discrete marks on the trihex grid; the
   same shape as HJ/GJ (continuous walk, discrete address) and a direct neighbour of
   `tri_hex_tess` addressing.
3. **Grammar of Ornament interlace**: two square grids overlaid, one rotated 45°, plus its
   mirror variant. This is the axis-union picture in 2D: 4 directions + their rotated copy =
   8. Lift it to 3D and the same interlay produces 6 + 12 + 8 = 26 - the owner's "6+7".
4. **Circle-in-square lattice with black blobs**: every cell holds one inscribed circle (the
   atom); circles touch only across the midpoints of square sides (the gates); the black region
   is the union of tangent circles - a connected set of atoms, i.e. a *thickened subtree*. It is
   the same object as the tree, drawn with width: node = atom, edge = tangency gate. In our field
   a cell is an atom and an edge is a gate; there is no fractional occupancy, the atom is the
   unit.

## Recall after churn (delegated check, `experiments/recall-2026-12-10/`)

64 registered pairs (locked at epoch 0, encoded as direction codes, also registered as bonds) and
64 never-locked control pairs, then 1000 flip epochs:

```
method                                     valid  stale-invalid  misdirected  mean steps
(a) epoch-0 key, locked pairs                64              0            0        273.8
(b) re-route start->end, current tree         64              0            0        273.8
(c) BFS tree + 64 registered bonds            64              0            0          1.0
(a') epoch-0 key, control (never locked)      43             21            0        314.3
(b') re-route, control                       64              0            0        300.6
(c') BFS tree + bonds, control               64              0            0         80.0
```

Invariant checked after every epoch: 1000 checks, 0 violations; locked edges intact 2320/2320.
Refusal reasons measured over 56,503 failed attempts: 56,502 from the distance gate
1/(d²+1), 0 no-candidate, 0 path-too-short, **1 all-path-locked** - churn is gated by distance,
not by locks.

The structural result: **misdirected is 0 everywhere by construction** - a direction code
indexes a node's fixed neighbour list, so a key always replays the same node sequence; churn can
only break a step (INVALID), never deliver the walk to a different node. A route key is
self-verifying. And for locked pairs (a) == (b) exactly, because every edge of the path is locked,
so the unique tree path can never change.

## Honest reading against the goal

- The tree buys a compact, reproducible **route record** (provenance of a walk) at O(pointers)
  instead of O(n), and a lock discipline that keeps registered routes stable under churn. It
  does not speed up reads: reading is direct addressing, the tree is not on the read path.
- The base tree is seeded Kruskal: deterministic but **not uniform** (measured in
  `docs/UST-FLIP-2026-12-08.md`: Wilson is uniform at the noise floor, Kruskal deviates ~6x).

## Next forms to try

1. Checkpointed replay: cache the tree every k epochs, apply the delta - O(Δ) instead of O(epoch x n).
2. Tree over the semantic bucket graph (anchor centroids as nodes) instead of the raw lattice.
3. Tombstone registry: retire locks, replay from the registry.
4. Real payloads: session state cards in the container, recall through registered routes after churn.
5. Decide the step-cost model first (O(1) hop vs distance-proportional), then re-rank the families.

## Repro

```powershell
cd I:\DWGLS-native-fs\experiments\spanning-field-2026-12-10
gcc -O2 -std=gnu11 -I..\..\core -o spanning_field_probe.exe spanning_field_probe.c
.\spanning_field_probe.exe
```
