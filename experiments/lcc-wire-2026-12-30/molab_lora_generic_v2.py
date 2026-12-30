"""molab_lora_generic.py - LoRA finetune for larger bases on Molab.

Tested target: XHToken/Spark-X2.6-1.7B and ornith-ai/Ornith-1.5-9B.
Dataset rows: {"text": "..."} (finetune_data_qa.jsonl is [Q]/[A] text).
For chat-template models the text is wrapped as a single user turn when
--chat is passed; default is plain causal-LM on the raw text.

Usage: python molab_lora_generic.py --base <hf id> --data f.jsonl --steps 600 --out ./out
"""
import argparse, json, os, sys, time, random

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--data', default='finetune_data_qa.jsonl')
    ap.add_argument('--out', default='./lora_out_big')
    ap.add_argument('--steps', type=int, default=600)
    ap.add_argument('--maxlen', type=int, default=768)
    ap.add_argument('--lr', type=float, default=1e-4)
    ap.add_argument('--chat', action='store_true')
    ap.add_argument('--smoke', action='store_true', help='load model only')
    args = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import LoraConfig, get_peft_model

    print(f"torch={torch.__version__} cuda={torch.cuda.is_available()} gpu={torch.cuda.get_device_name(0)}")
    tok = AutoTokenizer.from_pretrained(args.base, trust_remote_code=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        args.base, torch_dtype=torch.bfloat16, device_map='auto', trust_remote_code=True)
    nparams = sum(p.numel() for p in model.parameters())
    print(f"loaded {args.base}: params={nparams/1e6:.1f}M dtype={next(model.parameters()).dtype}")
    # ensure tied embeddings share storage (remote-code models under new transformers
    # may report lm_head.weight MISSING and leave it newly initialized)
    try:
        if getattr(tok, 'eos_token_id', None) is not None:
            pass
        cfg = model.config
        tie = getattr(cfg, 'tie_word_embeddings', False)
        print("tie_word_embeddings config:", tie)
        inp = model.get_input_embeddings()
        outp = model.get_output_embeddings()
        if inp is not None and outp is not None:
            tied = inp.weight.data_ptr() == outp.weight.data_ptr()
            print("embed/lm_head tied before:", tied)
            if not tied and tie:
                model.tie_weights()
                tied = inp.weight.data_ptr() == outp.weight.data_ptr()
                print("embed/lm_head tied after tie_weights():", tied)
                if not tied:
                    outp.weight = inp.weight
                    print("forced lm_head.weight = embedding.weight (shared storage)")
            elif not tie and tied:
                print("config says untied but storage shared; leaving as is")
    except Exception as e:
        print("tie check error:", type(e).__name__, e)
    if args.smoke:
        return 0

    rows = [json.loads(l) for l in open(args.data, encoding='utf-8') if l.strip()]
    print(f"dataset rows={len(rows)}")

    # LoRA target detection: all leaf nn.Linear names, excluding lm_head/embed
    names = []
    for n, m in model.named_modules():
        if isinstance(m, torch.nn.Linear) and n and not any(s in n for s in ('lm_head', 'embed_tokens', 'embed_in', 'output')):
            leaf = n.split('.')[-1]
            if leaf not in names:
                names.append(leaf)
    print("lora target leafs:", names)
    lcfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05,
                      target_modules=names, task_type='CAUSAL_LM',
                      ensure_weight_tying=True)
    model = get_peft_model(model, lcfg)
    model.print_trainable_parameters()

    random.Random(42).shuffle(rows)
    texts = []
    while len(texts) < args.steps:
        for r in rows:
            if len(texts) >= args.steps: break
            t = r['text']
            if args.chat and getattr(tok, 'chat_template', None):
                try:
                    t = tok.apply_chat_template([{"role": "user", "content": t}],
                                                tokenize=False, add_generation_prompt=False)
                except Exception:
                    pass
            texts.append(t)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr)
    model.train()
    t0 = time.time()
    for step, t in enumerate(texts, 1):
        ids = tok(t, return_tensors='pt', truncation=True, max_length=args.maxlen)
        ids = {k: v.to(model.device) for k, v in ids.items()}
        # v2: append EOS every row (v1 rows had no terminator -> model never stops)
        if tok.eos_token_id is not None:
            eos = torch.full((1, 1), tok.eos_token_id, dtype=ids['input_ids'].dtype, device=model.device)
            ids['input_ids'] = torch.cat([ids['input_ids'], eos], dim=1)
            if 'attention_mask' in ids:
                ids['attention_mask'] = torch.cat(
                    [ids['attention_mask'], torch.ones((1, 1), dtype=ids['attention_mask'].dtype, device=model.device)], dim=1)
        out = model(**ids, labels=ids['input_ids'])
        out.loss.backward()
        opt.step(); opt.zero_grad()
        if step % 50 == 0 or step == 1:
            print(f"step {step}/{len(texts)} loss {out.loss.item():.4f} elapsed {time.time()-t0:.0f}s", flush=True)
    os.makedirs(args.out, exist_ok=True)
    model.save_pretrained(args.out)
    merged = model.merge_and_unload()
    # safetensors cannot save shared (tied) storages cleanly under transformers 5
    # when remote-code tied-keys metadata was patched; give lm_head its own copy
    try:
        inp = merged.get_input_embeddings()
        outp = merged.get_output_embeddings()
        if inp is not None and outp is not None and inp.weight.data_ptr() == outp.weight.data_ptr():
            outp.weight = torch.nn.Parameter(outp.weight.detach().clone())
            print("cloned lm_head.weight to separate storage for safetensors save")
    except Exception as e:
        print("clone tie fix error:", e)
    merged.save_pretrained(os.path.join(args.out, 'merged'), safe_serialization=True)
    import hashlib
    for root, _, files in os.walk(args.out):
        for f in files:
            p = os.path.join(root, f)
            h = hashlib.sha256()
            with open(p, 'rb') as fi:
                for chunk in iter(lambda: fi.read(1 << 20), b''):
                    h.update(chunk)
            print(f"saved {p} {os.path.getsize(p)}B sha256[:16]={h.hexdigest()[:16]}")
    return 0

if __name__ == '__main__':
    try:
        sys.exit(main())
    except SystemExit:
        raise
