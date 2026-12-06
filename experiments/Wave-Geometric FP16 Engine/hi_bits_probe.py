#!/usr/bin/env python3
"""Measure HI-only adaptive bits for baseline vs reordered (to diagnose the 0.05 gap)."""
import numpy as np, time, struct
from wgfp16_ctxcodec import Enc, Dec, _p0, _upd, row_ctx, col_sign
from x5_reorder_codec import greedy_order

ANN="F:/nomic-migration-2026-11-14/ann-data-memcore/ann_index.jsonl.f16"
NV,DIM=54373,384

def load_ann(nrows=1000):
    b=open(ANN,"rb").read()
    arr=np.frombuffer(b,dtype="<u2",offset=len(b)-NV*DIM*2).reshape(NV,DIM)
    return arr[:nrows].copy()

def encode_hi_only(h, use_ctx=True):
    R,D=h.shape; sg=col_sign(h) if use_ctx else np.zeros(D,np.int64)
    c0=[0]*(128*256); c1=[0]*(128*256)
    e=Enc(); hi=(h>>8).astype(np.int64); hprev=np.zeros(D,np.int64)
    for r in range(R):
        cb=row_ctx(hprev,sg,use_ctx).tolist(); hr=hi[r].tolist()
        for j in range(D):
            base=cb[j]; v=hr[j]; node=1
            for sh in range(7,-1,-1):
                bit=(v>>sh)&1; i=base+node
                e.bit(_p0(c0[i],c1[i]),bit); _upd(c0,c1,i,bit); node=(node<<1)|bit
        hprev=hi[r]
    head=struct.pack("<4sIHB",b"HIO1",R,D,int(use_ctx))+np.packbits(sg.astype(np.uint8)).tobytes()
    return head+e.finish()

for name,h in [("baseline",load_ann(1000)),("reordered",None)]:
    if h is None:
        base=load_ann(1000); perm=greedy_order(base); h=base[perm]
    blob=encode_hi_only(h,True)
    print(f"{name}: HI-only adaptive = {8*len(blob)/h.size:.4f} b/val ({len(blob)} B)  (total codec was {11.877 if name=='baseline' else 11.722:.4f})")