"""embed_notext.py - sensitivity check: embed the doc text WITHOUT its title.

MIRACL queries are built from Wikipedia titles, so a title inside the document
text can make the baseline look better than the model is. Same 512-token cap.
"""
import json
import os

import numpy as np

from embed_thai import embed, read_jsonl

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "build_intel")
corpus = read_jsonl(os.path.join(HERE, "build", "corpus.jsonl"))
docs, dtok, dtrunc, dover = embed([c["text"] for c in corpus], "search_document: ")
docs.tofile(os.path.join(B, "docs_notext.f32"))
json.dump({"docs": int(docs.shape[0]), "docs_truncated_510": int(dtrunc),
           "docs_over_512_tokens": int(dover), "doc_tokens_mean": float(dtok.mean())},
          open(os.path.join(B, "embed_notext_stats.json"), "w"), indent=1)
print("done", docs.shape)
