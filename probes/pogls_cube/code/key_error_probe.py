# ตรวจความผิดพลาดของคีย์ LetterCube: 1 ก้อน = การ์ด 12 ใบ (จาก 13) + letter 15 ตัว (จาก 26) = 123 bit
# เทียบตัวตรวจ "ฟรี/ถูก" กับ CRC-16 (16 bit):
#   C1 distinctness (0 bit)          - ค่าซ้ำ/หลุดช่วง
#   C2 missing card (4 bit)         - ใบที่เหลือ derive ได้ = ตัวตรวจ (handoff: 216/216)
#   C3 XOR ของ letter (5 bit)
#   C4 CRC-16 (16 bit)
import random
NC, NL = 13, 26
NB = 12 * 4 + 15 * 5

def crc16(vals, poly=0x1021):
    c = 0xFFFF
    for b in vals:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ poly) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c

def pack(cards, lets):
    return cards + lets

def checks(cards, lets, ref):
    cm = sum(1 << c for c in cards) if all(0 <= c < NC for c in cards) else -1
    lm = sum(1 << l for l in lets) if all(0 <= l < NL for l in lets) else -1
    ok = cm >= 0 and cm.bit_count() == 12 and lm >= 0 and lm.bit_count() == 15
    missing = (cm ^ 0x1FFF) if cm >= 0 else -1
    return {"C1 distinct": not ok,
            "C2 missing": missing != ref[0],
            "C3 xor": (sum(lets) & 31) != ref[1],
            "C4 crc16": crc16(pack(cards, lets)) != ref[2]}

rng = random.Random(7); N = 200_000
def make_key():
    cards = rng.sample(range(NC), 12); lets = rng.sample(range(NL), 15)
    ref = ((sum(1 << c for c in range(NC)) ^ sum(1 << c for c in cards)), sum(lets) & 31, crc16(pack(cards, lets)))
    return cards, lets, ref

def corrupt(kind):
    cards, lets, ref = make_key()
    if kind == "1 card":
        i = rng.randrange(12); cards[i] = rng.choice([v for v in range(NC) if v != cards[i]])
    elif kind == "1 letter":
        i = rng.randrange(15); lets[i] = rng.choice([v for v in range(NL) if v != lets[i]])
    elif kind == "2 cards ชดเชย":
        i, j = rng.sample(range(12), 2); d = rng.randrange(1, NC)
        cards[i] = (cards[i] + d) % NC; cards[j] = (cards[j] - d) % NC
    elif kind == "สลับ 2 ใบ":
        i, j = rng.sample(range(12), 2); cards[i], cards[j] = cards[j], cards[i]
    elif kind == "1 bit":
        bits = []
        for v in cards: bits += [(v >> b) & 1 for b in (3, 2, 1, 0)]
        for v in lets: bits += [(v >> b) & 1 for b in (4, 3, 2, 1, 0)]
        bits[rng.randrange(NB)] ^= 1
        j = 0; cards = []; lets = []
        for _ in range(12): cards.append(sum(bits[j + q] << (3 - q) for q in range(4))); j += 4
        for _ in range(15): lets.append(sum(bits[j + q] << (4 - q) for q in range(5))); j += 5
    return cards, lets, ref

print(f"{'รูปแบบความผิด':18s} | " + " | ".join(f"{c:11s}" for c in ("C1 distinct", "C2 missing", "C3 xor", "C4 crc16")))
for kind in ("1 card", "1 letter", "1 bit", "2 cards ชดเชย", "สลับ 2 ใบ"):
    tot = {c: 0 for c in ("C1 distinct", "C2 missing", "C3 xor", "C4 crc16")}
    for _ in range(N // 4):
        r = checks(*corrupt(kind))
        for c in tot: tot[c] += r[c]
    n = N // 4
    print(f"{kind:18s} | " + " | ".join(f"{100*tot[c]/n:10.2f}%" for c in tot))
