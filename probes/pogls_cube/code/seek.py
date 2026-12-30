import itertools, numpy as np

# --- Hilbert 2D 4x4 ตามตารางในรูป A (x ขวา, y ลง) ---
T = [[0,1,14,15],[3,2,13,12],[4,7,8,11],[5,6,9,10]]   # T[y][x]
H2 = {(x,y):T[y][x] for x in range(4) for y in range(4)}

def floor_idx(x,y,z): return z*16 + H2[(x,y)]

# --- Hilbert 3D มาตรฐาน (Skilling, 2 bits x 3 dims) ---
def hilbert3_idx(x,y,z,b=2):
    X=[x,y,z]; n=3
    M=1<<(b-1); Q=M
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
        for i in range(n):
            idx=(idx<<1)|((X[i]>>bit)&1)
    return idx

def morton(x,y,z):
    r=0
    for b in range(2):
        r|=((x>>b)&1)<<(3*b)|((y>>b)&1)<<(3*b+1)|((z>>b)&1)<<(3*b+2)
    return r
def rowmajor(x,y,z): return z*16+y*4+x

schemes = {
 "row-major": rowmajor,
 "morton": morton,
 "hilbert3D std": hilbert3_idx,
 "hilbert4x4/floor": floor_idx,
}

pts = list(itertools.product(range(4),repeat=3))
pairs=[]
for (x,y,z) in pts:
    for d in [(1,0,0),(0,1,0),(0,0,1)]:
        q=(x+d[0],y+d[1],z+d[2])
        if max(q)<4: pairs.append(((x,y,z),q))
print("adjacent pairs:",len(pairs))

for name,f in schemes.items():
    idx={p:f(*p) for p in pts}
    bij = sorted(idx.values())==list(range(64))
    # inverse round-trip
    inv={v:k for k,v in idx.items()}
    rt = all(f(*inv[i])==i for i in range(64))
    d=np.array([abs(idx[a]-idx[b]) for a,b in pairs])
    far=[(a,b,abs(idx[a]-idx[b])) for a,b in pairs if abs(idx[a]-idx[b])>8]
    # path continuity: consecutive index must be spatial neighbours (L1==1)
    jumps=sum(1 for i in range(63) if sum(abs(u-v) for u,v in zip(inv[i],inv[i+1]))!=1)
    print(f"\n== {name} ==")
    print(f"bijective={bij} roundtrip={rt}  path_jumps(i->i+1 not adjacent)={jumps}")
    print(f"mean|dI|={d.mean():.2f} median={np.median(d):.0f} max={d.max()}  pairs>8: {len(far)} ({100*len(far)/len(pairs):.0f}%)")
    # แยกตามแกน
    for ax,nm in enumerate("xyz"):
        dd=[abs(idx[a]-idx[b]) for a,b in pairs if a[ax]!=b[ax]]
        print(f"  axis {nm}: mean={np.mean(dd):.2f} max={max(dd)}")
    # seam: ก้อน 16 index (chunk) ข้ามกันกี่คู่
    cross=sum(1 for a,b in pairs if idx[a]//16!=idx[b]//16)
    print(f"  pairs crossing 16-chunk boundary: {cross}")
