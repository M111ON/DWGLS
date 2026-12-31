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


# ── Wider gear unit (>16-bit), LAB item5 (2026-12-31) ──────────────────────
# Same split rule, wider code space: code = ((token*S)+symbol)*C+colour with
# TOKENS*S*C <= 256**width_bytes. The pair16 API above is untouched (its
# _check still refuses >65536 codes; old seeds byte-identical). Wide codes
# pack little-endian in width_bytes; width_bytes=2 reproduces the exact
# pair16 code VALUES (byte order differs: LE vs hi,lo — use pack_wide(2)
# only where the LE layout is the agreed stream, seedbytes_of for hi,lo).
# Token layer anchor: token = code // (S*C) at every width/cut, so a reader
# that only needs letters decodes identically from any widened stream.

def _check_wide(S, C, width_bytes):
    if S < 1 or C < 1:
        raise ValueError(f"S={S} C={C}: must be >=1")
    if width_bytes < 2 or width_bytes > 8:
        raise ValueError(f"width_bytes={width_bytes}: must be 2..8")
    if TOKENS * S * C > 256 ** width_bytes:
        raise ValueError(f"S={S} C={C}: {TOKENS*S*C} codes exceed {width_bytes*8}-bit gear")


def encode_wide(token, symbol, colour, S=DEFAULT_S, C=DEFAULT_C, width_bytes=3):
    _check_wide(S, C, width_bytes)
    if not (0 <= token < TOKENS and 0 <= symbol < S and 0 <= colour < C):
        raise ValueError(f"component out of range: token={token} symbol={symbol} colour={colour} S={S} C={C}")
    return ((int(token) * S) + int(symbol)) * C + int(colour)


def decode_wide(code, S=DEFAULT_S, C=DEFAULT_C, width_bytes=3):
    _check_wide(S, C, width_bytes)
    code = int(code)
    if not 0 <= code < TOKENS * S * C:
        raise ValueError(f"code out of range for S={S} C={C}: {code}")
    token, rem = divmod(code, S * C)
    symbol, colour = divmod(rem, C)
    return token, symbol, colour


def split_wide(codes, S=DEFAULT_S, C=DEFAULT_C, width_bytes=3):
    """Vectorized reader: wide codes -> (token, symbol, colour) arrays."""
    _check_wide(S, C, width_bytes)
    codes = np.asarray(codes).astype(np.int64)
    if codes.size and (codes.min() < 0 or codes.max() >= TOKENS * S * C):
        raise ValueError(f"codes out of range for S={S} C={C}")
    token, rem = divmod(codes, S * C)
    symbol, colour = divmod(rem, C)
    return token, symbol, colour


def join_wide(token, symbol, colour, S=DEFAULT_S, C=DEFAULT_C, width_bytes=3):
    """Vectorized writer: component arrays -> wide codes."""
    _check_wide(S, C, width_bytes)
    token = np.asarray(token).astype(np.int64)
    symbol = np.asarray(symbol).astype(np.int64)
    colour = np.asarray(colour).astype(np.int64)
    if not (np.all((0 <= token) & (token < TOKENS)) and np.all((0 <= symbol) & (symbol < S))
            and np.all((0 <= colour) & (colour < C))):
        raise ValueError("component out of range")
    return ((token * S) + symbol) * C + colour


def feed_wide(token, symbol, colour, S=DEFAULT_S, C=DEFAULT_C, width_bytes=3):
    """Feeder (writer side): component arrays -> wide LE stream.

    The one composed path a feeder calls: join_wide + pack_wide, same
    split rule as read_wide. Widths/cuts beyond the 16-bit pair work
    here (pair16 seedbytes_of remains the hi,lo layout for old seeds)."""
    return pack_wide(join_wide(token, symbol, colour, S, C, width_bytes), width_bytes)


def read_wide(stream, S=DEFAULT_S, C=DEFAULT_C, width_bytes=3):
    """Feeder reader side: wide LE stream -> (token, symbol, colour)."""
    return split_wide(unpack_wide(stream, width_bytes), S, C, width_bytes)


def pack_wide(codes, width_bytes=3):
    """Wide codes -> little-endian width_bytes stream."""
    codes = np.asarray(codes).astype(np.uint64).ravel()
    if codes.size and codes.max() >= 256 ** width_bytes:
        raise ValueError(f"code exceeds {width_bytes*8}-bit gear")
    le = codes.view(np.uint8).reshape(len(codes), 8)[:, :width_bytes]
    return le.tobytes()


def unpack_wide(stream, width_bytes=3):
    """Little-endian width_bytes stream -> wide codes."""
    b = np.frombuffer(bytes(stream), dtype=np.uint8)
    if len(b) % width_bytes:
        raise ValueError("stream length must be a multiple of width_bytes")
    pad = np.zeros((len(b) // width_bytes, 8), dtype=np.uint8)
    pad[:, :width_bytes] = b.reshape(-1, width_bytes)
    return pad.view(np.uint64).ravel().astype(np.int64)
