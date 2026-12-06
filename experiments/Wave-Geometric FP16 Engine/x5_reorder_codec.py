#!/usr/bin/env python3
"""X5 integrated: greedy NN reorder + ctx codec, full roundtrip, permutation stored."""
import numpy as np, struct, time, os
from wgfp16_ctxcodec import encode, decode

ANN="F:/nomic-migration-2026-11-14/ann-data-memcore/ann_index.jsonl.f16"
GEMMA="F:/nomic-reembed-2026-11-14/out_both/gemma_256x512.npy"
NV,DIM=54373,384

def load_ann(nrows=1000):
    b=open(ANN,"rb").read()
    arr=np.frombuffer(b,dtype="<u2",offset=len(b)-NV*DIM*2).reshape(NV,DIM)
    return arr[:nrows].copy()

def greedy_order(h):
    R=len(h)
    X=h.view(np.float16).astype(np.float32)
    Xn=X/(np.linalg.norm(X,axis=1,keepdims=True)+1e-12)
    used=np.zeros(R,bool); order=[0]; used[0]=True; cur=0
    for _ in range(R-1):
        sims=Xn @ Xn[cur]; sims[used]=-1e9
        nxt=int(np.argmax(sims)); order.append(nxt); used[nxt]=True; cur=nxt
    return np.array(order,dtype=np.uint32)

def encode_reordered(h):
    perm=greedy_order(h)
    hr=h[perm]
    blob=encode(hr,True)
    out=struct.pack("<4sII",b"WGR1",h.shape[0],h.shape[1])+perm.tobytes()+blob
    return out,perm

def decode_reordered(out):
    R,D=struct.unpack("<II",out[4:12])
    perm=np.frombuffer(out[12:12+4*R],dtype="<u4").astype(np.uint32)
    blob=out[12+4*R:]
    hr=decode(blob)
    inv=np.argsort(perm)
    return hr[inv].reshape(R,D)

def run(name,h):
    n=h.size; R,D=h.shape
    t=time.time(); base=encode(h,True); tb=time.time()-t
    t=time.time(); out,perm=encode_reordered(h); te=time.time()-t
    t=time.time(); rec=decode_reordered(out); td=time.time()-t
    exact=np.array_equal(rec,h)
    base_b=8*len(base)/n
    new_b=8*len(out)/n
    print(f"\n== {name} {R}x{D} ==")
    print(f"  baseline ctx: {base_b:.4f} b/val  ({len(base)} B)  enc {tb:.1f}s")
    print(f"  reordered   : {new_b:.4f} b/val  ({len(out)} B)  enc {te:.1f}s  dec {td:.1f}s  roundtrip {'EXACT' if exact else 'FAIL'}")
    print(f"  gain: {base_b-new_b:+.4f} b/val")

if __name__=="__main__":
    os.makedirs("results",exist_ok=True)
    run("gemma", np.load(GEMMA).astype(np.float16).view("<u2"))
    run("ANN 1000", load_ann(1000))