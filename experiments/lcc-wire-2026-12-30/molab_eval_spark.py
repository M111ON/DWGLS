import json, sys, torch, glob
from transformers import AutoTokenizer, AutoModelForCausalLM

def patch_spark_modeling_dir(d):
    for p in glob.glob(d + '/**/modeling_spark.py', recursive=True):
        s = open(p).read()
        s = s.replace('_tied_weights_keys = ["lm_head.weight"]', '_tied_weights_keys = {}')
        s = s.replace('"input_embeds": inputs_embeds', '"inputs_embeds": inputs_embeds')
        s = s.replace('                "cache_position": cache_position,\n', '')
        open(p, 'w').write(s)

# patch cached remote for base
patch_spark_modeling_dir('/home/marimo/.cache/huggingface/modules/transformers_modules')
# patch merged dir copy
patch_spark_modeling_dir('./lora_out_spark/merged')

rows = [json.loads(l) for l in open('finetune_data_qa.jsonl', encoding='utf-8')]
# tail rows were not among the first 600 shuffled samples used for training
prompts = [rows[i]['text'] for i in (5000, 5500, 5999)]
# keep only the [Q] line as prompt and the [A] start
tests = []
for t in prompts:
    q, _, a = t.partition('\n[A] ')
    tests.append((q + '\n[A] ', a[:260]))

def load(path):
    tok = AutoTokenizer.from_pretrained('XHToken/Spark-X2.6-1.7B', trust_remote_code=True)
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    m = AutoModelForCausalLM.from_pretrained(path, torch_dtype=torch.bfloat16, device_map='auto', trust_remote_code=True)
    inp = m.get_input_embeddings(); outp = m.get_output_embeddings()
    if inp is not None and outp is not None and inp.weight.data_ptr() != outp.weight.data_ptr():
        outp.weight = inp.weight
    m.eval()
    return tok, m

for name, path in (('BASE', 'XHToken/Spark-X2.6-1.7B'), ('TUNED', './lora_out_spark/merged')):
    tok, m = load(path)
    print('=====', name)
    for q, a in tests:
        ids = tok(q, return_tensors='pt', truncation=True, max_length=512).to(m.device)
        with torch.no_grad():
            g = m.generate(**ids, max_new_tokens=60, do_sample=False, pad_token_id=tok.pad_token_id)
        print('PROMPT:', q[:120].replace('\n', ' '))
        print('OUT   :', tok.decode(g[0][ids['input_ids'].shape[1]:], skip_special_tokens=True)[:260].replace('\n', ' '))
        print('GOLD  :', a[:200].replace('\n', ' '))
    del m
    torch.cuda.empty_cache()
