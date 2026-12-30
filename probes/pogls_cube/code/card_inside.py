import itertools, math, random
random.seed(7)
# ---- โครงเดียวกับไฟล์ LetterCube: 12 ขอบ (li) = 12 pair ภายใน ----
P=[(x,y,z) for x in(-1,1) for y in(-1,1) for z in(-1,1)]
mi=lambda p:P.index(tuple(p))
EDGE=[]                      # li -> (mini_a, mini_b)
for k in range(3):
    for a in(-1,1):
        for b in(-1,1):
            pn=[0,0,0];pp=[0,0,0];pn[k]=-1;pp[k]=1
            pn[(k+1)%3]=pp[(k+1)%3]=a;pn[(k+2)%3]=pp[(k+2)%3]=b
            EDGE.append((mi(pn),mi(pp)))
# วงจร octant ของ Hilbert (ปิดวง) บน index ของ mini (m = bit x,y,z)
cyc=[0,4,6,2,3,7,5,1]
cyc_e=[frozenset((cyc[i],cyc[(i+1)%8])) for i in range(8)]
# ลำดับ bit ของ P: x เป็น bit สูงสุด -> ตรวจว่า EDGE ต่างกัน 1 bit จริง
assert all(bin(a^b).count("1")==1 for a,b in EDGE)
rank={}                      # li -> rank
for i,e in enumerate(cyc_e):
    li=next(l for l,(a,b) in enumerate(EDGE) if frozenset((a,b))==e); rank[li]=i+1      # 1..8 ตามลำดับวงจร
capo=[l for l in range(12) if l not in rank]
for j,l in enumerate(capo): rank[l]=9+j                                                   # 9..12
print("A1 cycle edges:",len(cyc_e),"| capo:",len(capo),"| ranks 1-8 cycle order, 9-12 capo, 13 = spare")
cnt=[0]*8
for l in capo: a,b=EDGE[l]; cnt[a]+=1; cnt[b]+=1
print("A2 capo per mini (ต้องเป็น 1 ทุกตัว):",cnt)
RK="A 2 3 4 5 6 7 8 9 10 J Q K".split()
print("A3 rank table li->card:",{l+1:RK[rank[l]-1] for l in range(12)})
# decode: การ์ด -> (mini, mini) -> round trip
inv={rank[l]:EDGE[l] for l in range(12)}
print("A4 decode round trip card->edge->card:",all(rank[next(l for l in range(12) if EDGE[l]==inv[r])]==r for r in inv))

# ---- ส่วน B: grid N^3, ข้างใน = card, ข้างนอก = letter ----
LET=[chr(65+i) for i in range(26)]
N=6; rows={}
def row(k,p):
    key=(k,p[(k+1)%3],p[(k+2)%3])
    if key not in rows:
        g=random.sample(LET[8*k:8*k+8],8); rows[key]={"line":g[:4],"frame":g[4]}
    return rows[key]
cubes={}
for p in itertools.product(range(N),repeat=3):
    outer=[];frame=[]
    for k in range(3):
        r=row(k,p); outer+=r["line"]; frame.append(r["frame"])
    inner=random.sample(range(1,14),12)                  # 12 จาก 13 rank
    cubes[p]={"outer":outer,"frame":frame,"inner":inner}
okj=True
for p,c in cubes.items():
    for k in range(3):
        q=list(p);q[k]+=1;q=tuple(q)
        if q in cubes:
            okj&=(c["outer"][4*k:4*k+4]==cubes[q]["outer"][4*k:4*k+4] and c["frame"][k]==cubes[q]["frame"][k])
print(f"\nB1 grid {N}^3={N**3} cubes: ทุกคู่ติดกันตรง (4 ปลายเส้น + กรอบ):",okj)
print("B2 letters ต่อ cube (outer 12 + frame 3) ไม่ซ้ำ:",all(len(set(c["outer"]+c["frame"]))==15 for c in cubes.values()))
print("B3 card ข้างใน 12 ตัวไม่ซ้ำ:",all(len(set(c["inner"]))==12 for c in cubes.values()))
forced=all((set(range(1,14))-set(c["inner"])).pop() in range(1,14) for c in cubes.values())
# ตรวจ: ซ่อน 1 ใบ แล้ว derive กลับ
hid=0;rec=0
for c in cubes.values():
    i=random.randrange(12); x=c["inner"][i]; rest=c["inner"][:i]+c["inner"][i+1:]
    hid+=1; rec+=((set(range(1,14))-set(rest))-{ (set(range(1,14))-set(c["inner"])).pop() })=={x}
print(f"B4 ซ่อนการ์ด 1 ใบ แล้ว derive จาก 'ตัวที่เหลือ' ได้ถูก {rec}/{hid} cube")
# ตรวจจับข้อผิดพลาด: การ์ดซ้ำ
bad=cubes[(0,0,0)]["inner"][:]; bad[3]=bad[4]
print("B5 การ์ดซ้ำถูกจับได้:",len(set(bad))!=12)

# ---- ส่วน C: ตัวเลขขนาด ----
print("\nC1 จำนวนคีย์ที่ใช้/pool/สำรอง:")
print(f"   ข้างใน card  : 12 / 13 / {13-12}")
print(f"   ข้างนอก letter: 15 / 26 / {26-15}   (แกนละ 8: 4 ปลายเส้น + 1 กรอบ + 3 สำรอง)")
print(f"   (แบบเดิม mini=letter 24 + กรอบ=card 3): letter 24/26 สำรอง 2, card 3/13 สำรอง 10")
inner_new=math.perm(13,12); inner_old=math.perm(14,12)
rowways=math.perm(8,4)*4
print(f"C2 วิธีจัดข้างใน: card 13P12 = {inner_new:,} ({math.log2(inner_new):.1f} bit) vs letter 14P12 = {inner_old:,} ({math.log2(inner_old):.1f} bit)")
print(f"C3 วิธีจัดต่อแถวข้างนอก: 8P4 x 4 (กรอบ) = {rowways:,} ({math.log2(rowways):.1f} bit)")
print(f"C4 alphabet รวม = 26 + 13 = 39 -> {math.log2(39):.2f} bit/คีย์ ; บน 27 คีย์ ต่อ cube = {27*math.log2(39):.0f} bit ถ้าสุ่มเต็มที่")
print("C5 ตัวแปร (b) ข้างใน=ทั้ง 24 pair ของ mini ด้วย card: ต้อง rank x สี = 26 คีย์, สำรอง 2, letter เหลือใช้ 3 จาก 26 (สำรอง 23)")
