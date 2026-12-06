#!/usr/bin/env python3
"""X4 - trim b bits from mantissa (lossy). Measure cos error + recall@10."""
import numpy as np, json, os
ANN="F:/nomic-migration-2026-11-14/ann-data-memcore/ann_index.jsonl.f16"
NV,DIM=54373,384

def load_ann(nrows=2000):
    b=open(ANN,"rb").read()
    arr=np.frombuffer(b,dtype="<u2",offset=len(b)-NV*DIM*2).reshape(NV,DIM)
    return arr[:nrows].copy()

def trim(u16,b):
    return (u16.astype(np.int64) & ~((1<<b)-1)).astype(np.uint16)

def to_float(u16):
    return u16.view(np.float16).astype(np.float32)

def cos_rows(A,B):
    # A,B: (n,D) float32
    na=np.linalg.norm(A,axis=1); nb=np.linalg.norm(B,axis=1)
    return np.sum(A*B,axis=1)/(na*nb+1e-12)

def recall_at_10(orig_u, trim_u, nq=200):
    Xo=to_float(orig_u).astype(np.float32)
    Xt=to_float(trim_u).astype(np.float32)
    # normalize
    Xo_n=Xo/(np.linalg.norm(Xo,axis=1,keepdims=True)+1e-12)
    Xt_n=Xt/(np.linalg.norm(Xt,axis=1,keepdims=True)+1e-12)
    qs=np.random.default_rng(0).choice(len(orig_u), size=nq, replace=False)
    recalls=[]
    for q in qs:
        so=Xo_n @ Xo_n[q]
        st=Xt_n @ Xt_n[q]
        top_o=set(np.argsort(so)[-10:])
        top_t=set(np.argsort(st)[-10:])
        recalls.append(len(top_o & top_t)/10.0)
    return float(np.mean(recalls))

if __name__=="__main__":
    os.makedirs("results",exist_ok=True)
    h=load_ann(2000)
    print("== ANN first 2000 rows ==")
    for b in (2,4,6,8):
        ht=trim(h,b)
        co=cos_rows(to_float(h), to_float(ht))
        rec=recall_at_10(h, ht, 200)
        # estimated size: HI baseline 3.964 + (8-b) LO bits (approx)
        est=3.964+(8-b)
        print(f"  b={b}: mean cos={co.mean():.6f}  min cos={co.min():.6f}  recall@10={rec:.4f}  est bits/val={est:.3f}")
    print("\n(Requires Po approval before real use — lossy)")