"""live_test_nomic.py — REAL nomic-embed-text-v2-moe test via llama-server.

Model: D:\\models\\nomic-embed-text-v2-moe.Q8_0.gguf (official nomic GGUF repo),
served by llama-server --embedding -c 512 on :18123.
Contract (#8316): docs get literal "search_document: " prefix, queries get
"search_query: " (trailing space included), same model/dim/precision both sides.
Also embedded: no-prefix variant (contract violated) and a determinism repeat.
Matryoshka: top1 re-checked with vectors truncated to 512 and 256 dims.
"""
import json, urllib.request
import numpy as np

URL = 'http://127.0.0.1:18123/v1/embeddings'

def embed(texts):
    body = json.dumps({'input': texts}).encode()
    req = urllib.request.Request(URL, data=body, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    vecs = [d['embedding'] for d in sorted(data['data'], key=lambda d: d['index'])]
    return np.array(vecs, dtype=np.float32)

DOCS = [
    'The cat sits on the mat and sleeps all afternoon in the sun.',
    'Stock markets rose today after the central bank cut interest rates.',
    'To bake bread, mix flour, water, yeast and salt, then knead the dough.',
    'The football team won the match with a goal in the final minute.',
    'Photosynthesis is how plants convert sunlight into chemical energy.',
    'She repaired the bicycle by replacing the broken chain and gears.',
    'The novel tells the story of a sailor who crosses the ocean alone.',
    'Vaccines train the immune system to recognize harmful viruses.',
]
QUERIES = [
    ('What do you mix to make bread?', 2),
    ('Why did share prices go up today?', 1),
    ('How do plants make food from sunlight?', 4),
]

def show(label, qvecs, dvecs):
    dn = dvecs / np.maximum(np.linalg.norm(dvecs, axis=1, keepdims=True), 1e-12)
    ok = 0; lines = []
    for (qt, exp), qv in zip(QUERIES, qvecs):
        qn = qv / max(np.linalg.norm(qv), 1e-12)
        sims = dn @ qn
        top = np.argsort(-sims)[:3]
        ok += top[0] == exp
        lines.append(f'  [{"OK " if top[0]==exp else "MISS"}] top1=#{top[0]} ({sims[top[0]]:.3f}) '
                     f'top3={[(int(i), round(float(sims[i]),3)) for i in top]}  <- {qt!r}')
    print(f'--- {label}: top1 {ok}/{len(QUERIES)} ---')
    for l in lines: print(l)
    return ok

DOCS_CORRECT = embed(['search_document: ' + d for d in DOCS])
print(f'docs: {DOCS_CORRECT.shape} dim={DOCS_CORRECT.shape[1]} '
      f'norms min={np.linalg.norm(DOCS_CORRECT,axis=1).min():.4f} max={np.linalg.norm(DOCS_CORRECT,axis=1).max():.4f}')

again = embed(['search_document: ' + DOCS[0]])[0]
cos = float(DOCS_CORRECT[0] @ again / (np.linalg.norm(DOCS_CORRECT[0]) * np.linalg.norm(again)))
print(f'determinism: cosine={cos:.6f}')

q_ok = embed(['search_query: ' + q for q, _ in QUERIES])
show('correct prefix contract', q_ok, DOCS_CORRECT)

DOCS_NOPREFIX = embed(DOCS)
q_noprefix = embed([q for q, _ in QUERIES])
show('NO prefix anywhere (contract violated both sides)', q_noprefix, DOCS_NOPREFIX)
show('MIXED: correct queries vs no-prefix docs', q_ok, DOCS_NOPREFIX)

for dim in (512, 256):
    show(f'Matryoshka truncate to {dim}d (correct prefixes)', q_ok[:, :dim], DOCS_CORRECT[:, :dim])
print('done')
