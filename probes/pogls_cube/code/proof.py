import itertools, random
# ---------- ส่วน A: โครงสร้าง cube graph Q3 (8 octant, 12 ขอบ = 12 pair) ----------
E=[frozenset((a,b)) for a in range(8) for b in range(a+1,8) if bin(a^b).count("1")==1]
assert len(E)==12
def cyc_edges(c): return {frozenset((c[i],c[(i+1)%8])) for i in range(8)}
def is_ham_cycle(c): return sorted(c)==list(range(8)) and all(e in E for e in cyc_edges(c))
def matching_ok(c):
    m=[e for e in E if e not in cyc_edges(c)]
    cover=sorted(v for e in m for v in e)
    return len(m)==4 and cover==list(range(8)), m

# วงจรของคุณ: C1..C8 = ไบนารี 0..7
user=[0,1,3,2,6,7,5,4]           # C1,C2,C4,C3,C7,C8,C6,C5
print("A1 user cycle Hamiltonian:",is_ham_cycle(user), "| capo matching perfect:",matching_ok(user)[0],
      "| capo (C labels):",sorted(tuple(sorted(x+1 for x in e)) for e in matching_ok(user)[1]))

# ลำดับ octant จาก Hilbert 3D (first-visit) ที่วัดไว้ก่อนหน้า
hil=[0,4,6,2,3,7,5,1]
print("A2 Hilbert octant order is a path in Q3:",all(frozenset((hil[i],hil[i+1])) in E for i in range(7)),
      "| head-tail closes (0-1 adjacent):",frozenset((hil[0],hil[-1])) in E,
      "| closed = Hamiltonian cycle:",is_ham_cycle(hil),
      "| capo:",sorted(tuple(sorted(e)) for e in matching_ok(hil)[1]))

# สมมูลกันภายใต้สมมาตรของ cube (48 automorphism) ไหม
def autos():
    for perm in itertools.permutations(range(3)):
        for flip in range(8):
            def f(v,perm=perm,flip=flip):
                bits=[(v>>i)&1 for i in range(3)]
                nb=[bits[perm[i]] for i in range(3)]
                return sum(b<<i for i,b in enumerate(nb))^flip
            yield f
def canon(c):
    es=cyc_edges(c); return frozenset(es)
target=canon(hil); found=False
for f in autos():
    if canon([f(v) for v in user])==target: found=True;break
print("A3 user's Gray cycle == Hilbert octant cycle up to cube symmetry:",found)

# ---------- ส่วน B: letter pool 26 คู่ เป็น address ในสายโซ่ ----------
random.seed(1)
LET=[chr(65+i) for i in range(26)]
def make_chain(M):
    chain=[]; entry=random.choice(LET)
    for _ in range(M):
        others=[c for c in LET if c!=entry]            # 25 ตัว
        minor=random.sample(others,24)                  # 24 minor
        exit_=next(c for c in others if c not in minor) # ตำแหน่ง 6 = ตัวที่เหลือ (บังคับ)
        slots=[entry]+minor+[exit_]                     # slot0=entry, 1..24 minor, 25=exit
        chain.append(slots); entry=exit_
    return chain
M=5000; chain=make_chain(M)
bij=all(len(set(s))==26 for s in chain)
joints=all(chain[i][25]==chain[i+1][0] for i in range(M-1))
exit_forced=all(s[25]==(set(LET)-set(s[:25])).pop() for s in chain)
inv=[{c:i for i,c in enumerate(s)} for s in chain]
roundtrip=all(s[inv[k][s[i]]]==s[i] for k,s in enumerate(chain) for i in range(26))
print(f"B1 chain of {M} cubes: letter<->slot bijective per cube={bij}, joints exit==next entry={joints}, exit forced by remaining letter={exit_forced}, lookup round-trip={roundtrip}")

# ตรวจจับข้อผิดพลาด: ถ้าแก้ 1 letter ตัวตรวจ exit ต้องจับได้
bad=[s[:] for s in chain]; k=2500; bad[k][7]=bad[k][8]   # ทำให้ซ้ำ
print("B2 corrupt one minor letter -> detected by bijection check:",len(set(bad[k]))!=26)
bad2=[s[:] for s in chain]; k=100; bad2[k][25]=bad2[k][24] if bad2[k][24]!=bad2[k][25] else bad2[k][23]
print("B3 corrupt exit letter -> detected by forced-exit check:",bad2[k][25]!=(set(LET)-set(bad2[k][:25])).pop())

# ---------- ส่วน C: ขอบเขต address ----------
print(f"C1 letters per cube = 26 (slots) ; cells per 4^3 cube = 64 -> letter alone can name at most 26/64 = {26/64:.0%} of cells (pigeonhole)")
print(f"C2 address bits: letter log2(26)={__import__('math').log2(26):.2f} ; (cube,letter) over {M} cubes = {__import__('math').log2(26*M):.2f} bits")
