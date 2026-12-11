"""Spectral signature probe (2026-12-11)

Is |DFT(v)| a usable anchor signature? Data: the real anchor centroid table
(K=64, dim=768) that core/anchor_route.h loads (kv_anchors.bin).

Receipts printed:
  A. shift invariance - a circular shift of v leaves |DFT(v)| unchanged
  B. neighbour keeping - exact top-8 neighbours vs magnitude space, against
     controls of the same dimension (random projection, plain prefix dims)
  C. phase recovery - the shift is recoverable from the phase, so magnitude
     can be the bucket and phase the refinement
  D. variants - log / power / low-k only, and a random-vector sanity control

No files are written.
"""
import struct
import numpy as np

PATH = r"I:/tools/ann/data/memcore/kv_anchors.bin"
raw = open(PATH, "rb").read()
magic, K, dim, ntr, _ck = struct.unpack("<5I", raw[:20])
assert magic == 0x414E4352, "not an anchor file"
C = np.frombuffer(raw[20:20 + K * dim * 4], dtype="<f4").reshape(K, dim).astype(np.float64)
print(f"anchors K={K} dim={dim} ntrained={ntr}")

def nrm(X):
    return X / np.linalg.norm(X, axis=1, keepdims=True)

Cn = nrm(C)
k = 8

def knn(D):
    D = D.copy()
    np.fill_diagonal(D, np.inf)
    return np.argsort(D, axis=1)[:, :k]

def overlap(A, B):
    return float(np.mean([len(set(a) & set(b)) / k for a, b in zip(A, B)]))

def sqd(X):
    return ((X[:, None, :] - X[None, :, :]) ** 2).sum(-1)

exact = knn(1 - Cn @ Cn.T)

M = np.abs(np.fft.rfft(Cn, axis=1))                    # (K, 385)
mag = knn(sqd(M))

rng = np.random.default_rng(0)
rand = knn(sqd(Cn @ rng.normal(size=(dim, M.shape[1]))))   # same dim as the spectrum
first = knn(sqd(Cn[:, :M.shape[1]]))                       # plain prefix dims

print(f"B. overlap@8 with exact:  magnitude {overlap(exact, mag):.3f} | "
      f"random-proj-385 {overlap(exact, rand):.3f} | first-385-dims {overlap(exact, first):.3f}")

worst = 0.0
for s in (1, 37, 137, 384, 767):
    d = np.abs(M - np.abs(np.fft.rfft(np.roll(Cn, s, axis=1), axis=1))).max()
    worst = max(worst, float(d))
    print(f"A. shift {s:3d}: max|m - m'| = {d:.3e}")

fails = tot = 0
for i in range(K):
    for s in (1, 37, 137, 384):
        xc = np.fft.irfft(np.conj(np.fft.rfft(Cn[i])) * np.fft.rfft(np.roll(Cn[i], s)), n=dim)
        tot += 1
        if int(np.argmax(xc)) != s:
            fails += 1
print(f"C. phase shift-recovery: {tot - fails}/{tot} exact, worst |m-m'| {worst:.1e}")

F = M
variants = {
    "|F|": F,
    "|F|^2": F ** 2,
    "log1p|F|": np.log1p(F),
    "|F| k<=64": F[:, :65],
    "|F| k<=16": F[:, :17],
    "real part": np.fft.rfft(Cn, axis=1).real,
}
print("D. variants")
for n, X in variants.items():
    print(f"   {n:12s} overlap@8 = {overlap(exact, knn(sqd(X))):.3f}")

R = nrm(np.random.default_rng(1).normal(size=(K, dim)))
exactR = knn(1 - R @ R.T)
FR = np.abs(np.fft.rfft(R, axis=1))
print(f"   {'random vecs':12s} overlap@8 = {overlap(exactR, knn(sqd(FR))):.3f}"
      f"  (chance ~{k/(K-1):.3f})")
