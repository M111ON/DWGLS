"""kv_frames_probe.py - temporal structure of REAL per-token KV frames.

llama_state_seq_get_data (v3) layout: header, then per layer L: K block then V block,
each n_tokens x n_embd_kv x 2 B (F16). A per-token frame = K/V of one token across all layers.
Measures, on consecutive tokens of one turn:
  - equal-byte fraction between consecutive frames (random bytes would be ~0.4%)
  - XOR-delta: changed-nibble share and the per-frame delta cost vs storing frames whole
  - zero-nibble lock: share of zero nibbles per frame and Jaccard of the zero sets
"""
import struct
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else r"build\kvslots\turn4.bin"
N_LAYERS, N_EMBD_KV, N_VAL = 24, 128, 2  # Qwen2.5-0.5B: 24 layers, 2 kv heads x 64
TOK_BYTES = N_LAYERS * 2 * N_EMBD_KV * N_VAL  # 12,288

data = open(PATH, "rb").read()
magic, ver, n_seqs, n_tokens = struct.unpack("<IIII", data[:16])
assert magic == 0xAF143CD8, hex(magic)
header = len(data) - TOK_BYTES * n_tokens
print(f"{PATH}: magic {magic:#x} ver {ver} seqs {n_seqs} tokens {n_tokens} header {header} B")

body = data[header:]
layer_stride = n_tokens * 256 * 2  # K + V per layer, 256 B per token each
assert len(body) == layer_stride * N_LAYERS, (len(body), layer_stride * N_LAYERS)

frames = []
for t in range(n_tokens):
    fr = bytearray()
    for l in range(N_LAYERS):
        base = l * layer_stride
        fr += body[base + t * 256: base + (t + 1) * 256]          # K
        fr += body[base + n_tokens * 256 + t * 256: base + n_tokens * 256 + (t + 1) * 256]  # V
    frames.append(bytes(fr))
assert len(frames[0]) == TOK_BYTES

eq_frac = []
xor_bytes = []
zfrac = []
zjac = []
for t in range(n_tokens - 1):
    a, b = frames[t], frames[t + 1]
    eq_frac.append(sum(1 for x, y in zip(a, b) if x == y) / TOK_BYTES)
    x = bytes(p ^ q for p, q in zip(a, b))
    xor_bytes.append(sum(1 for v in x if v) / TOK_BYTES)
    za = {i for i, v in enumerate(a) if v == 0}
    zb = {i for i, v in enumerate(b) if v == 0}
    zfrac.append(len(za) / TOK_BYTES)
    zjac.append(len(za & zb) / max(1, len(za | zb)))

n = n_tokens - 1
print(f"consecutive frames ({n} pairs):")
print(f"  equal bytes        mean {sum(eq_frac)/n:.4f}  (random ~ {1/256:.4f})")
print(f"  bytes changed      mean {sum(xor_bytes)/n:.4f}")
print(f"  zero bytes/frame   mean {sum(zfrac)/n:.4f}")
print(f"  zero-set Jaccard   mean {sum(zjac)/n:.4f}")

# delta cost: store frame0 whole, then changed byte positions (10b) + value (8b)
changed = sum(int(round(x * TOK_BYTES)) for x in xor_bytes)
whole = n_tokens * TOK_BYTES * 8
delta = TOK_BYTES * 8 + changed * 18
print(f"bits: whole {whole}  base+delta {delta}  ratio {delta / whole:.3f}")

# zero-nibble view (the beam 'lock'): nibble == 0 pattern across frames
nib_frames = []
for fr in frames:
    s = set()
    for i, b in enumerate(fr):
        if b & 0xF == 0:
            s.add(2 * i)
        if b >> 4 == 0:
            s.add(2 * i + 1)
    nib_frames.append(s)
j = [len(nib_frames[t] & nib_frames[t + 1]) / max(1, len(nib_frames[t] | nib_frames[t + 1]))
     for t in range(n)]
inter = set.intersection(*nib_frames[:64])
uni = set.union(*nib_frames[:64])
print(f"zero-nibble lock over first 64 frames: stable {len(inter)}  ever {len(uni)}  "
      f"stability {len(inter)/max(1, len(uni)):.3f}  consecutive Jaccard mean {sum(j)/len(j):.3f}")
