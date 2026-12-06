#!/usr/bin/env python3
"""X5 - reorder rows; measure context gain vs permutation cost."""
import numpy as np, math, os
ANN="F:/nomic-migration-2026-11-14/ann-data-memcore/ann_index.jsonl.f16"
NV,DIM=54373,384

def load_ann(nrows=2000):
    b=open(ANN,"rb").read()
    arr=np.frombuffer(b,dtype="<u2",offset=len(b)-NV*DIM*2).reshape(NV,DIM)
    return arr[:nrows].copy()

def cond_entropy_hi(h):
    # h: (R,D) u16, all-data conditional H(HI | prev>>2+sign)
    R,D=h.shape
    hi=(h>>8).astype(np.int64)
    sg=(h.view(np.float16).astype(np.float32).mean(0)>0).astype(np.int64)
    # counts per context
    from collections import defaultdict
    ctx_counts=defaultdict(lambda: np.zeros(256,dtype=np.float64))
    ctx_total=defaultdict(float)
    for r in range(1,R):
        for d in range(D):
            c=int((hi[r-1,d]>>2)*2 + sg[d])
            v=int(hi[r,d])
            ctx_counts[c][v]+=1.0
            ctx_total[c]+=1.0
    # row0 has no prev; treat prev=0
    for d in range(D):
        c=int(0*2+sg[d]); v=int(hi[0,d])
        ctx_counts[c][v]+=1.0; ctx_total[c]+=1.0
    alpha=0.5
    total=0.0; N=R*D
    for c,tot in ctx_total.items():
        cnt=ctx_counts[c]
        for v in range(256):
            p=(cnt[v]+alpha)/(tot+256*alpha)
            if cnt[v]+alpha>0:
                total += (tot/N)*(-( (cnt[v]+alpha)/(tot+256*alpha))*math.log2((cnt[v]+alpha)/(tot+256*alpha)) )
    # Actually compute properly:
    total=0.0
    for c,tot in ctx_total.items():
        cnt=ctx_counts[c]
        for v in range(256):
            pp=(cnt[v]+alpha)/(tot+256*alpha)
            total += (tot/N) * (-pp*math.log2(pp))
    return total

def reorder_pc1(h):
    X=h.view(np.float16).astype(np.float32)
    # PC1 via SVD
    Xc=X-X.mean(0)
    # use first right singular vector
    _,_,Vt=np.linalg.svd(Xc, full_matrices=False)
    pc1=Xc @ Vt[0]
    order=np.argsort(pc1)
    return h[order]

def reorder_greedy(h, maxn=2000):
    # greedy nearest neighbor chain by cosine, limit maxn
    R=min(len(h), maxn)
    X=h[:R].view(np.float16).astype(np.float32)
    Xn=X/(np.linalg.norm(X,axis=1,keepdims=True)+1e-12)
    used=np.zeros(R,bool)
    order=[0]; used[0]=True
    cur=0
    for _ in range(R-1):
        sims=Xn @ Xn[cur]
        sims[used]=-1e9
        nxt=int(np.argmax(sims))
        order.append(nxt); used[nxt]=True; cur=nxt
    return h[order]

def perm_cost_per_value(R,D):
    # log2(R!)/R / D
    import math
    logfact=sum(math.log2(i) for i in range(1,R+1))
    return (logfact/R)/D

if __name__=="__main__":
    os.makedirs("results",exist_ok=True)
    for nrows in (2000,):
        h=load_ann(nrows)
        R,D=h.shape
        pc=perm_cost_per_value(R,D)
        base=cond_entropy_hi(h)
        hp=reorder_pc1(h)
        pc1h=cond_entropy_hi(hp)
        hg=reorder_greedy(h, nrows)
        greh=cond_entropy_hi(hg)
        print(f"\n== ANN first {nrows} rows  (perm cost {pc:.4f} b/value) ==")
        print(f"  original      HI cond = {base:.4f}")
        print(f"  sort PC1      HI cond = {pc1h:.4f}  gain {base-pc1h:+.4f}  net {base-pc1h-pc:+.4f}")
        print(f"  greedy NN     HI cond = {greh:.4f}  gain {base-greh:+.4f}  net {base-greh-pc:+.4f}")