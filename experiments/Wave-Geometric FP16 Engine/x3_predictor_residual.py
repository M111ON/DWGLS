#!/usr/bin/env python3
"""X3 - predictor low-rank + residual lossless."""
import numpy as np, math, json, os, time, struct
from wgfp16_ctxcodec import encode, decode

RESULTS="results"
GEMMA="F:/nomic-reembed-2026-11-14/out_both/gemma_256x512.npy"
ANN="F:/nomic-migration-2026-11-14/ann-data-memcore/ann_index.jsonl.f16"

def load_ann(nrows=1000):
    b=open(ANN,"rb").read()
    import numpy as np
    NV,DIM=54373,384
    arr=np.frombuffer(b,dtype="<u2",offset=len(b)-NV*DIM*2).reshape(NV,DIM)
    return arr[:nrows].copy()

def m_map(u):
    u=np.asarray(u,dtype=np.uint16)
    sign=(u>>15)&1
    out=np.zeros_like(u,dtype=np.uint16)
    m1=sign==1
    out[m1]=(~u[m1])&0xFFFF
    out[~m1]=u[~m1]|0x8000
    return out

def m_inv(m):
    m=np.asarray(m,dtype=np.uint16)
    out=np.zeros_like(m,dtype=np.uint16)
    high=m>=0x8000
    out[high]=m[high]&0x7FFF
    out[~high]=(~m[~high])&0xFFFF
    return out

def factors_cost_bits(R,D,k,mode):
    if mode=="mean":
        return D*16
    # rank-k: U R x k + V D x k
    return k*(R+D)*16

def predict(h, mode, k=None):
    R,D=h.shape
    X=h.view(np.float16).astype(np.float32) if False else None
    # work on float32 matrix from u16
    X = h.view(np.float16).astype(np.float32).astype(np.float64)
    if mode=="mean":
        colmean = X.mean(axis=0)
        P = np.broadcast_to(colmean, (R,D)).copy()
        return P.astype(np.float16)
    # SVD rank-k
    # center? use raw
    U,s,Vt = np.linalg.svd(X, full_matrices=False)
    U_k = U[:,:k]
    s_k = s[:k]
    V_k = Vt[:k,:].T
    U_stored = (U_k * s_k[None,:])
    P = U_stored @ V_k.T
    return P.astype(np.float16)

def run_one(h, mode, k=None):
    R,D=h.shape
    n=h.size
    if mode=="mean":
        P=predict(h,"mean")
        fc=factors_cost_bits(R,D,None,"mean")
    else:
        P=predict(h,"svd",k)
        fc=factors_cost_bits(R,D,k,"svd")
    # residual
    mx=m_map(h)
    # convert P (float16) to u16 bit pattern
    pu16 = P.view(np.uint16) if P.dtype==np.float16 else P.astype(np.float16).view(np.uint16)
    # ensure shape
    pu16 = np.asarray(P,dtype=np.float16).view(np.uint16)
    mp=m_map(pu16)
    res = (mx.astype(np.int64) - mp.astype(np.int64)) % 65536
    res_u16 = res.astype(np.uint16).reshape(R,D)
    # verify roundtrip of transform
    # encode residual
    t=time.time(); blob=encode(res_u16, True); te=time.time()-t
    # decode
    t=time.time(); dec=decode(blob); td=time.time()-t
    ok = np.array_equal(dec, res_u16)
    # reconstruct h
    dec_mp = m_map(pu16)
    recon_m = (dec.astype(np.int64) + dec_mp.astype(np.int64)) % 65536
    recon_u16 = m_inv(recon_m.astype(np.uint16)).reshape(R,D)
    exact = np.array_equal(recon_u16, h)
    total_bits = len(blob)*8 + fc
    bval = total_bits/n
    print(f"  {mode}{' k='+str(k) if k else ''}: residual ctx {len(blob)*8/n:.4f} + factors {fc/n:.4f} = {bval:.4f} b  (blob {len(blob)} B)  roundtrip {'EXACT' if (ok and exact) else 'FAIL'}")
    return bval, ok and exact

def main():
    os.makedirs(RESULTS,exist_ok=True)
    for name,loader in [("gemma", lambda: np.load(GEMMA).astype(np.float16).view("<u2")),
                        ("ann1000", load_ann)]:
        h=loader()
        R,D=h.shape; n=h.size
        print(f"\n== {name}  {R}x{D} ==")
        # baseline ctx on original
        from wgfp16_ctxcodec import encode as enc
        base_blob = enc(h, True)
        print(f"  baseline ctx (orig): {8*len(base_blob)/n:.4f} b")
        # mean
        run_one(h,"mean")
        for k in (1,8,32):
            run_one(h,"svd",k)
    # save marker
    with open(os.path.join(RESULTS,"x3_done.txt"),"w") as f:
        f.write("done\n")

if __name__=="__main__":
    main()