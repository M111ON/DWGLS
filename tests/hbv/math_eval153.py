"""Round153b: math mini-test, Spark-X2.6-1.7B vs LFM2.5-8B-A1B, same 9 problems.
Expected values are computed here from the expressions themselves.
"""
import subprocess

PROBLEMS = [
    ("184 * 37", 184 * 37),
    ("9579 mod 144", 9579 % 144),
    ("((17*4)+1)*256+0", ((17 * 4) + 1) * 256 + 0),
    ("ceil(9902/32)", -(-9902 // 32)),
    ("71574 / 9742, rounded to 2 decimal places", round(71574 / 9742, 2)),
    ("144 * 144", 144 * 144),
    ("63 - 51", 63 - 51),
    ("((63*4)+3)*256+255", ((63 * 4) + 3) * 256 + 255),
    ("4096 - 20736", 4096 - 20736),
]
qs = "\n".join(f"{i+1}. Calculate: {p}" for i, (p, _e) in enumerate(PROBLEMS))
PROMPT = ("Answer with only a numbered list of the numeric answers, nothing else.\n" + qs)
print("EXPECTED:", [(p, e) for p, e in PROBLEMS])

def run(name, exe_args, wrapped=False):
    if wrapped:
        txt = ("<|startoftext|><|im_start|>system\nYou are a helpful assistant trained by Liquid AI.<|im_end|>\n"
               "<|im_start|>user\n" + PROMPT + "<|im_end|>\n<|im_start|>assistant\n")
        open(f"math_{name}.txt", "w", encoding="utf-8").write(txt)
        args = exe_args + ["-f", f"math_{name}.txt"]
    else:
        args = exe_args + ["-p", PROMPT]
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    out = r.stdout or ""
    open(f"math_eval153_{name}_raw.txt", "w", encoding="utf-8").write(out)
    tail = out[-2500:]
    print(f"\n===== {name} rc={r.returncode} =====\n{tail}")
    return out

base = ["--temp", "0.0", "-c", "8192", "--reasoning", "off", "-n", "400"]
run("spark", [r"D:/llama/llama-b13532-cuda13.5/llama-cli.exe", "-m", r"D:/models/Spark-X2.6-1.7B-Q4_K_M.gguf"] + base)
lfm_base = [a if a != "--reasoning" else "--reasoning-budget" for a in base]
lfm_base = ["0" if a == "off" else a for a in lfm_base]
run("lfm", [r"D:/llama/llama-b13532-cuda13.5/llama-cli.exe", "-m", r"D:/models/LFM2.5-8B-A1B-Q4_K_M.gguf"] + lfm_base, wrapped=True)
