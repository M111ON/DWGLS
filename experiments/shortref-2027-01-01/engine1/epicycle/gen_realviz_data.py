"""Generate realcodes.js for EPICYCLE-CARVE-VIZ.html: Qwen0.5B
blk.0.ffn_gate + token_embd ch0 values as (a) 512 blocks of 8 and
(b) flat stream of 32768 values (4096 codes x 8) for variable-L chunking.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from checklist_round2_probe import sample_wave  # noqa: E402

QWEN = r"D:\models\qwen2.5-0.5b-instruct-q8_0.gguf"
N = 512
NC_FLAT = 4096


def rows(wave):
    return [[int(v) for v in row] for row in wave[:N, :, 0].tolist()]


def main():
    fw = sample_wave(QWEN, "blk.0.ffn_gate.weight")
    ew = sample_wave(QWEN, "token_embd.weight")
    ffn = rows(fw)
    emb = rows(ew)
    ffn_flat = [int(v) for v in fw[:NC_FLAT, :, 0].reshape(-1).tolist()]
    emb_flat = [int(v) for v in ew[:NC_FLAT, :, 0].reshape(-1).tolist()]
    with open(os.path.join(HERE, "realcodes.js"), "w", encoding="utf-8") as f:
        f.write("window.REAL_FFN = ")
        f.write(repr(ffn))
        f.write(";\nwindow.REAL_EMB = ")
        f.write(repr(emb))
        f.write(";\nwindow.REAL_FFN_FLAT = ")
        f.write(repr(ffn_flat))
        f.write(";\nwindow.REAL_EMB_FLAT = ")
        f.write(repr(emb_flat))
        f.write(";\n")
    print(f"realcodes.js: FFN {len(ffn)}x8 + flat {len(ffn_flat)}, "
          f"EMB {len(emb)}x8 + flat {len(emb_flat)}", flush=True)


if __name__ == "__main__":
    main()
