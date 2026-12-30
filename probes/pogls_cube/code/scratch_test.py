import numpy as np, itertools, hashlib, random
rng=np.random.default_rng(5); random.seed(5)
# ---- โครง seam: 12 ขอบ octant (ระหว่าง mini 2 ก้อน) -> คีย์การ์ด 1..12, 13 = สำรอง ----
oc=lambda x,y,z:(x>>1)*4+(y>>1)*2+(z>>1)
EDGES=[];
for k in range(3):
    for a in(0,1):
        for b in(0,1):
            lo=[0,0,0];hi=[0,0,0];hi[k]=1;lo[(k+1)%3]=hi[(k+1)%3]=a;lo[(k+2)%3]=hi[(k+2)%3]=b
            EDGES.append((lo[0]*4+lo[1]*2+lo[2],hi[0]*4+hi[1]*2+hi[2]))
CYC=[0,4,6,2,3,7,5,1]
key=lambda a,b:(min(a,b),max(a,b))
pos={key(CYC[i],CYC[(i+1)%8]):i+1 for i in range(8)}
CARD={};c=9
for e in EDGES:
    CARD[e]=pos.get(key(*e)) or c
    if key(*e) not in pos: c+=1
assert sorted(CARD.values())==list(range(1,13)) and all(bin(a^b).count("1")==1 for a,b in EDGES)
SLOT={r:i for i,(e,r) in enumerate(CARD.items())}      # card rank -> scratch slot index 0..11
# ---- container: 64 cell fp16 + 12 seam slots (card-keyed) + 3 frame slots (letter-keyed) ----
class Box:
    def __init__(s): s.cell=rng.standard_normal(64).astype(np.float16); s.seam=np.zeros(12,np.uint16); s.frame=np.zeros(3,np.uint16)
h=lambda b:hashlib.sha1(b.cell.tobytes()).hexdigest()
# 1) isolation: เขียน/อ่าน seam ผ่านการ์ดคีย์ 5000 ก้อน
N=5000; boxes=[Box() for _ in range(N)]; before=[h(b) for b in boxes]
vals=[]; 
for b in boxes:
    v={r:int(rng.integers(0,65536)) for r in range(1,13)}; vals.append(v)
    for r,x in v.items(): b.seam[SLOT[r]]=x
iso=all(h(b)==before[i] for i,b in enumerate(boxes))
rt=all(int(b.seam[SLOT[r]])==vals[i][r] for i,b in enumerate(boxes) for r in range(1,13))
print(f"1) seam write/read through card key, {N} boxes: cells unchanged={iso}  readback exact={rt}  (12 slots x 16 bit per box)")
print("   slot index <-> card bijective:",len(set(SLOT.values()))==12)
# 2) carry ข้ามก้อน: ผ่านข้อต่อ (pair) ในแถว, นับ +1 ต่อก้อน
L=3000; row=[Box() for _ in range(L)]; before=[h(b) for b in row]
joint=[0]*(L+1)                      # joint[i] = pair ระหว่างก้อน i-1 กับ i (เห็นจากทั้งสองฝั่งผ่าน letter เดียวกัน)
joint[0]=1234
for i,b in enumerate(row):
    v=joint[i]; b.frame[0]=v         # อ่านจากฝั่ง − (หน้ากรอบ/ปลายเส้นของตัวเอง)
    joint[i+1]=(int(b.frame[0])+1)&0xFFFF   # เขียนฝั่ง +
print(f"2) carry along a row of {L} boxes: final={joint[L]} expected={(1234+L)&0xFFFF} -> {'OK' if joint[L]==(1234+L)&0xFFFF else 'FAIL'} ; cells unchanged={all(h(b)==before[i] for i,b in enumerate(row))}")
# 3) ถ้าไม่จองที่ (vertex เป็นค่าเสมือน เฉลี่ยจาก 8 cell) แล้วเขียน scratch ลงไป
print("3) no reserved slot: write scratch s to a virtual vertex = shift its 8 cells by (s-mean)/8")
vert=[(1,1,1)]; idx=lambda x,y,z:x*16+y*4+z
b=Box(); orig=b.cell.copy()
nb=[idx(1+i,1+j,1+k) for i in(0,1) for j in(0,1) for k in(0,1)]
s=np.float16(0.75); cur=float(np.mean(orig[nb].astype(np.float32))); d=np.float16((float(s)-cur)/8)
w=b.cell.copy(); w[nb]=(w[nb].astype(np.float16)+d)
print(f"   while holding scratch: max |cell change| = {float(np.max(np.abs(w.astype(np.float32)-orig.astype(np.float32)))):.4f}  (cells read wrong during carry)")
w2=w.copy(); w2[nb]=(w2[nb]-d)
print(f"   after undo in fp16: max restore error = {float(np.max(np.abs(w2.astype(np.float32)-orig.astype(np.float32)))):.2e}  exact={np.array_equal(w2,orig)}")
oi=orig.view(np.uint16).copy(); ww=oi.copy(); sv=np.uint16(40000); ww[nb]=(ww[nb].astype(np.uint32)+int(sv))&0xFFFF; back=ww.copy(); back[nb]=(back[nb].astype(np.int64)-int(sv))&0xFFFF
print(f"   integer-modular (add/sub on raw 16-bit): restore exact={np.array_equal(back.astype(np.uint16),oi)}, but cells corrupted while held")
# 4) ต้นทุนหน่วยความจำ
cell_bits=64*16; seam_bits=15*16
print(f"4) memory: cells {cell_bits} bit/box + reserved slots {seam_bits} bit/box = +{100*seam_bits/cell_bits:.1f}% (16-bit slots); 8-bit slots = +{100*15*8/cell_bits:.1f}%")
print(f"   addressing overhead (keys, 123 bit) = +{100*123/cell_bits:.1f}% ; both = +{100*(123+seam_bits)/cell_bits:.1f}%")
