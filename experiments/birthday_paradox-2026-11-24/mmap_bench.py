#!/usr/bin/env python3
"""mmap_bench.py - real mmap timing for pyramid41 layouts on the 20736 field (experiment only).

Field: node = (lo z in 0..80, hi slot i in 0..255); hi has the 1:4 pyramid (level = trailing base-4 zeros).
34 B cell, 4 KB page. NF copies of the field per file so random access spans ~68 MB.
Layouts: B lo-major + hi level-major | E native hi*81+lo | D hi level-major, lo minor.
Queries (offsets precomputed, only the mmap reads are timed; every cell: first+last byte touched):
  PATH = all 4-slot groups along a hi descent to a level-0 slot (fixed lo, random field copy)
  LO   = one hi slot over all 81 lo (random field copy)
Fresh mmap per repetition (includes page-table / soft-fault cost). Temp files are deleted at the end.
CAVEAT: files are small enough to sit in the OS page cache -> this is WARM-cache latency (no disk I/O).
"""
import mmap, os, time, random, json, tempfile, platform, statistics, sys
CELL=34; PAGE=4096; S=256; Z=81; FIELD=S*Z*CELL; NF=96; Q=20000; REPS=7
def lvl(i,L=4): return L if i==0 else min(((i&-i).bit_length()-1)//2,L)
lv=[lvl(i) for i in range(S)]; cnt=[lv.count(k) for k in range(5)]
order=sorted(range(S),key=lambda i:(-lv[i],i)); P=[0]*S
for p,i in enumerate(order): P[i]=p
rank=[0]*S; seen=[0]*5
for i in range(S): rank[i]=seen[lv[i]]; seen[lv[i]]+=1
off=[0]*5; a=0
for k in range(4,-1,-1): off[k]=a; a+=Z*cnt[k]
tbl={"B_lo-major_hi-level":[[z*S+P[i] for i in range(S)] for z in range(Z)],
     "E_native_hi81lo":[[i*Z+z for i in range(S)] for z in range(Z)],
     "D_hi-level_lo-minor":[[off[lv[i]]+rank[i]*Z+z for i in range(S)] for z in range(Z)]}
for n,t in tbl.items(): assert len({t[z][i] for z in range(Z) for i in range(S)})==S*Z, n
groups={}
for i in range(S):
    g=set()
    for k in range(5):
        u=i>>(2*k+2)
        for j in range(4):
            x=((u<<2)+j)<<(2*k)
            if x<S: g.add(x)
    groups[i]=sorted(g)
leaves=[i for i in range(S) if i%4]
rnd=random.Random(1)
pq=[(rnd.randrange(NF),rnd.randrange(Z),rnd.choice(leaves)) for _ in range(Q)]
lq=[(rnd.randrange(NF),rnd.randrange(S)) for _ in range(Q)]
def val(f,z,i): return (f*7+z*3+i*5)&255
def mk_path(t): return [[f*FIELD+t[z][x]*CELL for x in groups[i]] for f,z,i in pq]
def mk_lo(t):   return [[f*FIELD+t[z][i]*CELL for z in range(Z)] for f,i in lq]
def expect_path(): return [[val(f,z,x) for x in groups[i]] for f,z,i in pq]
def expect_lo():   return [[val(f,z,i) for z in range(Z)] for f,i in lq]
EP=expect_path(); EL=expect_lo()
tmp=tempfile.mkdtemp(prefix="mmapbench_"); files={}
for n,t in tbl.items():
    buf=bytearray(NF*FIELD)
    for f in range(NF):
        base=f*FIELD
        for z in range(Z):
            row=t[z]
            for i in range(S):
                p=base+row[i]*CELL; v=val(f,z,i); buf[p]=v; buf[p+CELL-1]=v
    fn=os.path.join(tmp,n+".bin")
    with open(fn,"wb") as fh: fh.write(buf)
    files[n]=fn; del buf
Qs={n:{"PATH":mk_path(t),"LO":mk_lo(t)} for n,t in tbl.items()}
def run(m,qs):
    s=0; t0=time.perf_counter()
    for offs in qs:
        for o in offs: s^=m[o]; s^=m[o+CELL-1]
    return time.perf_counter()-t0
# correctness (untimed)
for n,fn in files.items():
    with open(fn,"rb") as fh:
        m=mmap.mmap(fh.fileno(),0,access=mmap.ACCESS_READ)
        for qs,ex in ((Qs[n]["PATH"],EP),(Qs[n]["LO"],EL)):
            for offs,e in zip(qs[:3000],ex[:3000]):
                assert [m[o] for o in offs]==e and [m[o+CELL-1] for o in offs]==e, n
        m.close()
res={n:{"PATH":[], "LO":[]} for n in files}; names=list(files)
for rep in range(REPS):
    rnd.shuffle(names)
    for n in names:
        for kind in ("PATH","LO"):
            with open(files[n],"rb") as fh:
                m=mmap.mmap(fh.fileno(),0,access=mmap.ACCESS_READ)
                res[n][kind].append(run(m,Qs[n][kind])/Q*1e6)
                m.close()
out={"python":sys.version.split()[0],"platform":platform.platform(),"file_MB_each":round(NF*FIELD/1e6,1),
     "queries":Q,"reps":REPS,"unit":"microseconds per query (warm page cache)",
     "layouts":{n:{k:{"median":round(statistics.median(v),2),"min":round(min(v),2),"max":round(max(v),2)} for k,v in d.items()} for n,d in res.items()}}
for n in files: os.remove(files[n])
os.rmdir(tmp)
json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"mmap_bench_results.json"),"w"),indent=1)
print(json.dumps(out,indent=1))
