"""Dataset v2 for retrain (2026-12-30 loop-fix round).

Changes vs v1 (first-600 shuffled):
- Reserve BEFORE training: 12 generation-eval prompts (5000/5500/5999 kept for
  comparability + 9 new evenly spread) and a PPL reserve (every 20th row from
  600 on, ~270 rows) — all excluded from the train pool.
- Topic balancing: rows mentioning 20736/144 (the attractor topic, ~800 rows)
  are kept at 1-in-3; other rows kept all.
- Short-question upweight: rows whose [Q] is <60 chars are duplicated once
  (teaches short/ambiguous prompt -> direct answer or clarifying reply).
- EOS: handled in molab_lora_generic_v2.py (append eos id per row).

Output: finetune_data_qa_v2.jsonl (train pool), eval_v2_gen12.json (prompts+gold),
eval_v2_heldout.txt / eval_v2_train.txt (PPL corpora; train = evenly 50 of pool).
"""
import json
from pathlib import Path

HERE = Path(__file__).parent
rows = [json.loads(l)["text"] for l in open(HERE / "finetune_data_qa.jsonl", encoding="utf-8")]
assert len(rows) == 6000, len(rows)

GEN12 = [700, 1500, 2000, 3000, 3500, 4000, 4500, 5000, 5200, 5500, 5800, 5999]
PPL_RESERVE = set(range(600, 6000, 20))  # 270 rows, never trained in v2
reserve = set(GEN12) | PPL_RESERVE

def is_attractor(t: str) -> bool:
    return "20736" in t or "144" in t

def qlen(t: str) -> int:
    return len(t.split("\n[A] ")[0])

pool, dropped_attr = [], 0
for i, t in enumerate(rows):
    if i in reserve:
        continue
    if is_attractor(t) and i % 3 != 0:
        dropped_attr += 1
        continue
    pool.append(t)
    if qlen(t) < 60:
        pool.append(t)  # short-question duplicate (x2 weight)

print(f"reserve={len(reserve)} (gen12={len(GEN12)} ppl={len(PPL_RESERVE)}) "
      f"attractor_dropped={dropped_attr} train_pool={len(pool)}")

with open(HERE / "finetune_data_qa_v2.jsonl", "w", encoding="utf-8") as f:
    for t in pool:
        f.write(json.dumps({"text": t}, ensure_ascii=False) + "\n")

gen = []
for i in GEN12:
    q, _, a = rows[i].partition("\n[A] ")
    gen.append({"row": i, "prompt": q + "\n[A] ", "gold": a})
(HERE / "eval_v2_gen12.json").write_text(json.dumps(gen, ensure_ascii=False, indent=1), encoding="utf-8")

held = [rows[i][:1800] for i in sorted(PPL_RESERVE)]
(HERE / "eval_v2_heldout.txt").write_text("\n\n".join(held), encoding="utf-8")
step = len(pool) / 50
train_sample = [pool[int(k * step)][:1800] for k in range(50)]
(HERE / "eval_v2_train.txt").write_text("\n\n".join(train_sample), encoding="utf-8")
print(f"gen12 + heldout({len(held)}) + train corpora written")
