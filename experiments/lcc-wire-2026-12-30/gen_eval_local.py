"""Generation eval from actual answers: base vs merged, Spark + Ornith.

Same 3 held-out prompts as molab_eval_spark.py (rows 5000/5500/5999 of
finetune_data_qa.jsonl, not in the 600 training samples). Runs llama-completion
(temp 0, 160 tokens, raw [Q]/[A] format = training format), scores each answer:
 - keyword recall: fraction of gold content tokens (len>=3) appearing in output
 - thai_frac: share of Thai chars (style match to the Thai chat corpus)
 - rep: duplicate-line ratio (rambling detector)
Saves gen_eval_results.json next to this script.
"""
import json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).parent
BIN = r"D:/llama/llama.cpp-b13532-src/build-msvc-cuda/bin/llama-completion.exe"
MODELS = [
    ("spark-base",   r"D:/models/Spark-X2.6-1.7B-Q4_K_M.gguf", 99),
    ("spark-merged", r"G:/My Drive/molab-lora-qa/spark_Q4_K_M.gguf", 99),
    ("ornith-base",  r"D:/models/Ornith-1.5-9B-Q4_K_M.gguf", 24),
    ("ornith-merged", r"G:/My Drive/molab-lora-qa/ornith_Q4_K_M.gguf", 24),
]
rows = [json.loads(l)["text"] for l in open(HERE / "finetune_data_qa.jsonl", encoding="utf-8")]
tests = []
for i in (5000, 5500, 5999):
    q, _, a = rows[i].partition("\n[A] ")
    tests.append((i, q + "\n[A] ", a))

def score(out, gold):
    toks = [t.strip("*`#|-,.:()[]\"'") for t in gold.split()]
    toks = [t for t in toks if len(t) >= 3][:40]
    low = out.lower()
    recall = sum(1 for t in toks if t.lower() in low) / max(len(toks), 1)
    thai = sum(1 for c in out if "\u0e00" <= c <= "\u0e7f")
    lines = [l for l in out.splitlines() if l.strip()]
    rep = 1 - len(set(lines)) / max(len(lines), 1)
    return round(recall, 3), round(thai / max(len(out), 1), 3), round(rep, 3)

results = []
for name, path, ngl in MODELS:
    for idx, prompt, gold in tests:
        cmd = [BIN, "-m", path, "-p", prompt, "-n", "160", "--temp", "0",
               "-c", "2048", "-ngl", str(ngl), "--no-display-prompt", "-no-cnv"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        out = (r.stdout or "").strip()
        out = out.split("\n[Q]")[0].strip()[:600]
        rec, thai, rep = score(out, gold[:400])
        results.append({"model": name, "row": idx, "rc": r.returncode,
                        "keyword_recall": rec, "thai_frac": thai, "dup_line_ratio": rep,
                        "out": out})
        print(f"{name} row{idx} rc={r.returncode} recall={rec} thai={thai} rep={rep}")
        print("  OUT:", out[:220].replace("\n", " "))
        sys.stdout.flush()

(HERE / "gen_eval_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
print("\n== summary (mean over 3 prompts) ==")
for name, _, _ in MODELS:
    sel = [r for r in results if r["model"] == name]
    print(name, {k: round(sum(r[k] for r in sel) / len(sel), 3) for k in ("keyword_recall", "thai_frac", "dup_line_ratio")})
