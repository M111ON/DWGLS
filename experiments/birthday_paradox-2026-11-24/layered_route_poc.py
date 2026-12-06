#!/usr/bin/env python3
"""layered_route_poc.py - layered-by-dim tesspack route (experiment only, no production code).

READING OF THE DESIGN (assumption, stated explicitly):
  field = 20736 cells = 4^4 * 3^4 = 256 * 81  -> 8 layers, radices {4,4,4,4,3,3,3,3}.
  4-layers: 4 choices, all usable. 3-layers: 4 choices but only 3/4 usable (forced) -> radix 3.
  A cell = one route of 8 digits (mixed radix). Bijection by construction.
  Each layer touches only its own digit; decoding a cell gives the full route at once.
Measured: for every ordering of the 8 digits (which layer is most significant), the
physical layout P = recompose(digits permuted). Real layout: 34 B cell, 4 KB page.
Logical view: 162 rows x 128 cols (row = 128 consecutive logical cells).
"""
import numpy as np, itertools, json
N=20736; ROWS=162; COLS=128; CELL=34; PAGE=4096
assert 4**4*3**4==N and ROWS*COLS==N
RAD=[3,3,3,3,4,4,4,4]
L=np.arange(N,dtype=np.int64)
dig=[]; rem=L.copy()
for r in reversed(RAD):
    dig.append(rem%r); rem//=r
dig=dig[::-1]

def cnt(a):
    s=np.sort(a,axis=1); return 1+(np.diff(s,axis=1)!=0).sum(axis=1)
def pages_stats(P):
    g=((P*CELL)//PAGE).reshape(ROWS,COLS)
    return cnt(g).mean(), cnt(g.T).mean()
def recompose(perm):
    P=np.zeros(N,dtype=np.int64)
    for i in perm: P=P*RAD[i]+dig[i]
    return P

res=[]
for perm in itertools.permutations(range(8)):
    P=recompose(perm); r,c=pages_stats(P); res.append((r,c,perm))
res.sort(key=lambda t:t[0]+t[1])
assert (recompose(range(8))==L).all()
base=pages_stats(L); s37=pages_stats((L*37)%N)
best=res[0]; assert len(np.unique(recompose(best[2])))==N
front=[]
for r,c,p in sorted(res,key=lambda t:(t[0],t[1])):
    if not front or c<front[-1][1]-1e-9: front.append((r,c,p))
nodes=[];acc=1
for i in best[2]: acc*=RAD[i]; nodes.append(acc)
out={"identity":{"row":base[0],"col":base[1]},"stride37":{"row":s37[0],"col":s37[1]},
     "best_sum":{"row":best[0],"col":best[1],"perm":list(best[2])},
     "pareto":[{"row":r,"col":c,"perm":list(p)} for r,c,p in front[:12]],
     "n_perms":len(res),"nodes_per_layer_best":nodes}
json.dump(out,open("layered_route_poc_results.json","w"),indent=1)
print(json.dumps(out,indent=1))
