#!/usr/bin/env python3
"""pyramid41_poc.py - 1:4 pyramid (3/4 horizontal + 1/4 promoted per level). Experiment only.

MODEL (owner-confirmed 2026-11-28): N slots in one table. level(i) = trailing zeros of i in base 4
(i mod 4 != 0 -> level 0 = 'horizontal', 3 of every 4; i mod 4 == 0 -> promoted to level 1, ...).
Top level holds the rest (N=128: 96+24+6+2). Path to cell i = base-4 digits of i; ancestor at level k
= i with its k low base-4 digits zeroed (derived from i, nothing stored).
A level-k group of 4 slots = (4u+j)*4^k, j=0..3 (j=0 is the promoted one).
Measured: pages touched (34 B cell, 4 KB page) when descending a path, for two layouts:
  index  : slot i stored at position i
  level  : level-major (top level first), within level in index order
"""
import json, math
CELL=34; PAGE=4096
def lvl(i,L):
    if i==0: return L
    return min(((i&-i).bit_length()-1)//2, L)
def build(N):
    m=N.bit_length()-1; assert 1<<m==N
    L=m//2
    lv=[lvl(i,L) for i in range(N)]
    counts=[lv.count(k) for k in range(L+1)]
    return L,lv,counts
def pages(positions,base=0):
    s=set()
    for p in positions:
        a=base+p*CELL; s.add(a//PAGE); s.add((a+CELL-1)//PAGE)
    return len(s)
def measure(N,base_fn=lambda r:0,rows=1):
    L,lv,counts=build(N)
    pos_idx=list(range(N))
    order=sorted(range(N),key=lambda i:(-lv[i],i)); pos_lvl=[0]*N
    for p,i in enumerate(order): pos_lvl[i]=p
    res={}
    leaves=[i for i in range(N) if i%4]
    for name,pos in (("index",pos_idx),("level",pos_lvl)):
        a_tot=g_tot=0
        for r in range(rows):
            base=base_fn(r)
            for i in leaves:
                anc={ (i>>(2*k))<<(2*k) for k in range(L+1)}
                a_tot+=pages([pos[x] for x in anc],base)
                grp=set()
                for k in range(L+1):
                    u=(i>>(2*k+2))
                    for j in range(4):
                        x=((u<<2)+j)<<(2*k)
                        if x<N: grp.add(x)
                g_tot+=pages([pos[x] for x in grp],base)
        n=len(leaves)*rows
        res[name]={"ancestors_pages":round(a_tot/n,3),"groups_pages":round(g_tot/n,3)}
    return {"N":N,"levels":L+1,"slots_per_level":counts,"horizontal_frac_level0":round(counts[0]/N,4),
            "bytes":N*CELL,"pages_total":math.ceil(N*CELL/PAGE),**res}
out={"tables":[measure(N) for N in (64,128,256,1024,4096,16384,65536)]}
out["field_162x128"]=measure(128,base_fn=lambda r:r*128*CELL,rows=162)
json.dump(out,open("pyramid41_poc_results.json","w"),indent=1)
print(json.dumps(out,indent=1))
