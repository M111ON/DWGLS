#!/usr/bin/env python3
"""new_jump_sheet_poc.py - sheet model: geo_jump (16x3x3 tower) vs new_jump (16x3x2 sign). Experiment only.

ASSUMPTIONS (invented step rule, stated explicitly - owner has not specified the real jump rule):
  state = digits (a in Z16 'stack', b in Z3, t = tower/sign).  geo: t in Z3 {pos,neg,0}; new: t in Z2 {pos,neg}.
  one step = change ONE digit by +-1 (cyclic; Z2 -> flip).  Layer order = digit order a,b,t (canonical descent).
  Neighbour snap: know prev and next on the sheet; candidates for current = N(prev) & N(next).
  Measured over ALL walks prev->cur->next (no immediate backtrack, next != prev).
  Variants: raw | +sign of current known | +canonical layer order (earliest-layer digit changes first).
Also: cells/page for a sheet at 34 B cell, 4 KB page.
"""
import itertools, json
from collections import Counter

def nbrs(s, R):
    out=set()
    for i,r in enumerate(R):
        for d in (1,-1):
            t=list(s); t[i]=(s[i]+d)%r
            if tuple(t)!=s: out.add(tuple(t))
    return out

def study(R):
    S=list(itertools.product(*[range(r) for r in R])); N={s:nbrs(s,R) for s in S}
    raw=Counter(); sgn=Counter(); can=Counter(); both=Counter()
    for p in S:
        for c in N[p]:
            for n in N[c]:
                if n==p: continue
                cand=N[p]&N[n]
                raw[len(cand)]+=1
                cs=[x for x in cand if x[-1]==c[-1]]; sgn[len(cs)]+=1
                def chg(x): return min(i for i in range(len(R)) if x[i]!=p[i])
                m=min(chg(x) for x in cand); cc=[x for x in cand if chg(x)==m]; can[len(cc)]+=1
                m2=min(chg(x) for x in cs); bb=[x for x in cs if chg(x)==m2]; both[len(bb)]+=1
    def summ(C):
        t=sum(C.values()); return {"walks":t,"mean":round(sum(k*v for k,v in C.items())/t,3),
            "max":max(C),"frac_unique":round(C.get(1,0)/t,4),"hist":dict(sorted(C.items()))}
    return {"states":len(S),"raw":summ(raw),"sign_known":summ(sgn),"canonical_order":summ(can),"sign+canonical":summ(both)}

CELL=34; PAGE=4096
out={"geo_16x3x3":study((16,3,3)),"new_16x3x2":study((16,3,2))}
out["pages"]={str(n):{"bytes":n*CELL,"pages_per_sheet":-(-n*CELL//PAGE)} for n in (96,128,144)}
out["bits_per_state"]={"geo144":round(__import__('math').log2(144),3),"new96":round(__import__('math').log2(96),3)}
json.dump(out,open("new_jump_sheet_poc_results.json","w"),indent=1)
print(json.dumps(out,indent=1))
