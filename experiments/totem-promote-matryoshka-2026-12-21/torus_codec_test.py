"""Does a torus (periodic Fourier) transform compact real embeddings? (2026-12-21)
Data: SciFact docs 5183x768 (nomic v2-moe). Equal-bytes comparison, int8 storage unless noted.
Axes tested:
  DIM axis : 768 dims folded to a 24x32 torus, real 2D Fourier, keep top-k coefficients (shared mask)
  ITEM axis: items ordered (random / hierarchical-tree path / PC1), real Fourier along the item circle
Controls: Matryoshka prefix, PCA, random orthogonal basis (same 'keep top-k by energy' rule).
Metrics: mean cosine(recon, orig), recall@10 with original queries vs reconstructed docs."""
import json, os
import numpy as np

B = r"D:\DWGLS-native-fs\experiments\ann-vs-spanning-2026-12-10\build"
rng = np.random.default_rng(0)
norm = lambda X: X / np.maximum(np.linalg.norm(X, axis=-1, keepdims=True), 1e-12)
meta = json.load(open(os.path.join(B, "meta.json"), encoding="utf-8")); dim = meta["dim"]
X = norm(np.fromfile(os.path.join(B, "docs.f32"), dtype=np.float32).reshape(-1, dim)).astype(np.float64)
Q = norm(np.fromfile(os.path.join(B, "queries.f32"), dtype=np.float32).reshape(-1, dim)).astype(np.float64)
rel = {i: {int(x) for x in r} for i, r in enumerate(meta["rel"]) if r}
qs = sorted(rel); Qs = Q[qs]; N = len(X)

def recall10(R):
    S = Qs @ norm(R).T; top = np.argsort(-S, axis=1)[:, :10]
    return float(np.mean([sum(1 for d in top[i] if d in rel[q]) / min(len(rel[q]), 10) for i, q in enumerate(qs)]))
def cosfid(R): return float(np.mean(np.sum(norm(R) * X, axis=1)))

def quant(C, bits, axis0=True):
    lv = 2 ** (bits - 1) - 1
    sc = 4 * (C.std(axis=0, keepdims=True) if axis0 else C.std()) + 1e-12
    return np.round(np.clip(C / sc, -1, 1) * lv) / lv * sc

def real_dft_basis(n):
    rows = [np.ones(n) / np.sqrt(n)]; t = np.arange(n)
    for k in range(1, (n - 1) // 2 + 1):
        rows += [np.sqrt(2 / n) * np.cos(2 * np.pi * k * t / n), np.sqrt(2 / n) * np.sin(2 * np.pi * k * t / n)]
    if n % 2 == 0: rows.append(((-1.0) ** t) / np.sqrt(n))
    M = np.array(rows); assert np.allclose(M @ M.T, np.eye(n), atol=1e-8); return M

results = []
def add(name, nbytes, R): results.append((name, nbytes, cosfid(R), recall10(R)))

print(f"docs {N} x {dim}; baseline fp32 recall@10 {recall10(X):.4f}")
add("int8 all dims", 768, quant(X, 8)); add("int4 all dims", 384, quant(X, 4))

mu = X.mean(0); U, S_, Vt = np.linalg.svd(X - mu, full_matrices=False); P = Vt            # PCA basis rows
B24, B32 = real_dft_basis(24), real_dft_basis(32)
Cdim = np.einsum("ab,nbc,dc->nad", B24, X.reshape(-1, 24, 32), B32).reshape(N, 768)
Rrot, _ = np.linalg.qr(rng.standard_normal((768, 768))); Crand = X @ Rrot

def topk_recon(C, inv, k, bits=8):
    e = (C ** 2).mean(0); idx = np.argsort(-e)[:k]; K = np.zeros_like(C); K[:, idx] = quant(C[:, idx], bits)
    return inv(K)
inv_dim = lambda K: np.einsum("ba,nbc,cd->nad", B24.T.T if False else B24.T.T, np.zeros((1, 1, 1)), B32.T) if False else \
    np.einsum("ab,nad,dc->nbc", B24, K.reshape(-1, 24, 32), B32).reshape(-1, 768)

for b in (128, 256, 384, 512):
    add(f"Matryoshka prefix int8", b, np.hstack([quant(X[:, :b], 8), np.zeros((N, 768 - b))]))
    Cp = (X - mu) @ P.T
    add("PCA int8", b, topk_recon(Cp, lambda K: K @ P + mu, b))
    add("random-rotation top-k int8", b, topk_recon(Crand, lambda K: K @ Rrot.T, b))
    add("torus FFT (dim axis 24x32) top-k int8", b, topk_recon(Cdim, inv_dim, b))
for p, b in ((0, 384), (256, 512)):
    R = np.hstack([quant(X[:, :p], 8) if p else np.zeros((N, 0)), quant(X[:, p:], 4)])
    add(f"Matryoshka prefix {p} int8 + residual int4", b, R)

# ---- item axis: ordering then Fourier along the item circle ----
def kmeans(Z, k, it=12):
    C = Z[rng.choice(len(Z), k, replace=False)].copy()
    for _ in range(it):
        a = np.argmax(Z @ C.T, axis=1)
        for j in range(k):
            if (a == j).any(): C[j] = norm(Z[a == j].mean(0)[None])[0]
    return C, np.argmax(Z @ C.T, axis=1)
C1, a1 = kmeans(X, 8); key = a1.astype(float) * 1e6
for a in range(8):
    ia = np.where(a1 == a)[0]
    if len(ia) < 8: continue
    C2, a2 = kmeans(X[ia], 8); key[ia] += a2 * 1e3
    for b_ in range(8):
        ib = ia[a2 == b_]
        if len(ib) >= 8:
            C3, a3 = kmeans(X[ib], 8); key[ib] += a3
orders = {"random": rng.permutation(N), "tree path": np.lexsort((rng.random(N), key)), "PC1": np.argsort((X - mu) @ P[0])}
BN = real_dft_basis(N)
for oname, o in orders.items():
    Xs = X[o]; Cn = BN @ Xs; e = (Cn ** 2); sorted_e = np.sort(e.ravel())[::-1]
    for b in (128, 256, 384, 512):
        k = b * N; thr = sorted_e[min(k, e.size) - 1]; m = e >= thr
        K = np.zeros_like(Cn); K[m] = quant(Cn[m][:, None], 8, axis0=False)[:, 0]
        Rs = BN.T @ K; R = np.zeros_like(Rs); R[o] = Rs
        add(f"torus FFT (item axis, order={oname}) top-k int8", b, R)

print(f"{'method':62s} {'B/vec':>5} {'cos':>7} {'rec@10':>7}")
for name, b, c, r in sorted(results, key=lambda t: (t[1], t[0])):
    print(f"{name:62s} {b:5d} {c:7.4f} {r:7.4f}")
print("notes: coefficient index masks / PCA basis / rotation are shared across vectors and not counted;"
      " item-axis masks are per (freq,dim) and also not counted (optimistic).")
