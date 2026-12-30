"""Held-out eval corpora for Spark/Ornith LoRA QA run (2026-12-30).

Training used the first 600 rows of finetune_data_qa.jsonl (600 steps, batch 1).
Held-out = rows[600:] (never trained). Sample evenly (deterministic stride),
truncate each text to 1800 chars, join with blank line -> plain corpus for
llama-perplexity (same bytes scored by base and merged, full-text PPL).
"""
import json
from pathlib import Path

HERE = Path(__file__).parent
rows = [json.loads(l)["text"] for l in open(HERE / "finetune_data_qa.jsonl", encoding="utf-8")]
train, held = rows[:600], rows[600:]
print(f"total={len(rows)} train_pool={len(train)} heldout_pool={len(held)}")


def evenly(pool, n):
    if len(pool) <= n:
        return list(pool)
    step = len(pool) / n
    return [pool[int(i * step)] for i in range(n)]


def write(name, texts):
    body = "\n\n".join(t[:1800] for t in texts)
    (HERE / name).write_text(body, encoding="utf-8")
    print(f"{name}: {len(texts)} docs, {len(body)} chars")


write("eval_heldout.txt", evenly(held, 200))
write("eval_train.txt", evenly(train, 50))
