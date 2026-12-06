#!/usr/bin/env python3
"""hyper_jump_sheet_measure.py - measure with the REAL rule from core/geo_hyper_jump.h (experiment only).

Real rule (hj_jump_span): total=span*towers; t=(pos%total)//span; l=(pos%total)%span;
    jump = ((t+1)%towers)*span + (span-1-l)      # next tower + mirror local
new_jump candidate (owner: tower {pos,neg,0} minus 0) = span 48, towers 2  -> 96 cells.
Layout facts: 34 B cell, 4 KB page (tess_resolver.h), field 20736 cells.
"""
import json, math
CELL=34; PAGE=4096; FULL=20736
def jump(pos,span,towers):
    tot=span*towers; p=pos%tot; t=p//span; l=p%span
    return ((t+1)%towers)*span+(span-1-l)
def cycles(span,towers):
    tot=span*towers; seen=[0]*tot; L=[]
    for s in range(tot):
        if seen[s]: continue
        n=0; x=s
        while not seen[x]: seen[x]=1; x=jump(x,span,towers); n+=1
        L.append(n)
    return sorted(set(L)), len(L)
out={"rule":{}}
for name,(sp,tw) in {"new_96 (48x2)":(48,2),"hj3_144 (48x3)":(48,3),"hj4_144 (36x4)":(36,4),"x2_288 (96x3)":(96,3)}.items():
    tot=sp*tw; img=[jump(p,sp,tw) for p in range(tot)]
    cl,nc=cycles(sp,tw)
    out["rule"][name]={"cells":tot,"bijection":len(set(img))==tot,"involution":all(jump(img[p],sp,tw)==p for p in range(tot)),
        "fixed_points":sum(img[p]==p for p in range(tot)),"cycle_lengths":cl,"n_cycles":nc}
def pages_of(a,b): return (b-1)//PAGE-a//PAGE+1
def layout(n,padded):
    sheets=FULL//n; assert sheets*n==FULL
    stride=PAGE*math.ceil(n*CELL/PAGE) if padded else n*CELL
    per=[pages_of(i*stride,i*stride+n*CELL) for i in range(sheets)]
    col=[len({(i*stride+j*CELL)//PAGE for i in range(sheets)}) for j in (0,n//2,n-1)]
    return {"sheets":sheets,"bytes_file":sheets*stride,"pages_per_sheet_mean":round(sum(per)/sheets,3),"pages_per_sheet_max":max(per),"pages_col_read":col}
out["layout"]={}
for n in (96,128,144):
    if FULL%n==0:
        out["layout"][str(n)]={"packed":layout(n,False),"padded":layout(n,True)}
out["cells_per_page_max"]=PAGE//CELL
def page_of_cell(sheet,loc,stride): return (sheet*stride+loc*CELL)//PAGE
tot=0
for s in range(FULL//96):
    for p in range(96):
        q=jump(p,48,2); tot+=len({page_of_cell(s,p,PAGE),page_of_cell(s,q,PAGE)})
out["pair_read_pages_same_sheet_padded"]=round(tot/FULL,3)
out["pair_read_pages_signs_split"]=2.0   # pos and neg in different sheets/pages by construction
json.dump(out,open("hyper_jump_sheet_measure_results.json","w"),indent=1)
print(json.dumps(out,indent=1))
