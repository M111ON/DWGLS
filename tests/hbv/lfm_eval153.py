"""Round153: LFM2.5-8B-A1B on the exact round152 prompt (same 6 questions,
same full-file material), wrapped in the Liquid AI ChatML template owner gave.
Copied from Aventador F:\\model (no trailing s) to D:/models locally first.
"""
import subprocess

prompt = open("spark_eval152_prompt.txt", encoding="utf-8").read()
wrapped = ("<|startoftext|><|im_start|>system\n"
            "You are a helpful assistant trained by Liquid AI.<|im_end|>\n"
            "<|im_start|>user\n" + prompt + "<|im_end|>\n"
            "<|im_start|>assistant\n")
open("lfm_eval153_wrapped.txt", "w", encoding="utf-8").write(wrapped)
print("wrapped chars", len(wrapped))

r = subprocess.run(
    [r"D:/llama/llama-b13532-cuda13.5/llama-cli.exe",
     "-m", r"D:/models/LFM2.5-8B-A1B-Q4_K_M.gguf",
     "-f", "lfm_eval153_wrapped.txt", "-n", "2500", "--temp", "0.0",
     "-c", "65536", "--reasoning-budget", "0"],
    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)
out = r.stdout or ""
open("lfm_eval153_raw.txt", "w", encoding="utf-8").write(out)
print("rc", r.returncode, "chars", len(out))
print(out[-8000:])
