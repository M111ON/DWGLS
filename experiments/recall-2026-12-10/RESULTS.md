# RECALL probe - REGISTER -> CHURN -> RECALL (2026-12-10)

Question: after churn on the spanning-field tree, what can still be recalled, and how?

Source: `recall_probe.c` (independent copy of the primitives in
`../spanning-field-2026-12-10/spanning_field_probe.c`; that file is not included or edited).
Raw run: `run_output.txt`.

Setup: N = 20736 cells of the 18 x 8 x 144 box, 6-neighbour graph (ring/cube/stack),
seeded Kruskal tree (seed 20261210), 1000 mover-weighted flip epochs, 64 registered
pairs from `rng_seed(99)` (same stream as the spanning-field probe) with their epoch-0
routes locked and encoded as direction codes, the same 64 pairs registered as bonds,
and 64 control pairs from `rng_seed(11)` that are encoded but never locked.

Prior-art verdict: close-but-different - `spanning_field_probe.c` counts stale keys only;
this probe adds the recall table (key / re-route / bonded BFS) and a per-epoch invariant check.

## Measured

```
epoch-0 tree: 20735 edges (need 20735), connected 1, hash 0dac86fc8f1dd95e
register: 64 pairs, routes locked -> 2320 distinct edges (11.2% of the tree)
  epoch-0 keys: mean 273 steps, max 582, encoded 64/64
control (NOT locked): 64 pairs, epoch-0 keys mean 290 steps, max 674, encoded 64/64

churn: 1000 epochs, 211 flips applied (789 epochs refused), hash 0dac86fc8f1dd95e -> 8f3a09a406e8eb6f
  refusal reasons (failed attempts): distance 1/(d^2+1) 56502, no non-tree candidate 0, path<2 0, all path edges locked 1
  tree invariant after every epoch (n-1 edges + connected): 1000 checks, 0 violations
  locked edges still tree edges after churn: 2320/2320

recall table (64 registered pairs; valid = ends at the registered END)
method                                      valid  stale-invalid  misdirected mean steps
(a) epoch-0 route key (locked pairs)           64              0            0      273.8
(b) re-route start->end on current tree        64              0            0      273.8
(c) BFS tree + 64 registered bonds             64              0            0        1.0

control table (64 pairs never locked, no direct bond)
method                                      valid  stale-invalid  misdirected mean steps
(a') epoch-0 route key                         43             21            0      314.3
(b') re-route start->end on current tree       64              0            0      300.6
(c') BFS tree + 64 registered bonds            64              0            0       80.0

(a) key steps walked before the walk broke (invalid keys): mean 0.0
(a') control steps walked before the walk broke (invalid keys): mean 153.5
(b) ends at registered END: 64/64
(c) ends at registered END: 64/64
(c) shortest path used a registered bond: 64/64
(c') control shortest path used a registered bond: 56/64
(a) epoch-0 key still equals the current shortest path: 64/64
verdict: locked keys 64/64 valid; re-route 64/64 and bonded BFS 64/64 reach the registered END.
```

## What it shows

1. **Locked keys do not decay**: (a) 64/64 valid after 1000 epochs; all 2320 locked edges
   are still tree edges. The control keys, over the same churn, decay to 43 valid / 21
   invalid (mean 153.5 steps walked before the break).
2. **The END is the address**: (b) and (c) end at the registered END 64/64, and the BFS
   parents were walked back to the start and checked (not just "a path was found").
3. **Misdirected is measured 0 everywhere.** Reason (structural, not a claim about churn):
   a direction code indexes the node's fixed neighbour list, so a key always replays the
   same node sequence; churn can only remove a step edge (INVALID), never send the walk to
   a different node. The failure mode observed is exactly INVALID.
4. **Locking freezes the path**: (a) and (b) are the same 64/64 paths (mean 273.8 both,
   and the key equals the current shortest path 64/64). Since every edge of the epoch-0
   path is locked and never removed, it remains the unique tree path - re-routing cannot
   differ from the key for locked pairs.
5. **Churn is distance-gated, not lock-gated**: 56502 of 56503 failed flip attempts die at
   the 1/(d^2+1) mover acceptance; only 1 dies because every edge of the candidate path is
   locked (2320/20735 = 11.2% locked).
6. **Bonds are real shortcuts beyond their own pair**: for control pairs (no direct bond),
   BFS with the 64 registered bonds averages 80.0 steps vs 300.6 on the tree alone, and
   56/64 control shortest paths use a registered bond.

Reproduce:

```
gcc -O2 -std=gnu11 -Wall -Wextra -o recall_probe recall_probe.c
./recall_probe
```
