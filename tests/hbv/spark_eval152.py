"""Round152: Spark-X2.6-1.7B with a wide context (-c 131072) fed the FULL files
of the round144-145 set (not the MCP diet), harder cross-file questions.
One question (JPEG q95 behaviour) is still absent from the material on purpose.
"""
import subprocess
import sys

ROOT = "D:/DWGLS-native-fs/tests/hbv"
FILES = ["stack144_lcc_mural144.py", "lcc_pair16.py", "stack144_lcc_mural145_test.py",
         "stack144_lcc_mural144_decoded.txt", "stack144_lcc_mural144_results.json",
         "stack144_lcc_mural144.manifest.json"]

parts = []
total_chars = 0
for fn in FILES:
    text = open(f"{ROOT}/{fn}", encoding="utf-8").read()
    total_chars += len(text)
    parts.append(f"===== FILE: {fn} =====\n{text}")

PROMPT = ("You are given the full text of several files from one project. Answer in English, "
          "short and specific, using ONLY the files below. If something is not in the files, "
          "say \"not in the received material\" instead of guessing.\n\n"
          + "\n\n".join(parts) + """

=== QUESTIONS ===
1. Explain how the pieces fit together: what does stack144_lcc_mural144.py do, how does it use lcc_pair16.py, and what is the manifest for? (4-6 sentences)
2. What is the SENTINEL constant (as a tuple) and what code16 value does encode_components produce for it with S=4, C=256?
3. From the results JSON: how many source chars, lcc cells, and ESC extra cells are there? Do zones_match and lines_match?
4. In stack144_lcc_mural144.py, which function writes the decoded sidecar file, and what is the first line it writes?
5. What happens to the mural if the PNG is re-saved as JPEG quality 95?
6. In lcc_pair16.py, at which line does token_label start, and what does it return for token 52?
""")

print("material chars", total_chars, "approx tokens", (total_chars + 3) // 4)
open("spark_eval152_prompt.txt", "w", encoding="utf-8").write(PROMPT)
r = subprocess.run(
    [r"D:/llama/llama-b13532-cuda13.5/llama-cli.exe",
     "-m", r"D:/models/Spark-X2.6-1.7B-Q4_K_M.gguf",
     "-f", "spark_eval152_prompt.txt", "-n", "1200", "--temp", "0.0", "-c", "131072", "--reasoning", "off"],
    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)
out = r.stdout or ""
open("spark_eval152_raw.txt", "w", encoding="utf-8").write(out)
print("rc", r.returncode, "chars", len(out))
print(out[-7000:])
