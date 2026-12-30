"""merge_lora_st.py - numpy merge of a PEFT LoRA adapter into a safetensors HF model.

Generic across models: reads base shard index (model.safetensors.index.json or
single model.safetensors), reads adapter safetensors, maps adapter key
`base_model.model.<orig>.lora_A.weight` -> base tensor `<orig>.weight`.
Delta = (alpha/r) * (B @ A) in float32, added to base, rounded to base dtype
(bf16 round-to-nearest-even or f32 kept). Non-LoRA tensors are byte-copied.
Copies non-weight files (config/tokenizer) to out-dir for conversion.

Usage: python merge_lora_st.py --base-dir <hf snapshot> --adapter <adapter.safetensors> --out-dir <dir> [--alpha 32] [--r 16]
"""
import argparse, json, os, shutil, struct, sys
import numpy as np

def read_header(path):
    with open(path, 'rb') as f:
        n = struct.unpack('<Q', f.read(8))[0]
        hdr = json.loads(f.read(n))
        return hdr, 8 + n

def to_f32(raw, dtype):
    if dtype == 'BF16':
        u = np.frombuffer(raw, dtype='<u2').astype('<u4') << 16
        return u.view('<f4').astype('<f4')
    if dtype == 'F32':
        return np.frombuffer(raw, dtype='<f4').astype('<f4')
    if dtype == 'F16':
        return np.frombuffer(raw, dtype='<f2').astype('<f4')
    raise ValueError(dtype)

def from_f32(arr, dtype):
    arr = arr.astype('<f4')
    if dtype == 'BF16':
        u = arr.view('<u4').astype('<u4')
        rounded = (u + 0x7FFF + ((u >> 16) & 1)).astype('<u4')
        return (rounded >> 16).astype('<u2').tobytes()
    if dtype == 'F32':
        return arr.tobytes()
    if dtype == 'F16':
        return arr.astype('<f2').tobytes()
    raise ValueError(dtype)

def copy_bytes(path, off, size, fo):
    with open(path, 'rb') as f:
        f.seek(off)
        rem = size
        while rem:
            d = f.read(min(1 << 24, rem))
            if not d: raise IOError('short read ' + path)
            fo.write(d); rem -= len(d)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base-dir', required=True)
    ap.add_argument('--adapter', required=True)
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--alpha', type=float, default=32.0)
    ap.add_argument('--r', type=float, default=16.0)
    args = ap.parse_args()
    scale = args.alpha / args.r

    adh, aoff = read_header(args.adapter)
    # collect adapter pairs
    pairs = {}
    for k, info in adh.items():
        if k == '__metadata__': continue
        if 'lora_A' in k: role, bn = 'A', k
        elif 'lora_B' in k: role, bn = 'B', k
        else: continue
        for pat in ('.lora_A.default.weight', '.lora_B.default.weight', '.lora_A.weight', '.lora_B.weight'):
            if bn.endswith(pat):
                bn = bn[:-len(pat)] + '.weight'; break
        if bn.startswith('base_model.model.'):
            bn = bn[len('base_model.model.'):]
        pairs.setdefault(bn, {})[role] = (k, info)
    incomplete = [b for b, d in pairs.items() if 'A' not in d or 'B' not in d]
    if incomplete: print('INCOMPLETE pairs:', incomplete[:5], len(incomplete))
    print('adapter pairs:', len(pairs))

    idx_path = os.path.join(args.base_dir, 'model.safetensors.index.json')
    if os.path.exists(idx_path):
        idx = json.load(open(idx_path))
        wmap = idx['weight_map']
        shards = sorted(set(wmap.values()))
    else:
        wmap = None; shards = ['model.safetensors']

    # alias adapter names to base names when the LM lives under model.language_model.*
    all_base = set(wmap.keys()) if wmap is not None else set()
    if not all_base:
        with open(os.path.join(args.base_dir, shards[0]), 'rb') as f:
            n = struct.unpack('<Q', f.read(8))[0]
            all_base = set(json.loads(f.read(n)).keys())
    realias = {}
    for bn in list(pairs):
        target = bn
        if bn not in all_base and bn.startswith('model.layers.'):
            cand = 'model.language_model.' + bn[len('model.'):]
            if cand in all_base: target = cand
        if target != bn:
            realias[target] = pairs.pop(bn)
            print('alias', bn, '->', target)
    pairs.update(realias)

    os.makedirs(args.out_dir, exist_ok=True)
    # copy non-weight files (config, tokenizer, generation config, remote code, etc.)
    for f in os.listdir(args.base_dir):
        src = os.path.join(args.base_dir, f)
        if not os.path.isfile(src): continue
        if f.endswith('.safetensors') or f in ('model.safetensors.index.json',): continue
        if f.endswith('.py') or f in ('chat_template.jinja',): continue  # skip custom code
        try:
            shutil.copyfile(src, os.path.join(args.out_dir, f))
        except Exception as e:
            print('copy skip', f, e)

    patched = 0; missing = []
    for shard in shards:
        src = os.path.join(args.base_dir, shard)
        bh, boff = read_header(src)
        names = [k for k in bh if k != '__metadata__']
        out_names = []
        for nm in names:
            if nm in pairs: out_names.append(nm)
        # process this shard: patch matched tensors into a copy, then rename
        dst = os.path.join(args.out_dir, shard)
        shutil.copyfile(src, dst)
        with open(src, 'rb') as fi, open(dst, 'r+b') as fo:
            for nm in out_names:
                info = bh[nm]
                s, e = info['data_offsets']
                fi.seek(boff + s); raw = fi.read(e - s)
                W = to_f32(raw, info['dtype']).reshape(info['shape'])
                for role in ('A', 'B'):
                    ak, ainfo = pairs[nm][role]
                    as_, ae = ainfo['data_offsets']
                    with open(args.adapter, 'rb') as fa:
                        fa.seek(aoff + as_); araw = fa.read(ae - as_)
                    arr = to_f32(araw, ainfo['dtype']).reshape(ainfo['shape'])
                    if role == 'A': A = arr
                    else: B = arr
                delta = scale * (B.astype('<f4') @ A.astype('<f4'))
                merged = (W + delta.astype('<f4')).astype('<f4')
                out = from_f32(merged, info['dtype'])
                assert len(out) == e - s, (nm, len(out), e - s)
                fo.seek(boff + s); fo.write(out)
                patched += 1
        print('shard', shard, 'patched', len(out_names), 'of', len(names), flush=True)
    missing = [b for b in pairs if wmap is not None and b not in wmap]
    if wmap is None:
        # single shard: verify by header names
        bh, _ = read_header(os.path.join(args.base_dir, shards[0]))
        missing = [b for b in pairs if b not in bh]
    print('patched total', patched, 'missing base tensors for adapter pairs:', len(missing), missing[:5])
    if wmap is not None:
        shutil.copyfile(idx_path, os.path.join(args.out_dir, 'model.safetensors.index.json'))
    print('done ->', args.out_dir)

if __name__ == '__main__':
    main()
