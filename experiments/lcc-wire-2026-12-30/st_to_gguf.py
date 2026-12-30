"""st_to_gguf.py - minimal safetensors -> GGUF v3 writer (numpy-free).

Purpose: feed a safetensors model into tools/geo_cube_serve.c (which reads
GGUF via core/gguf_reader.h) so the LCC tag rows can enumerate it.
Writes tensors in native dtype (F32=0, F16=1, BF16=30), names mapped
HF/Qwen2 -> GGUF, dims reversed (GGUF order), 32-byte alignment.
Metadata: only general.architecture/name (geo_cube_serve skips KV; llama
would need tokenizer/quantize separately - out of scope here).

Usage: python st_to_gguf.py <in.safetensors> <out.gguf>
"""
import json, struct, sys

ALIGN = 32
TYPE_ID = {'F32': 0, 'F16': 1, 'BF16': 30}

def map_name(n):
    if n == 'model.embed_tokens.weight': return 'token_embd.weight'
    if n == 'model.norm.weight': return 'output_norm.weight'
    if n == 'lm_head.weight': return 'output.weight'
    if n.startswith('model.layers.'):
        rest = n[len('model.layers.'):]
        i, _, tail = rest.partition('.')
        m = {
            'self_attn.q_proj': 'attn_q', 'self_attn.k_proj': 'attn_k',
            'self_attn.v_proj': 'attn_v', 'self_attn.o_proj': 'attn_output',
            'mlp.gate_proj': 'ffn_gate', 'mlp.up_proj': 'ffn_up',
            'mlp.down_proj': 'ffn_down',
            'input_layernorm': 'attn_norm',
            'post_attention_layernorm': 'ffn_norm',
        }
        for k, v in m.items():
            if tail.startswith(k):
                return f'blk.{i}.{v}' + tail[len(k):]
    return n

def gguf_str(s):
    b = s.encode()
    return struct.pack('<Q', len(b)) + b

def main():
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, 'rb') as f:
        n = struct.unpack('<Q', f.read(8))[0]
        hdr = json.loads(f.read(n))
    data_off = 8 + n
    names = [k for k in hdr if k != '__metadata__']
    dtypes = {hdr[k]['dtype'] for k in names}
    print('tensors', len(names), 'dtypes', dtypes,
          'lm_head present:', 'lm_head.weight' in hdr)

    out = bytearray()
    out += b'GGUF' + struct.pack('<IQQ', 3, len(names), 2)
    for k, v in (('general.architecture', 'qwen2'),
                 ('general.name', 'merged-lora-0.5b')):
        out += gguf_str(k) + struct.pack('<I', 8) + gguf_str(v)

    infos = []
    off = 0
    for name in names:
        info = hdr[name]
        size = info['data_offsets'][1] - info['data_offsets'][0]
        nb = map_name(name).encode()
        out += struct.pack('<Q', len(nb)) + nb
        dims = list(reversed(info['shape']))  # GGUF order
        out += struct.pack('<I', len(dims))
        for d in dims: out += struct.pack('<Q', d)
        out += struct.pack('<I', TYPE_ID[info['dtype']])
        out += struct.pack('<Q', off)
        infos.append((name, info['data_offsets']))
        off += size
        off = (off + ALIGN - 1) & ~(ALIGN - 1)

    pad = (ALIGN - len(out) % ALIGN) % ALIGN
    out += b'\x00' * pad
    start_data = len(out)

    with open(src, 'rb') as fi, open(dst, 'wb') as fo:
        fo.write(out)
        for name, (s, e) in infos:
            pos = fo.tell() - start_data
            if pos % ALIGN: fo.write(b'\x00' * (ALIGN - pos % ALIGN))
            fi.seek(data_off + s)
            remaining = e - s
            while remaining:
                chunk = fi.read(min(1 << 20, remaining))
                fo.write(chunk); remaining -= len(chunk)
    import os
    print('wrote', dst, os.path.getsize(dst), 'bytes; data starts at', start_data)

if __name__ == '__main__':
    main()
