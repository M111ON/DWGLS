#!/usr/bin/env python3
"""X1 - expand context of HI. Honest train (even rows) / test (odd rows)."""
import numpy as np, math, json, os, time

DATA_ANN = "F:/nomic-migration-2026-11-14/ann-data-memcore/ann_index.jsonl.f16"
NV, DIM = 54373, 384
ALPHA = 0.5
RESULTS = "results"

def load_ann(nrows=1000):
    b = open(DATA_ANN,"rb").read()
    arr = np.frombuffer(b, dtype="<u2", offset=len(b)-NV*DIM*2).reshape(NV,DIM)
    return arr[:nrows].copy()

def load_gemma():
    return np.load("F:/nomic-reembed-2026-11-14/out_both/gemma_256x512.npy").astype(np.float16).view("<u2")

def col_sign_float(h):
    return (h.view(np.float16).astype(np.float32).mean(0) > 0).astype(np.int64)

def ctx_id_list(h, func):
    R,D = h.shape
    hi = (h>>8).astype(np.int64)
    # returns array (R,D) of context ids (python ints)
    out = np.zeros((R,D), dtype=np.int64)
    for r in range(R):
        for d in range(D):
            out[r,d] = func(r,d,hi)
    return out

# context functions: take (r,d,hi matrix) -> int
def base_ctx(r,d,hi):
    # original: (HI_prev[d]>>2)*2 + SIGN[d], SIGN from all data handled outside? We'll compute sign in func via global
    return None

def make_funcs(h):
    R,D = h.shape
    hi = (h>>8).astype(np.int64)
    # sign from train rows (even)
    train_rows = np.arange(0,R,2)
    sg = (h[train_rows].view(np.float16).astype(np.float32).mean(0) > 0).astype(np.int64)
    prev = np.zeros(D, dtype=np.int64)  # for row 0
    funcs = {}
    def prev_byte(r,d):
        if r==0: return 0
        return int(hi[r-1,d])
    def prev_shift2(r,d):
        if r==0: return 0
        return int((hi[r-1,d]>>2)*2 + sg[d])
    # baseline uses sg from train; same as prev_shift2 -> that's baseline
    funcs["baseline_prev>>2+sign"] = lambda r,d: int((hi[r-1,d]>>2)*2 + sg[d]) if r>0 else int(0*2+sg[d])
    funcs["(a) dim_index_only"] = lambda r,d: int(d)
    funcs["(b) prev_full_256"] = lambda r,d: int(hi[r-1,d]) if r>0 else 0
    def two_prev(r,d):
        if r==0: a=0
        else: a=int(hi[r-1,d]>>3)
        if r<2: b=0
        else: b=int(hi[r-2,d]>>3)
        return a*32 + b
    funcs["(c) two_prev (>>3)"] = two_prev
    def adj_dim(r,d):
        # left neighbor HI byte in same row
        if d==0: return 0
        return int(hi[r,d-1])
    funcs["(d) adj_dim_left"] = adj_dim
    def mix_dim_prev(r,d):
        # combine dim index and prev sign+exp (large)
        p = int((hi[r-1,d]>>2)*2 + sg[d]) if r>0 else int(0*2+sg[d])
        return int(d*128 + p)
    funcs["(e) dim_index + prev"] = mix_dim_prev
    return funcs, sg

def screen(h, name):
    R,D = h.shape
    hi = (h>>8).astype(np.int64)
    train_idx = np.arange(0,R,2)
    test_idx = np.arange(1,R,2)
    funcs, sg = make_funcs(h)
    n_train = len(train_idx)*D
    n_test = len(test_idx)*D
    results = {}
    for fname, f in funcs.items():
        # build context ids for all cells
        C = np.zeros((R,D), dtype=np.int64)
        for r in range(R):
            for d in range(D):
                C[r,d] = f(r,d)
        # train counts
        from collections import defaultdict, Counter
        ctx_counts = defaultdict(lambda: np.zeros(256, dtype=np.float64))
        ctx_total = defaultdict(float)
        for r in train_idx:
            for d in range(D):
                c = int(C[r,d]); v = int(hi[r,d])
                ctx_counts[c][v] += 1.0
                ctx_total[c] += 1.0
        # test entropy
        total_bits = 0.0
        for r in test_idx:
            for d in range(D):
                c = int(C[r,d]); v = int(hi[r,d])
                counts = ctx_counts[c]
                tot = ctx_total[c]
                p = (counts[v]+ALPHA)/(tot + 256*ALPHA)
                total_bits += -math.log2(p)
        bval = total_bits / n_test
        n_ctx = len(ctx_counts)
        overfit = (n_ctx*255) > (n_train/20)
        results[fname] = {"hi_b": bval, "n_ctx": n_ctx, "overfit": bool(overfit)}
    # baseline reference from table
    print(f"\n== {name}  {R}x{D}  train {len(train_idx)} rows test {len(test_idx)} rows ==")
    for fname in results:
        r = results[fname]
        flag = "  [OVERFIT?]" if r["overfit"] else ""
        print(f"  {fname:32s}  HI {r['hi_b']:.4f} b  ctx={r['n_ctx']}{flag}")
    return results

if __name__ == "__main__":
    os.makedirs(RESULTS, exist_ok=True)
    out = {}
    # gemma
    hg = load_gemma()
    out["gemma"] = screen(hg, "gemma")
    # ANN 1000
    ha = load_ann(1000)
    out["ann1000"] = screen(ha, "ANN first 1000")
    with open(os.path.join(RESULTS,"x1.json"),"w") as f:
        json.dump(out, f, indent=2)
    print("\nsaved results/x1.json")