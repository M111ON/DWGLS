#!/usr/bin/env python3
"""Tiny random F16 llama-arch GGUF for bridge ring-path testing.
Deterministic weights (seed 42). Same file fed to plain llama load and,
after --ring16 packing, to tesspack_bridge; generated tokens must match.
Run: python make_tiny_f16.py [out.gguf]
"""
import sys
import numpy as np
sys.path.insert(0, r"D:/llama/llama.cpp-b13532-src/gguf-py")
from gguf import GGUFWriter

OUT = sys.argv[1] if len(sys.argv) > 1 else "tiny_f16.gguf"
H, LAYERS, HEADS, KV, FF, VOCAB, CTX = 128, 2, 4, 2, 256, 512, 512
HEAD_DIM = H // HEADS
rng = np.random.default_rng(42)

def r(*shape):
    return (rng.standard_normal(shape) * 0.05).astype(np.float16)

w = GGUFWriter(OUT, "llama")
w.add_name("tiny-f16-ringtest")
w.add_context_length(CTX)
w.add_embedding_length(H)
w.add_block_count(LAYERS)
w.add_feed_forward_length(FF)
w.add_head_count(HEADS)
w.add_head_count_kv(KV)
w.add_layer_norm_rms_eps(1e-5)
w.add_rope_freq_base(10000.0)
w.add_vocab_size(VOCAB)
w.add_tokenizer_model("llama")
tokens = ["<unk>", "<s>", "</s>", "\n"] + [f"<0x{i:02X}>" for i in range(256)] + [f"t{i}" for i in range(VOCAB - 260)]
w.add_tokenizer_pre("default")
w.add_token_list(tokens)
w.add_token_scores([-0.001 * i for i in range(VOCAB)])
w.add_token_types([2, 3, 3, 1] + [6] * 256 + [1] * (VOCAB - 260))
w.add_bos_token_id(1)
w.add_eos_token_id(2)
w.add_unk_token_id(0)

w.add_tensor("token_embd.weight", r(VOCAB, H))
w.add_tensor("output_norm.weight", np.ones(H, dtype=np.float32))
w.add_tensor("output.weight", r(VOCAB, H))
for i in range(LAYERS):
    p = f"blk.{i}."
    w.add_tensor(p + "attn_norm.weight", np.ones(H, dtype=np.float32))
    w.add_tensor(p + "attn_q.weight", r(HEADS * HEAD_DIM, H))
    w.add_tensor(p + "attn_k.weight", r(KV * HEAD_DIM, H))
    w.add_tensor(p + "attn_v.weight", r(KV * HEAD_DIM, H))
    w.add_tensor(p + "attn_output.weight", r(H, HEADS * HEAD_DIM))
    w.add_tensor(p + "ffn_norm.weight", np.ones(H, dtype=np.float32))
    w.add_tensor(p + "ffn_gate.weight", r(FF, H))
    w.add_tensor(p + "ffn_up.weight", r(FF, H))
    w.add_tensor(p + "ffn_down.weight", r(H, FF))

w.write_header_to_file()
w.write_kv_data_to_file()
w.write_tensors_to_file()
w.close()
print(f"wrote {OUT}")
