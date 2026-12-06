#!/usr/bin/env python3
"""pyramid41_field_poc.py - 1:4 pyramid zones on the real 20736-cell field (experiment only).

20736 = S x Z with S a power of 2 (pyramid zone) and Z zones: S=256 -> 81, 128 -> 162, 64 -> 324, 16 -> 1296.
(1024/4096 do not divide 20736: 20736 = 2^8 * 3^4.)  Cell = (zone z, slot i); level(i) = trailing base-4 zeros.
Layouts (position of (z,i), 34 B cell, 4 KB page, packed, no padding):
  A zone-major, index order      pos = z*S + i
  B zone-major, level-major      pos = z*S + P[i]                (top levels first inside the zone)
  C global level-major, zone-major inside level   (level, z, rank)
  D global level-major, zone-minor inside level   (level, rank, z)
Queries: PATH = read all 4-slot groups along the descent to a level-0 slot, inside one zone.
         SLOT = read ONE slot index i in every zone (column-like).
"""
import json, math
CELL=34; PAGE=4096; FULL=20736
def lvl(i,L):
    if i==0: return L
    return min(((i&-i).bit_length()-1)//2, L)
def pages(addrs):
    s=set()
    for a in addrs: s.add(a//PAGE); s.add((a+CELL-1)//PAGE)
    return len(s)
def run(S):
    Z=FULL//S; assert Z*S==FULL
    m=S.bit_length()-1; L=m//2
    lv=[lvl(i,L) for i in range(S)]
    cnt=[lv.count(k) for k in range(L+1)]
    order=sorted(range(S),key=lambda i:(-lv[i],i)); P=[0]*S
    for p,i in enumerate(order): P[i]=p
    rank=[0]*S; seen=[0]*(L+1)
    for i in range(S): rank[i]=seen[lv[i]]; seen[lv[i]]+=1
    off=[0]*(L+1); acc=0
    for k in range(L,-1,-1): off[k]=acc; acc+=Z*cnt[k]      # top level first
    pos={"A":lambda z,i:z*S+i,
         "B":lambda z,i:z*S+P[i],
         "C":lambda z,i:off[lv[i]]+z*cnt[lv[i]]+rank[i],
         "D":lambda z,i:off[lv[i]]+rank[i]*Z+z}
    leaves=[i for i in range(S) if i%4]
    res={}
    for name,f in pos.items():
        assert len({f(z,i) for z in range(Z) for i in range(S)})==FULL
        tot=n=0
        for z in range(Z):
            for i in leaves:
                grp=set()
                for k in range(L+1):
                    u=i>>(2*k+2)
                    for j in range(4):
                        x=((u<<2)+j)<<(2*k)
                        if x<S: grp.add(x)
                tot+=pages([f(z,x)*CELL for x in grp]); n+=1
        col=sum(pages([f(z,i)*CELL for z in range(Z)]) for i in range(S))/S
        res[name]={"path_groups_pages":round(tot/n,3),"slot_across_zones_pages":round(col,2)}
    return {"S":S,"zones":Z,"levels":L+1,"slots_per_level":cnt,"zone_bytes":S*CELL,**res}
out={"field_bytes":FULL*CELL,"field_pages":math.ceil(FULL*CELL/PAGE),"runs":[run(S) for S in (16,64,128,256)]}
json.dump(out,open("pyramid41_field_poc_results.json","w"),indent=1)
print(json.dumps(out,indent=1))
