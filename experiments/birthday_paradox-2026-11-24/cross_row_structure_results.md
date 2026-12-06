# cross_row_structure_poc — results

Date: 2026-11-29 · script: cross_row_structure_poc.py · raw: cross_row_structure_results.json
Model: Qwen2.5-0.5B-Instruct-Q8_0 (read-only). SVD on weight matrices (rows subsampled to <=2048). Metric: singular-value decay / effective rank vs Gaussian baseline of same shape.

## Effective rank (90% energy) and Gaussian baseline

| tensor | shape (used) | rank@90% | Gaussian@90% | rank@99% | Gaussian@99% | relerr @r=32 | @r=128 |
|---|---|---|---|---|---|---|---|
| blk.0.attn_q | 896x896 | 33 | 457 | 174 | 690 | 0.317 | 0.134 |
| blk.12.attn_q | 896x896 | 274 | 457 | 553 | 690 | 0.789 | 0.528 |
| blk.23.attn_q | 896x896 | 230 | 457 | 505 | 690 | 0.776 | 0.486 |
| blk.0.ffn_up | 2048x896 | 601 | 616 | 834 | 842 | 0.948 | 0.818 |
| blk.12.ffn_up | 2048x896 | 568 | 616 | 822 | 841 | 0.939 | 0.793 |
| blk.23.ffn_gate | 2048x896 | 567 | 616 | 821 | 841 | 0.908 | 0.772 |
| token_embd | 2048x896 | 547 | 616 | 812 | 842 | 0.852 | 0.729 |

## Reading

- blk.0.attn_q is genuinely low-rank (rank@90 = 33 vs Gaussian 457): early attention has strong cross-row structure. Reconstructing at rank 32 costs 32% relative error; rank 128 costs 13%.
- All other tensors (later attention, all ffn, token_embd) have effective rank close to Gaussian of same shape: NO exploitable low-rank/shared-basis structure. token_embd slightly below Gaussian (547 vs 616) but reconstruction still 73% error at rank 128.
- Cross-row structure as a "shorter value representation" is dead except for the first attention layer. Consistent with vector_equation_probe (per-vector white noise) and the compression-trap conclusion: real weights have full entropy; rearrangement/low-rank only helps where training imposed structure (early attention), not generally.
- Not tested: per-head structure, layer-wise shared bases across different tensors, downstream task error.