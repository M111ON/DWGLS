#!/usr/bin/env python3
"""mmap_bench_tiled.py - tiled/blocked layouts: partial contiguity on both axes.
Tile size (TH hi cells x TL lo cells). Within tile: hi varies fastest.
Tile order: lo-tile outer, hi-tile inner (row-major over tiles).
"""
import mmap, os, time, random, json, tempfile, platform, statistics, sys

CELL=34; S=256; Z=81; FIELD=S*Z*CELL
NF=512
Q=20000; REPS=5

def lvl4(i):
    if i==0: return 4
    L=0;x=i
    while x%4==0: L+=1;x//=4
    return L
hl=[lvl4(i) for i in range(S)]
hi_pos=[0]*S
for p,i in enumerate(sorted(range(S),key=lambda i:(-hl[i],i))): hi_pos[i]=p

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

def tiled_table(TH, TL):
    nht = (S + TH - 1)//TH
    nlt = (Z + TL - 1)//TL
    cells = []
    for lt in range(nlt):
        for ht in range(nht):
            for lw in range(TL):
                for hw in range(TH):
                    z = lt*TL + lw
                    i = ht*TH + hw
                    if z < Z and i < S:
                        cells.append((z, i))
    t = [[0]*S for _ in range(Z)]
    for rank,(z,i) in enumerate(cells):
        t[z][i] = rank
    return t

tbl={"B_lo-major_hi-level": [[z*S + hi_pos[i] for i in range(S)] for z in range(Z)]}
for TH,TL in [(16,8),(8,8),(32,4),(16,4)]:
    tbl["T_%dx%d"%(TH,TL)] = tiled_table(TH,TL)

for n,t in tbl.items(): assert len({t[z][i] for z in range(Z) for i in range(S)})==S*Z, n

def mk_path(t): return [[f*FIELD+t[z][x]*CELL for x in groups[i]] for f,z,i in pq]
def mk_lo(t):   return [[f*FIELD+t[z][i]*CELL for z in range(Z)] for f,i in lq]
def expect_path(): return [[val(f,z,x) for x in groups[i]] for f,z,i in pq]
def expect_lo():   return [[val(f,z,i) for z in range(Z)] for f,i in lq]
EP=expect_path(); EL=expect_lo()

tmp=tempfile.mkdtemp(prefix="mmapbenchtiled_", dir=r"I:\DWGLS-native-fs\experiments\birthday_paradox-2026-11-24")
files={}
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
dummy=os.path.join(tmp,"dummy.bin")
with open(dummy,"wb") as fh: fh.write(os.urandom(NF*FIELD))
Qs={n:{"PATH":mk_path(t),"LO":mk_lo(t)} for n,t in tbl.items()}

def evict():
    with open(dummy,"rb") as fh:
        m=mmap.mmap(fh.fileno(),0,access=mmap.ACCESS_READ)
        s=0
        for i in range(0,len(m),4096): s^=m[i]
        m.close()

def run(m,qs):
    s=0; t0=time.perf_counter()
    for offs in qs:
        for o in offs: s^=m[o]; s^=m[o+CELL-1]
    return time.perf_counter()-t0

for n,fn in files.items():
    with open(fn,"rb") as fh:
        m=mmap.mmap(fh.fileno(),0,access=mmap.ACCESS_READ)
        for qs,ex in ((Qs[n]["PATH"],EP),(Qs[n]["LO"],EL)):
            for offs,e in zip(qs[:2000],ex[:2000]):
                assert [m[o] for o in offs]==e and [m[o+CELL-1] for o in offs]==e, n
        m.close()

res={n:{"PATH":[], "LO":[]} for n in files}; names=list(files)
for rep in range(REPS):
    rnd.shuffle(names)
    for n in names:
        for kind in ("PATH","LO"):
            evict()
            with open(files[n],"rb") as fh:
                m=mmap.mmap(fh.fileno(),0,access=mmap.ACCESS_READ)
                res[n][kind].append(run(m,Qs[n][kind])/Q*1e6)
                m.close()
out={"python":sys.version.split()[0],"platform":platform.platform(),
     "file_MB_each":round(NF*FIELD/1e6,1),"queries":Q,"reps":REPS,
     "unit":"microseconds per query (evicted page cache)",
     "layouts":{n:{k:{"median":round(statistics.median(v),2),"min":round(min(v),2),"max":round(max(v),2)} for k,v in d.items()} for n,d in res.items()}}
for n in files: os.remove(files[n])
os.remove(dummy)
os.rmdir(tmp)
json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"mmap_bench_tiled_results.json"),"w"),indent=1)
print(json.dumps(out,indent=1))