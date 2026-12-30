"""How much of the mixed key is redundant (2026-12-21)

Owner: the card side - see what else can be reduced.

The mixed key stores 12 distinct cards out of 13 and 15 distinct letters out
of 26 as raw fixed-width codes (12*4 + 15*5 = 123 bit). Distinct symbols carry
less than that. This probe computes the exact combinatorial encodings, checks
they are bijective on random keys, and prices the reduction per value.

Measured
  1. exact code space of each part (raw vs ranked)
  2. roundtrip: encode -> decode == original for 200k random keys
  3. bits saved per 64-value block and per value
Nothing is written.
"""
import math
import random

NC, NL = 13, 26
N_CARD, N_LET = 12, 15
BLOCK = 64
rng = random.Random(7)


def perm_rank(seq, base):
    """Lehmer rank of a permutation of distinct values drawn from range(base)."""
    avail = list(range(base))
    r = 0
    for i, v in enumerate(seq):
        j = avail.index(v)
        r = r * (base - i) + j
        avail.pop(j)
    return r


def perm_unrank(r, n, base):
    avail = list(range(base))
    out = []
    for i in range(n):
        f = 1
        for t in range(i + 1, n):
            f *= base - t
        j, r = divmod(r, f)
        out.append(avail.pop(j))
    return out


def comb_rank(seq, base):
    """Colex rank of a sorted subset."""
    r = 0
    for i, v in enumerate(sorted(seq)):
        r += math.comb(v, i + 1)
    return r


def comb_unrank(r, n, base):
    out = []
    for i in range(n, 0, -1):
        v = i - 1
        while math.comb(v + 1, i) <= r:
            v += 1
        out.append(v)
        r -= math.comb(v, i)
    return sorted(out)


raw_card = N_CARD * math.ceil(math.log2(NC))
raw_let = N_LET * math.ceil(math.log2(NL))
card_space = math.perm(NC, N_CARD)
let_space = math.perm(NL, N_LET)
comb_card = math.comb(NC, N_CARD)
comb_let = math.comb(NL, N_LET)

print("1) exact code space")
print(f"  cards  12 of 13 : raw {raw_card:3d} bit | 13P12 = {card_space:,} = {math.log2(card_space):5.2f} bit")
print(f"           split  : set C(13,12)={comb_card} ({math.log2(comb_card):.2f}) + 12! order ({math.log2(math.factorial(12)):.2f})")
print(f"  letters 15 of 26: raw {raw_let:3d} bit | 26P15 = {let_space:,} = {math.log2(let_space):5.2f} bit")
print(f"           split  : set C(26,15)={comb_let} ({math.log2(comb_let):.2f}) + 15! order ({math.log2(math.factorial(15)):.2f})")
raw = raw_card + raw_let
rank_bits = math.ceil(math.log2(card_space)) + math.ceil(math.log2(let_space))
print(f"  total raw {raw} bit -> ranked {rank_bits} bit (save {raw - rank_bits})")

ok = 0
for _ in range(200_000):
    cards = rng.sample(range(NC), N_CARD)
    lets = rng.sample(range(NL), N_LET)
    rc = perm_rank(cards, NC)
    rl = perm_rank(lets, NL)
    sc = comb_rank(cards, NC)
    sl = comb_rank(lets, NL)
    ok += (perm_unrank(rc, N_CARD, NC) == cards and perm_unrank(rl, N_LET, NL) == lets
           and comb_unrank(sc, N_CARD, NC) == sorted(cards)
           and comb_unrank(sl, N_LET, NL) == sorted(lets))
print(f"\n2) roundtrip 200k random keys: {ok}/200000 exact")

print("\n3) price per 64-value block")
print(f"  key raw    {raw:3d} bit = {raw / BLOCK:.3f} bit/value")
print(f"  key ranked {rank_bits:3d} bit = {rank_bits / BLOCK:.3f} bit/value")
print(f"  saved      {raw - rank_bits:3d} bit = {(raw - rank_bits) / BLOCK:.3f} bit/value "
      f"({100 * (raw - rank_bits) / raw:.1f}% of the key)")
print("  for reference: scratch 120 bit = 1.875 bit/value, bf16 slack 10.6 bit/value")
