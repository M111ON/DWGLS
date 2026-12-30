"""live_test.py — REAL embedding test against llama-server (e5-small q8_0).

Docs embedded with "passage: " prefix, queries with "query: " prefix
(the e5 contract). Then the same queries WITHOUT the prefix are embedded
to show contract-violation damage. Determinism: doc0 embedded twice.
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

def show(label, qvecs):
    print(f'--- {label} ---')
    ok = 0
    for (qtext, expect), qv in zip(QUERIES, qvecs):
        qn = qv / max(np.linalg.norm(qv), 1e-12)
        dn = DOCS_V / np.maximum(np.linalg.norm(DOCS_V, axis=1, keepdims=True), 1e-12)
        sims = dn @ qn
        top = np.argsort(-sims)[:3]
        hit = 'OK ' if top[0] == expect else 'MISS'
        ok += top[0] == expect
        print(f'  [{hit}] {qtext!r} -> top1=#{top[0]} ({sims[top[0]]:.3f}) '
              f'top3={[(int(i), round(float(sims[i]),3)) for i in top]}')
    print(f'  top1 correct: {ok}/{len(QUERIES)}')
    return ok

DOCS_V = embed(['passage: ' + d for d in DOCS])
print(f'docs embedded: {DOCS_V.shape} (dim={DOCS_V.shape[1]})')
print(f'row norms: min={np.linalg.norm(DOCS_V,axis=1).min():.4f} max={np.linalg.norm(DOCS_V,axis=1).max():.4f}')

# determinism: embed doc0 again in a separate request
again = embed(['passage: ' + DOCS[0]])[0]
cos = float(DOCS_V[0] @ again / (np.linalg.norm(DOCS_V[0]) * np.linalg.norm(again)))
print(f'determinism: same text re-embedded, cosine={cos:.6f}')

q_ok = embed(['query: ' + q for q, _ in QUERIES])
q_bad = embed([q for q, _ in QUERIES])   # contract violation: no prefix
show('WITH prefix contract (query:/passage:)', q_ok)
show('WITHOUT prefix (contract violated)', q_bad)
print('done')
