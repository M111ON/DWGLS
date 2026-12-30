import itertools, math, random
# ---- สร้างโครงหน้าซ้ำจาก LetterCube_Chain.html ----
P=[(x,y,z) for x in(-1,1) for y in(-1,1) for z in(-1,1)]
mi=lambda p:P.index(tuple(p))
T=[{"m":m,"f":f} for m in range(8) for f in range(6)]
li=0
for k in range(3):
    for a in(-1,1):
        for b in(-1,1):
            pn=[0,0,0];pp=[0,0,0];pn[k]=-1;pp[k]=1
            pn[(k+1)%3]=pp[(k+1)%3]=a;pn[(k+2)%3]=pp[(k+2)%3]=b
            n,q=mi(pn),mi(pp)
            T[n*6+2*k+1].update(pid=li,inn=1);T[q*6+2*k].update(pid=li,inn=1)
            T[n*6+2*k].update(pid=12+li,inn=0);T[q*6+2*k+1].update(pid=12+li,inn=0)
            li+=1
mini=[t for t in T]
inner=[t for t in mini if t.get("inn")==1]; outer=[t for t in mini if t.get("inn")==0]
pids=sorted({t["pid"] for t in mini})
print("A1 mini faces:",len(mini),"| inner:",len(inner),"| outer:",len(outer),"| faces with no pid:",sum(1 for t in mini if "pid" not in t))
print("A2 pid count:",len(pids),"| faces per pid:",{c for c in (sum(1 for t in mini if t['pid']==p) for p in pids)})
print("A3 per mini: inner",{sum(1 for t in mini if t['m']==m and t['inn']==1) for m in range(8)},"outer",{sum(1 for t in mini if t['m']==m and t['inn']==0) for m in range(8)})
frame_faces=6
print("A4 total faces = mini",len(mini),"+ frame",frame_faces,"=",len(mini)+frame_faces,"; pairs =",(len(mini)+frame_faces)//2)

# ---- บัญชี symbol: pool 26 letters x 2 case = 52 ----
minor_pairs=24
print("\nB1 spec (frame: entry+exit only, sides unlabeled):")
print("   pairs per cube =",minor_pairs,"+ entry 1 + exit 1 =",minor_pairs+2,"vs pool 26 -> spare",26-(minor_pairs+2))
print("   symbols present in one cube =",minor_pairs*2+2,"(+2 halves live in prev/next cube) = 52")
print("B2 if all 6 frame faces carry a pair (3 pairs):")
print("   pairs per cube =",minor_pairs+3,"vs pool 26 -> short by",minor_pairs+3-26,"| symbols =",(minor_pairs+3)*2,"(= the 54)")

# ---- ทดสอบ: grid N^3 แบบ row-mode, ทุกคู่ติดกันต้องตรง, ต่อ cube ต้องไม่ซ้ำ ----
random.seed(3)
LET=[chr(65+i) for i in range(26)]; GR=[chr(0x391+i) for i in range(24)]
N=6; rows={}
def row(k,p):
    key=(k,p[(k+1)%3],p[(k+2)%3])
    if key not in rows: rows[key]=random.sample(LET[8*k:8*k+8],4)
    return rows[key]
def build(split):
    cubes={}
    for p in itertools.product(range(N),repeat=3):
        outer_l=[l for a in range(3) for l in row(a,p)]          # 12 outer, ใช้ร่วมตามแถว
        pool=[c for c in LET if c not in outer_l]
        inner_l=random.sample(pool,12)
        cubes[p]=outer_l+inner_l
    return cubes
cubes=build(True)
ok_join=True
for p in cubes:
    for k in range(3):
        q=list(p);q[k]+=1;q=tuple(q)
        if q in cubes:
            a=[cubes[p][4*k+j] for j in range(4)];b=[cubes[q][4*k+j] for j in range(4)]
            ok_join&=(a==b)
print(f"\nC1 grid {N}^3 ({N**3} cubes), every adjacent pair matched on 4 outer lines: {ok_join}")
print("C2 distinct Latin letters per cube (min/max):",min(len(set(c)) for c in cubes.values()),max(len(set(c)) for c in cubes.values()),"(ต้อง 24, เหลือ 2 ตัวว่าง)")
print("C3 spare Latin letters per cube =",26-24,"-> entry/exit ใช้ 2 ตัวนี้พอดี; ถ้าไม่ซ้ำกับ 24 ตัวนั้นต้องมีครบ 26 (ไม่เหลือสำรอง)")

# ---- ต้นทุนการแยก pool ----
print("\nD alphabet size vs bits per letter:")
for extra,name in [(0,"pool เดียว 26"),(3,"แยกกรอบ +3"),(6,"แยกกรอบ +6"),(24,"แยกกรอบ Greek 24")]:
    print(f"   {name:18s} alphabet={26+extra:2d}  bits/letter={math.log2(26+extra):.2f}")
