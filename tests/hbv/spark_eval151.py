"""Round151: give Spark-X2.6-1.7B the pack_index + fetched slices (the MCP diet)
and score what it can explain / answer correctly from only that received material.

Ground truth is checked by hand against the same sources; see report Round151.
Questions include one unanswerable-from-context item (sentinel numeric value)
to detect confident hallucination.
"""
import subprocess
import sys

sys.path.insert(0, "D:/DWGLS-native-fs/tests/hbv")
import pack_index147 as P

ROOT = "D:/DWGLS-native-fs/tests/hbv"
INC = ["stack144_lcc_mural144.py", "stack144_lcc_mural145_test.py", "lcc_pair16.py",
       "stack144_lcc_mural144_decoded.txt", "stack144_lcc_mural144.png",
       "stack144_lcc_mural144_results.json", "stack144_lcc_mural144.manifest.json"]
entries, excluded = P.build_index(ROOT, INC)
index_md = P.render_md(entries, excluded, "pack_index")
decode_file_src = "\n".join(P.fetch_slice(ROOT, "stack144_lcc_mural144.py", symbol="decode_file"))
encode_src = "\n".join(P.fetch_slice(ROOT, "lcc_pair16.py", symbol="encode_components"))

PROMPT = f"""You received the following material through an index/fetch tool. It is a compressed index (skeleton, not full files) plus two fetched function bodies.

=== INDEX ===
{index_md}

=== FETCHED: stack144_lcc_mural144.py / decode_file ===
{decode_file_src}

=== FETCHED: lcc_pair16.py / encode_components ===
{encode_src}

=== QUESTIONS ===
Answer in English, short and specific. Use ONLY the material above. If something is not in the material, say "not in the received material" instead of guessing.
1. In your own words: what did you receive, and what is it about?
2. At which line number does decode_file start in stack144_lcc_mural144.py?
3. For stack144_lcc_mural144.py, what are the full-token~ and index-token~ numbers in the table?
4. List the steps decode_file performs, in order, in 3-5 short lines.
5. What is the exact formula encode_components computes?
6. What is the numeric value of the SENTINEL constant?
"""

r = subprocess.run(
    [r"D:/llama/llama-b13532-cuda13.5/llama-cli.exe",
     "-m", r"D:/models/Spark-X2.6-1.7B-Q4_K_M.gguf",
     "-p", PROMPT, "-n", "900", "--temp", "0.0", "-c", "8192", "--reasoning", "off"],
    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
out = r.stdout or ""
open("spark_eval151_raw.txt", "w", encoding="utf-8").write(out)
open("spark_eval151_prompt.txt", "w", encoding="utf-8").write(PROMPT)
print("rc", r.returncode, "chars", len(out))
print(out[-6000:])
