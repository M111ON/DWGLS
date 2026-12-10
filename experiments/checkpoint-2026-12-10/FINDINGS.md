# Checkpoint compaction policy on the 20736 field (2026-12-10)

Question: a checkpoint holds the whole state needed to continue the exact rng
stream (tree adjacency + rng + mover + epoch).  How often should one be taken?
Smaller interval X = less replay work, more storage.

## Setup

- Field graph: box6 + HJ + stride37 on N = 20736 (same family as
  `experiments/spanning-field-2026-12-10/spanning_field_probe.c`; primitives
  copied, that file untouched), 103050 undirected edges, avg degree 9.94.
- Seed 20261210, E = 10000 epochs, no locked edges, mover-weighted flips.
- Checkpoint set: epochs 0, X, 2X, ..., E-X  ->  K = E/X checkpoints.
- Packed checkpoint = 20735 edges x 4 B (2 x uint16) + 16 B state
  (rng 8 + mover 4 + epoch 4) = **82956 B**.
- Working adjacency needed to resume = tdeg + tadj = **2.77 MB** (one copy).
- Tree hash is canonical (per node, higher neighbours sorted), so a packed
  restore with a different adjacency order hashes identically.
- Each resumed hash is compared with the hash recorded at that epoch during
  the single continuous full replay 0..E.  One extra independent check does a
  fresh full replay from epoch 0 for X=1000.

## Measured (one run, gcc -O2, Windows box)

| X | checkpoints | storage (packed MB) | mean replay ep (analytic) | max replay ep (bound) | time/query mean / max (ms) |
|---|---:|---:|---:|---:|---:|
| 100 | 100 | 7.911 | 53.3 (49.5) | 99 (99) | 3.149 / 9.810 |
| 250 | 40 | 3.165 | 117.3 (124.5) | 246 (249) | 6.409 / 16.658 |
| 500 | 20 | 1.582 | 248.9 (249.5) | 492 (499) | 13.265 / 34.417 |
| 1000 | 10 | 0.791 | 540.9 (499.5) | 993 (999) | 28.463 / 62.718 |
| 2500 | 4 | 0.316 | 1208.5 (1249.5) | 2471 (2499) | 73.457 / 212.387 |
| 5000 | 2 | 0.158 | 2406.3 (2499.5) | 4988 (4999) | 134.086 / 400.815 |

Mean/max replay of 100 uniform targets; analytic mean (X-1)/2 and bound X-1 in
parentheses.  Measured epoch cost is ~55 us (build 10000 epochs in ~0.52 s
also gives ~52 us/epoch), so query time ~ replay_epochs x 55 us + ~0.2 ms
unpack.

Verification: all 18 samples (3 per X) print `yes`; the fresh full replay for
X=1000 reproduces the recorded hash `d4bc132704c9060a` at epoch 921.

## Conclusion

**Best interval at this scale: X = 500** (20 checkpoints, 1.58 MB packed,
mean 249 epochs / ~13 ms, worst case 499 epochs / ~34 ms).

Reasoning: storage is 1/X (hyperbolic), latency is X (linear), so the product
is constant and the choice is where marginal value flips.
- 100 -> 500: storage 7.9 -> 1.6 MB (5x less), mean latency 3 -> 13 ms (4x more).
- 500 -> 2500: storage 1.6 -> 0.32 MB (only 1.3 MB saved), mean latency
  13 -> 73 ms and worst case 34 -> 212 ms (5x more).
Below ~2 MB the checkpoint set is in the noise next to the 2.77 MB working
adjacency, so further storage savings are not worth the latency.  X=500 is the
smallest interval that is already negligible in storage; pick X=250 (~6 ms,
3.2 MB) if query latency matters more, X=1000 (~28 ms, 0.8 MB) if storage does.

Formula: **storage ~ (E/X) x 82956 B = (E/X) x 81 KiB**, **replay <= X-1
epochs (mean (X-1)/2)**, **query time ~ replay_epochs x 55 us + unpack**.

Build/run: `gcc -O2 -std=gnu11 -I../../core -o checkpoint_probe checkpoint_probe.c && ./checkpoint_probe`
