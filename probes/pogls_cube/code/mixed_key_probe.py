"""Mixed letter/card key probe (2026-12-21)

Newest letter-pair version mixes cards and letters in one 27-position key.
This probe measures what the mix costs and what it buys.

Model
  one cube = 27 pair positions. Pure versions fill all 27 from one alphabet.
  Mixed: 12 positions are cards (1..13 ranks), 15 are letters (A..Z), with the
  card positions fixed by the inside/outside split (the layout in card_inside.py).

Measured
  1. capacity: log2 of the code space per version
  2. detection: 1 card, 1 letter, card<->letter, 1 bit, 2 compensated,
     swap 2 - for the free checks (distinctness, missing card, XOR letters,
     card-sum mod 13) and CRC-16
Nothing is written.
"""
import math
import random

NC, NL = 13, 26
NPAIR = 27
NCARD_MIX = 12
N = 200_000
rng = random.Random(7)


def crc16(vals, poly=0x1021):
    c = 0xFFFF
    for b in vals:
        c ^= (b & 0xFF) << 8
        for _ in range(8):
            c = ((c << 1) ^ poly) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


print("1) capacity per cube (log2 of the code space)")
cap = {
    "pure letter 27": NPAIR * math.log2(NL),
    "pure card 27": NPAIR * math.log2(NC),
    "mixed 12 card + 15 letter (fixed positions)": NCARD_MIX * math.log2(NC) + (NPAIR - NCARD_MIX) * math.log2(NL),
    "mixed, card positions free C(27,12)": math.log2(math.comb(NPAIR, NCARD_MIX)) + NCARD_MIX * math.log2(NC) + (NPAIR - NCARD_MIX) * math.log2(NL),
}
for k, v in cap.items():
    print(f"  {k:48s} {v:6.2f} bit")


def make_key():
    cards = rng.sample(range(NC), NCARD_MIX)
    lets = rng.sample(range(NL), NPAIR - NCARD_MIX)
    return cards, lets


def checks(cards, lets, ref):
    cm = sum(1 << c for c in cards)
    lm = sum(1 << l for l in lets)
    ok = cm.bit_count() == NCARD_MIX and lm.bit_count() == NPAIR - NCARD_MIX
    missing = cm ^ ((1 << NC) - 1)
    return {"distinct": not ok,
            "missing": missing != ref[0],
            "xor let": (sum(lets) & 31) != ref[1],
            "sum card": (sum(cards) % 13) != ref[2],
            "crc16": crc16([c * 2 for c in cards] + [c * 2 + 1 for c in lets]) != ref[3]}


def ref_of(cards, lets):
    return (sum(1 << c for c in range(NC)) ^ sum(1 << c for c in cards),
            sum(lets) & 31, sum(cards) % 13,
            crc16([c * 2 for c in cards] + [c * 2 + 1 for c in lets]))


def corrupt(kind):
    cards, lets = make_key()
    ref = ref_of(cards, lets)
    if kind == "1 card":
        i = rng.randrange(NCARD_MIX)
        cards[i] = rng.choice([v for v in range(NC) if v != cards[i]])
    elif kind == "1 letter":
        i = rng.randrange(len(lets))
        lets[i] = rng.choice([v for v in range(NL) if v != lets[i]])
    elif kind == "card<->letter":
        i, j = rng.randrange(NCARD_MIX), rng.randrange(len(lets))
        cards[i], lets[j] = lets[j] % NC, cards[i]
    elif kind == "2 cards compensated":
        i, j = rng.sample(range(NCARD_MIX), 2)
        d = rng.randrange(1, NC)
        cards[i] = (cards[i] + d) % NC
        cards[j] = (cards[j] - d) % NC
    elif kind == "swap 2":
        i, j = rng.sample(range(NCARD_MIX), 2)
        cards[i], cards[j] = cards[j], cards[i]
    elif kind == "1 bit":
        vals = [(c, 4, 1) for c in cards] + [(l, 5, 0) for l in lets]
        i = rng.randrange(len(vals))
        v, w, is_card = vals[i]
        v ^= 1 << rng.randrange(w)
        if is_card:
            cards[i] = v % NC
        else:
            lets[i - NCARD_MIX] = v % NL
    return cards, lets, ref


KINDS = ("1 card", "1 letter", "card<->letter", "1 bit", "2 cards compensated", "swap 2")
CHECKS = ("distinct", "missing", "xor let", "sum card", "crc16")
print(f"\n2) detection (%) over {N // 4} corruptions per kind")
print(f"  {'kind':22s} " + " ".join(f"{c:>9s}" for c in CHECKS))
for kind in KINDS:
    tot = {c: 0 for c in CHECKS}
    n = N // 4
    for _ in range(n):
        r = checks(*corrupt(kind))
        for c in tot:
            tot[c] += r[c]
    print(f"  {kind:22s} " + " ".join(f"{100 * tot[c] / n:8.2f}%" for c in CHECKS))
