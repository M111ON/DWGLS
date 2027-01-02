# Line-2 int16-frame + per-kind gains ledger (generated)

## Part 1: int16 stream frame (Qwen blk.0.ffn_gate rendered stream)
samples=4194304 stream_bytes=8388608

| variant | clipped | total B (stream+side) | MAE |
|---|---|---|---|
| A batch-p90 int16 | 480192 | 8912908 | 769.269 |
| B causal-mult k=2.25 int16 | 167330 | 9579475 | 85.383 |
| B causal-mult k=2.5 int16 | 303165 | 9289092 | 265.060 |
| C causal-add k=2.25 int16 | 465309 | 9540264 | 320.290 |

Compare int32-frame round (LINE2-VARIANTS-LEDGER.md): A side
524,300 B MAE 0.034; C MAE 0.067. Int16 frame is where taming
pays (magnitude caps), untriggered values may clip.

## Part 2: gain fix by tensor kind (262144-code samples)

| sample | corr | meanabs_in | MAE | global-a | per-code-a | per-ring-a |
|---|---|---|---|---|---|---|
| qwen blk.0.ffn_gate | 0.7420 | 188.9 | 16251.2 | 215.5 | 211.4 | 207.4 |
| qwen blk.0.attn_q | 0.5533 | 85.6 | 15911.0 | 107.2 | 101.3 | 99.6 |
| qwen token_embd | 0.7621 | 789.8 | 15804.7 | 897.8 | 882.3 | 865.4 |
| nomic token_embd | 0.7656 | 1193.2 | 15575.2 | 1345.4 | 1322.3 | 1299.8 |

## Reading
- Global/per-code/per-ring gains: what one extra variable buys
  per tensor kind (embedding rows expected weakest).
- Probe only; engine integration pending owner split choice.
