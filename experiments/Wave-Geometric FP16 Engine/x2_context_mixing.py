#!/usr/bin/env python3
"""X2 - context mixing: coarse (baseline) + fine, counts-fallback or weighted."""
import numpy as np, math, json, os
from collections import defaultdict
from x1_context_expand import load_ann, load_gemma

ALPHA = 0.5
RESULTS = "results"

def train_counts(h, ctx_func):
    R,D = h.shape
    hi = (h>>8).astype(np.int64)
    train_idx = np.arange(0,R,2)
    C = np.zeros((R,D), dtype=np.int64)
    for r in range(R):
        for d in range(D):
            C[r,d] = ctx_func(r,d,hi) if False else 0
    # ctx_func signature (r,d) only; but our funcs need hi; wrap outside
    # We'll pass a function taking (r,d) via closure; handle below
    counts = defaultdict(lambda: np.zeros(256, dtype=np.float64))
    total = defaultdict(float)
    for r in train_idx:
        for d in range(D):
            c = int(C[r,d]); v=int(hi[r,d])
            counts[c][v]+=1; total[c]+=1
    return counts,total,C,hi

def make_ctx_func(h, kind):
    R,D = h.shape
    hi = (h>>8).astype(np.int64)
    train_idx = np.arange(0,R,2)
    sg = (h[train_idx].view(np.float16).astype(np.float32).mean(0) > 0).astype(np.int64)
    if kind=="coarse":
        return lambda r,d: int((hi[r-1,d]>>2)*2 + sg[d]) if r>0 else int(0*2+sg[d])
    if kind=="prev_full":
        return lambda r,d: int(hi[r-1,d]) if r>0 else 0
    if kind=="adj":
        return lambda r,d: int(hi[r,d-1]) if d>0 else 0
    if kind=="two_prev":
        return lambda r,d: (int(hi[r-1,d]>>3) if r>0 else 0)*32 + (int(hi[r-2,d]>>3) if r>=2 else 0)
    raise ValueError(kind)

def screen(h, name):
    R,D = h.shape
    hi = (h>>8).astype(np.int64)
    test_idx = np.arange(1,R,2)
    n_test = len(test_idx)*D
    coarse_func = make_ctx_func(h,"coarse")
    # fine candidates
    fine_kinds = ["prev_full","adj","two_prev"]
    thresholds = [5,10,20]
    # precompute counts for coarse and each fine
    c_counts,c_total,cC,_ = train_counts(h, None)
    # rebuild properly with funcs
    def get_counts(func):
        C = np.zeros((R,D),dtype=np.int64)
        for r in range(R):
            for d in range(D):
                C[r,d]=func(r,d)
        counts=defaultdict(lambda: np.zeros(256,dtype=np.float64))
        total=defaultdict(float)
        for r in np.arange(0,R,2):
            for d in range(D):
                c=int(C[r,d]); v=int(hi[r,d])
                counts[c][v]+=1; total[c]+=1
        return counts,total,C
    coarse_counts,coarse_total,coarse_C = get_counts(coarse_func)
    fine_data = {}
    for fk in fine_kinds:
        ff = make_ctx_func(h,fk)
        fc,ft,fC = get_counts(ff)
        fine_data[fk] = (ff,fc,ft,fC)
    print(f"\n== {name}  {R}x{D} ==")
    # baseline coarse
    def eval_coarse():
        bits=0.0
        for r in test_idx:
            for d in range(D):
                c=int(coarse_C[r,d]); v=int(hi[r,d])
                cnt=coarse_counts[c]; tot=coarse_total[c]
                p=(cnt[v]+ALPHA)/(tot+256*ALPHA)
                bits+=-math.log2(p)
        return bits/n_test
    print(f"  coarse only               HI {eval_coarse():.4f}")
    # counts-fallback for each fine
    for fk in fine_kinds:
        ff,fc,ft,fC = fine_data[fk]
        for thr in thresholds:
            bits=0.0
            n_fine=0
            for r in test_idx:
                for d in range(D):
                    c_f=int(fC[r,d]); v=int(hi[r,d])
                    if ft[c_f] >= thr:
                        cnt=fc[c_f]; tot=ft[c_f]; n_fine+=1
                    else:
                        c_c=int(coarse_C[r,d]); cnt=coarse_counts[c_c]; tot=coarse_total[c_c]
                    p=(cnt[v]+ALPHA)/(tot+256*ALPHA)
                    bits+=-math.log2(p)
            print(f"  fallback {fk:10s} thr={thr:2d}   HI {bits/n_test:.4f}  (fine used {n_fine/(len(test_idx)*D)*100:4.1f}%)")
    # weighted mix (lambda=0.5) for prev_full
    fk="prev_full"
    ff,fc,ft,fC = fine_data[fk]
    for lam in (0.25,0.5,0.75):
        bits=0.0
        for r in test_idx:
            for d in range(D):
                v=int(hi[r,d])
                c_c=int(coarse_C[r,d]); cnt_c=coarse_counts[c_c]; tot_c=coarse_total[c_c]
                c_f=int(fC[r,d]); cnt_f=fc[c_f]; tot_f=ft[c_f]
                p_c=(cnt_c[v]+ALPHA)/(tot_c+256*ALPHA)
                p_f=(cnt_f[v]+ALPHA)/(tot_f+256*ALPHA)
                p=lam*p_c+(1-lam)*p_f
                bits+=-math.log2(p)
        print(f"  weighted prev_full lam={lam:.2f}  HI {bits/n_test:.4f}")

if __name__=="__main__":
    os.makedirs(RESULTS,exist_ok=True)
    screen(load_gemma(),"gemma")
    screen(load_ann(1000),"ANN first 1000")