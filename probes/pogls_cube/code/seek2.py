import itertools, numpy as np
T=[[0,1,14,15],[3,2,13,12],[4,7,8,11],[5,6,9,10]]
H2={(x,y):T[y][x] for x in range(4) for y in range(4)}
def floor_plain(x,y,z): return z*16+H2[(x,y)]
def floor_snake(x,y,z): return z*16+(H2[(x,y)] if z%2==0 else 15-H2[(x,y)])
def hil3(x,y,z,b=2):
    X=[x,y,z]; n=3; M=1<<(b-1); Q=M
    while Q>1:
        P=Q-1
        for i in range(n):
            if X[i]&Q: X[0]^=P
            else:
                t=(X[0]^X[i])&P; X[0]^=t; X[i]^=t
        Q>>=1
    for i in range(1,n): X[i]^=X[i-1]
    t=0; Q=M
    while Q>1:
        if X[n-1]&Q: t^=Q-1
        Q>>=1
    for i in range(n): X[i]^=t
    idx=0
    for bit in range(b-1,-1,-1):
        for i in range(n): idx=(idx<<1)|((X[i]>>bit)&1)
    return idx
def morton(x,y,z,b=2):
    r=0
    for k in range(b): r|=((x>>k)&1)<<(3*k)|((y>>k)&1)<<(3*k+1)|((z>>k)&1)<<(3*k+2)
    return r

def pairs_of(N):
    pts=list(itertools.product(range(N),repeat=3)); out=[]
    for p in pts:
        for d in [(1,0,0),(0,1,0),(0,0,1)]:
            q=tuple(a+b for a,b in zip(p,d))
            if max(q)<N: out.append((p,q))
    return pts,out

def metrics(f,N,label,far=8):
    pts,pr=pairs_of(N); idx={p:f(*p) for p in pts}
    assert sorted(idx.values())==list(range(N**3)),label+" not bijective"
    inv={v:k for k,v in idx.items()}
    jumps=sum(1 for i in range(N**3-1) if sum(abs(u-v) for u,v in zip(inv[i],inv[i+1]))!=1)
    d=np.array([abs(idx[a]-idx[b]) for a,b in pr])
    return idx,inv,d,jumps

print("=== 1) 4^3: serpentine vs plain floor ===")
for name,f in [("floor plain",floor_plain),("floor snake",floor_snake),("hilbert3D",hil3)]:
    idx,inv,d,j=metrics(f,4,name)
    zs=[abs(idx[a]-idx[b]) for a,b in pairs_of(4)[1] if a[2]!=b[2]]
    print(f"{name:12s} jumps={j} mean={d.mean():.2f} max={d.max()} >8:{(d>8).sum()} | z-axis mean={np.mean(zs):.2f} max={max(zs)} >8:{sum(1 for v in zs if v>8)}")

print("\n=== 2) far pairs (gap>8) classified by octant edge ===")
oc=lambda p:(p[0]>>1)|((p[1]>>1)<<1)|((p[2]>>1)<<2)
for name,f in [("hilbert3D",hil3),("floor plain",floor_plain),("floor snake",floor_snake)]:
    idx,inv,d,j=metrics(f,4,name)
    first={}
    for i in range(64):
        o=oc(inv[i]); first.setdefault(o,i)
    order=sorted(first,key=first.get)
    pos={o:i for i,o in enumerate(order)}
    pathedges={frozenset((order[i],order[i+1])) for i in range(7)}
    within=0; onpath=0; capo=0; edges={}
    for a,b in pairs_of(4)[1]:
        if abs(idx[a]-idx[b])<=8: continue
        oa,ob=oc(a),oc(b)
        if oa==ob: within+=1; continue
        e=frozenset((oa,ob)); edges[e]=edges.get(e,0)+1
        if e in pathedges: onpath+=1
        else: capo+=1
    print(f"{name:12s} octant order(first visit)={order}")
    print(f"   far pairs: within-octant={within}  across octant edges on path={onpath}  off path={capo}  (octant-edges touched: {len(edges)}/12)")

print("\n=== 3) 8^3 = 2x2x2 chunks of 4^3 ===")
N=8
def hier(inner):
    def f(x,y,z):
        c=hil3(x>>2,y>>2,z>>2,1)
        return c*64+inner(x&3,y&3,z&3)
    return f
cands={"row-major":lambda x,y,z:z*64+y*8+x,
 "morton 8^3":lambda x,y,z:morton(x,y,z,3),
 "hilbert3D 8^3":lambda x,y,z:hil3(x,y,z,3),
 "chunk>hil3 inner":hier(hil3),
 "chunk>floor plain":hier(floor_plain),
 "chunk>floor snake":hier(floor_snake)}
print(f"{'scheme':18s} jumps  <=8   <=64   >64   max   (share of {len(pairs_of(8)[1])} adjacent pairs)")
for name,f in cands.items():
    idx,inv,d,j=metrics(f,N,name)
    n=len(d)
    print(f"{name:18s} {j:5d}  {100*(d<=8).mean():4.0f}% {100*((d>8)&(d<=64)).mean():4.0f}% {100*(d>64).mean():4.0f}% {d.max():5d}")
