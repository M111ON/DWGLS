#!/usr/bin/env python3
"""X6 step1 - rank-k energy of real model weights."""
import numpy as np, os
from gguf import GGUFReader, dequantize

MODEL="I:/model/Qwen3-0.6B-Q8_0.gguf"
TENSORS=["blk.0.attn_q.weight","blk.0.attn_k.weight","blk.0.attn_v.weight",
         "blk.0.attn_output.weight","blk.0.ffn_gate.weight","blk.0.ffn_up.weight",
         "blk.0.ffn_down.weight"]

def energy_fractions(W, ks):
    # W float matrix R x D
    s=np.linalg.svd(W, compute_uv=False)
    tot=np.sum(s*s)
    cum=np.cumsum(s*s)
    out={}
    for k in ks:
        kk=min(k,len(s))
        out[k]=float(cum[kk-1]/tot)
    return out, len(s)

if __name__=="__main__":
    r=GGUFReader(MODEL)
    tmap={t.name:t for t in r.tensors}
    ks=[1,8,32,64,128]
    print("== Qwen3-0.6B Q8_0 rank-k energy ==")
    for name in TENSORS:
        t=tmap[name]
        W=dequantize(t.data, t.tensor_type).astype(np.float64)
        # also centered
        Wc=W-W.mean(0)
        frac,rank=energy_fractions(W,ks)
        fracc,_=energy_fractions(Wc,ks)
        print(f"\n{name}  shape={W.shape}  rank={rank}")
        print("   raw:    " + "  ".join(f"k={k}:{frac[k]*100:5.1f}%" for k in ks))
        print("   centered:" + "  ".join(f"k={k}:{fracc[k]*100:5.1f}%" for k in ks))