# Write-back generation smoke ledger (generated)

Tensor spliced: blk.0.ffn_gate.weight ne=4358144 codes=544768. Prompt: 'The capital of France is', temp 0, n=24, CPU.
Value MAE vs original dequant: R8=0.0054 R8S4=0.0027 (mean|v|=0.0102)

## Generated continuations (after prompt)
- orig: 'Paris.\n\n[ Prompt: 312.4 t/s | Generation: 101.3 t/s ]\n\n\nExiting...'
- WB-R8 (rings1-8 angle+alpha): 'Paris.\n\n[ Prompt: 399.5 t/s | Generation: 121.2 t/s ]\n\n\nExiting...'
- WB-R8S4 (+slide q4): 'Paris.\n\n[ Prompt: 385.3 t/s | Generation: 119.6 t/s ]\n\n\nExiting...'

## Reading
- Exact text match vs orig is the end-to-end arbiter.
- Spliced GGUFs deleted after run; rerun reproduces.
