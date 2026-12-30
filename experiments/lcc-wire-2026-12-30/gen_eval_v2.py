"""Generation eval v2: 12 held-out prompts (eval_v2_gen12.json, reserved
before v2 training) x given models, raw [Q]/[A] mode via llama-completion
-no-cnv temp 0 (same settings as gen_eval_local.py for comparability).
Usage: python gen_eval_v2.py <label|path|ngl> [<label|path|ngl> ...]
Writes gen_eval_v2_results.json (append-safe: one file per run label set).
"""
import json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).parent
BIN = r"D:/llama/llama.cpp-b13532-src/build-msvc-cuda/bin/llama-completion.exe"
tests = json.loads((HERE / "eval_v2_gen12.json").read_text(encoding="utf-8"))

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
for spec in sys.argv[1:]:
    label, path, ngl = spec.split("|")
    for t in tests:
        cmd = [BIN, "-m", path, "-p", t["prompt"], "-n", "160", "--temp", "0",
               "-c", "2048", "-ngl", ngl, "--no-display-prompt", "-no-cnv"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        out = (r.stdout or "").strip().split("\n[Q]")[0].strip()[:600]
        rec, thai, rep = score(out, t["gold"][:400])
        results.append({"model": label, "row": t["row"], "rc": r.returncode,
                        "keyword_recall": rec, "thai_frac": thai, "dup_line_ratio": rep, "out": out})
        print(f"{label} row{t['row']} rc={r.returncode} recall={rec} thai={thai} rep={rep}", flush=True)
        print("  OUT:", out[:200].replace("\n", " "), flush=True)

out_path = HERE / "gen_eval_v2_results.json"
prev = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else []
prev = [r for r in prev if r["model"] not in {r["model"] for r in results}]
out_path.write_text(json.dumps(prev + results, ensure_ascii=False, indent=1), encoding="utf-8")
print("\n== summary ==")
for spec in sys.argv[1:]:
    label = spec.split("|")[0]
    sel = [r for r in results if r["model"] == label]
    print(label, {k: round(sum(r[k] for r in sel) / len(sel), 3) for k in ("keyword_recall", "thai_frac", "dup_line_ratio")})
