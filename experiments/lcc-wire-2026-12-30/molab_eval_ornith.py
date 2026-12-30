import json, torch
from transformers import AutoTokenizer, AutoModelForCausalLM

rows = [json.loads(l) for l in open('finetune_data_qa.jsonl', encoding='utf-8')]
prompts = [rows[i]['text'] for i in (5000, 5500, 5999)]
tests = []
for t in prompts:
    q, _, a = t.partition('\n[A] ')
    tests.append((q, a[:220]))

def load(path):
    tok = AutoTokenizer.from_pretrained('ornith-ai/Ornith-1.5-9B')
    m = AutoModelForCausalLM.from_pretrained(path, torch_dtype=torch.bfloat16, device_map='auto')
    m.eval()
    return tok, m

for name, path in (('BASE', 'ornith-ai/Ornith-1.5-9B'), ('TUNED', './lora_out_ornith/merged')):
    tok, m = load(path)
    print('=====', name)
    for q, a in tests:
        msgs = [{'role': 'user', 'content': q}]
        try:
            txt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except Exception:
            txt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        ids = tok(txt, return_tensors='pt', truncation=True, max_length=512).to(m.device)
        with torch.no_grad():
            g = m.generate(**ids, max_new_tokens=48, do_sample=False, pad_token_id=tok.pad_token_id)
        print('PROMPT:', q[:110].replace('\n', ' '))
        print('OUT   :', tok.decode(g[0][ids['input_ids'].shape[1]:], skip_special_tokens=True)[:240].replace('\n', ' '))
        print('GOLD  :', a[:160].replace('\n', ' '))
    del m
    torch.cuda.empty_cache()
