"""molab_lora_probe.py - Molab LoRA finetune prep (run ON MOLAB, not local).

Purpose: finetune Qwen2.5-Coder-0.5B (bf16 base already used in lcc-wire)
on the owner's dataset, save a LoRA adapter, then enumerate the touch-map
vs base with safetensors_diff.py (same folder) so the changed tensors are
visible by address/layer before the model goes into the container.

Usage (on Molab, after uploading this file + dataset):
  python molab_lora_probe.py --data finetune_data.jsonl [--steps 200]
Dataset format: one JSON object per line, {"text": "..."} (chat format
{"messages":[{"role":..,"content":..}]} is also accepted if present).

Requires: torch + transformers + peft + datasets. If peft is missing the
script prints the pip install line and exits (install the proper tool,
do not half-workaround). NEVER trains on placeholder data unless
--selftest is passed explicitly (2 tiny inline rows, smoke only).
"""
import argparse, hashlib, json, os, sys

def sha16(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()[:16]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default='finetune_data.jsonl')
    ap.add_argument('--base', default='Qwen/Qwen2.5-Coder-0.5B')
    ap.add_argument('--out', default='./lora_out')
    ap.add_argument('--steps', type=int, default=200)
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()

    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from peft import LoraConfig, get_peft_model
    except ImportError as e:
        print(f"MISSING DEP: {e}")
        print("install on Molab: pip install -U transformers peft datasets accelerate")
        return 2

    print(f"torch={torch.__version__} cuda={torch.cuda.is_available()} "
          f"gpu={torch.cuda.get_device_name(0) if torch.cuda.is_available() else '-'}")

    if args.selftest:
        rows = [{"text": "def add(a, b):\n    return a + b"},
                {"text": "def sub(a, b):\n    return a - b"}]
        print("SELFTEST: 2 inline rows (smoke only, not a real finetune)")
    else:
        if not os.path.exists(args.data):
            print(f"BLOCKER: dataset not found: {args.data}")
            print("expected: jsonl, one {\"text\": ...} per line (owner dataset)")
            return 3
        rows = [json.loads(l) for l in open(args.data, encoding='utf-8') if l.strip()]
        print(f"dataset rows={len(rows)}")

    tok = AutoTokenizer.from_pretrained(args.base)
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        args.base, torch_dtype=torch.bfloat16, device_map='auto')
    lcfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05,
                      target_modules=['q_proj','k_proj','v_proj','o_proj',
                                      'gate_proj','up_proj','down_proj'],
                      task_type='CAUSAL_LM')
    model = get_peft_model(model, lcfg)
    model.print_trainable_parameters()

    texts = []
    for r in rows:
        if 'text' in r: texts.append(r['text'])
        elif 'messages' in r:
            texts.append('\n'.join(m.get('content','') for m in r['messages']))
    import random
    random.Random(42).shuffle(texts)
    print(f"shuffled texts={len(texts)} first_len={len(texts[0]) if texts else 0}")
    opt = torch.optim.AdamW(model.parameters(), lr=1e-4)
    model.train()
    step = 0
    for epoch in range(3):
        for t in texts:
            if step >= args.steps: break
            ids = tok(t, return_tensors='pt', truncation=True, max_length=1024)
            ids = {k: v.to(model.device) for k, v in ids.items()}
            out = model(**ids, labels=ids['input_ids'])
            out.loss.backward()
            opt.step(); opt.zero_grad()
            step += 1
            if step % 20 == 0:
                print(f"step {step} loss {out.loss.item():.4f}")
        if step >= args.steps: break

    os.makedirs(args.out, exist_ok=True)
    model.save_pretrained(args.out)
    merged = model.merge_and_unload()
    merged.save_pretrained(os.path.join(args.out, 'merged'),
                           safe_serialization=True)
    for root, _, files in os.walk(args.out):
        for f in files:
            p = os.path.join(root, f)
            print(f"saved {p} {os.path.getsize(p)}B sha256[:16]={sha16(p)}")
    print("NEXT: diff merged vs base -> python safetensors_diff.py <base.safetensors> <merged/model.safetensors>")
    return 0

if __name__ == '__main__':
    sys.exit(main())
