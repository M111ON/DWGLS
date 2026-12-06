#!/usr/bin/env python3
"""pyramid41_native_node.py - native node = hi*81 + lo (hi: 256 xyz 4-ladder pyramid, lo: 81 ijk 3-ladder). Experiment only.
Adds layout E (native: hi-major, index order) next to B (lo-major, hi level-major) and D (level-major hi, lo minor).
PATH = pages for all 4-slot groups along a descent in hi, at fixed lo.  LO = pages to read one hi slot over all 81 lo.
"""
import json
CELL=34; PAGE=4096; S=256; Z=81
def lvl(i,L=4):
    return L if i==0 else min(((i&-i).bit_length()-1)//2,L)
lv=[lvl(i) for i in range(S)]; cnt=[lv.count(k) for k in range(5)]
order=sorted(range(S),key=lambda i:(-lv[i],i)); P=[0]*S
for p,i in enumerate(order): P[i]=p
rank=[0]*S; seen=[0]*5
for i in range(S): rank[i]=seen[lv[i]]; seen[lv[i]]+=1
off=[0]*5; a=0
for k in range(4,-1,-1): off[k]=a; a+=Z*cnt[k]
pos={"A lo-major, hi index":lambda z,i:z*S+i,
     "B lo-major, hi level":lambda z,i:z*S+P[i],
     "D hi level-major, lo minor":lambda z,i:off[lv[i]]+rank[i]*Z+z,
     "E native hi*81+lo":lambda z,i:i*Z+z,
     "F hi level-major (P), lo minor":lambda z,i:P[i]*Z+z}
def pages(ad):
    s=set()
    for x in ad: s.add(x//PAGE); s.add((x+CELL-1)//PAGE)
    return len(s)
leaves=[i for i in range(S) if i%4]; out={}
for n,f in pos.items():
    assert len({f(z,i) for z in range(Z) for i in range(S)})==S*Z
    t=c=0
    for z in range(Z):
        for i in leaves:
            g=set()
            for k in range(5):
                u=i>>(2*k+2)
                for j in range(4):
                    x=((u<<2)+j)<<(2*k)
                    if x<S: g.add(x)
            t+=pages([f(z,x)*CELL for x in g]); c+=1
    col=sum(pages([f(z,i)*CELL for z in range(Z)]) for i in range(S))/S
    out[n]={"path_groups_pages":round(t/c,3),"one_hi_slot_over_81_lo_pages":round(col,2)}
json.dump(out,open("pyramid41_native_node_results.json","w"),indent=1); print(json.dumps(out,indent=1))
