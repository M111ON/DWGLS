"""LCC pair16 codec (round111): one split rule for writer AND reader (round102 rule).

Operating point chosen by owner direction 2026-12-26 ("tong pai loei" ->
implement; colour may be 256, full 16-bit pair is free size-wise):
    S = 4 symbol variants (unchanged from today's gear byte), C = 256 colours.
    code16 = ((token * S) + symbol) * C + colour,  token 0..63 (52 letters + 12 numbers)
    bit layout high->low: token 6b | symbol 2b | colour 8b = 16b exactly, no pad.

This is a REPARTITION of the existing hi+lo pair, not a wider stream:
with S=4,C=256 the mapping is identity on the stored bytes
(token = hi//4, symbol = hi%4, colour = lo), so seedbytes and the .tess
final files keep exactly the same size. Generic (S,C) supports any other
cut from round110 (e.g. S=1,C=1024) through matching encode/decode pairs.
"""
import numpy as np

POOL = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
DEFAULT_S = 4
DEFAULT_C = 256
TOKENS = 64


def token_label(token):
    token = int(token)
    if not 0 <= token < TOKENS:
        raise ValueError(f"token out of range 0..63: {token}")
    return POOL[token] if token < 52 else str(token - 51)


def _check(S, C):
    if S < 1 or C < 1 or TOKENS * S * C > 65536:
        raise ValueError(f"S={S} C={C}: {TOKENS*S*C} codes exceed one 16-bit pair")


def encode_components(token, symbol, colour, S=DEFAULT_S, C=DEFAULT_C):
    _check(S, C)
    if not (0 <= token < TOKENS and 0 <= symbol < S and 0 <= colour < C):
        raise ValueError(f"component out of range: token={token} symbol={symbol} colour={colour} S={S} C={C}")
    return ((int(token) * S) + int(symbol)) * C + int(colour)


def decode_components(code, S=DEFAULT_S, C=DEFAULT_C):
    _check(S, C)
    code = int(code)
    if not 0 <= code < TOKENS * S * C:
        raise ValueError(f"code out of range for S={S} C={C}: {code}")
    token, rem = divmod(code, S * C)
    symbol, colour = divmod(rem, C)
    return token, symbol, colour


def split_components(codes, S=DEFAULT_S, C=DEFAULT_C):
    """Vectorized reader side: code16 array -> (token, symbol, colour) arrays."""
    _check(S, C)
    codes = np.asarray(codes).astype(np.int64)
    if codes.size and (codes.min() < 0 or codes.max() >= TOKENS * S * C):
        raise ValueError(f"codes out of range for S={S} C={C}")
    token, rem = divmod(codes, S * C)
    symbol, colour = divmod(rem, C)
    return token, symbol, colour


def join_components(token, symbol, colour, S=DEFAULT_S, C=DEFAULT_C):
    """Vectorized writer side: component arrays -> code16 array."""
    _check(S, C)
    token = np.asarray(token).astype(np.int64)
    symbol = np.asarray(symbol).astype(np.int64)
    colour = np.asarray(colour).astype(np.int64)
    if not (np.all((0 <= token) & (token < TOKENS)) and np.all((0 <= symbol) & (symbol < S))
            and np.all((0 <= colour) & (colour < C))):
        raise ValueError("component out of range")
    return ((token * S) + symbol) * C + colour


def pair_bytes(code16):
    """code16 -> (hi, lo) stream bytes, the existing pair layout."""
    code16 = np.asarray(code16).astype(np.int64)
    return (code16 >> 8).astype(np.uint8), (code16 & 0xFF).astype(np.uint8)


def from_pair_bytes(hi, lo):
    return (np.asarray(hi).astype(np.int64) << 8) | np.asarray(lo).astype(np.int64)


def seedbytes_of(codes):
    """Interleaved hi,lo stream exactly as wk_lcc_seedbytes.bin / round65 feed."""
    hi, lo = pair_bytes(codes)
    out = np.empty(2 * len(hi), dtype=np.uint8)
    out[0::2] = hi
    out[1::2] = lo
    return out


def codes_of_seedbytes(stream):
    """Reader side of the interleaved stream: pairs -> code16 values."""
    stream = np.asarray(stream, dtype=np.uint8)
    if len(stream) % 2:
        raise ValueError("seedbytes length must be even (hi,lo pairs)")
    return from_pair_bytes(stream[0::2], stream[1::2])
