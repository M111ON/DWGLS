# POC: shared int base + float residual adapters (MoE-like routing)
import numpy as np

rng = np.random.default_rng(42)
scale = 16.0

# Two "models" share one int base
W0 = rng.normal(size=(8,4))
W1 = rng.normal(size=(8,4))

# shared int base from W0
Q = np.round(W0 * scale).astype(np.int8)
base = Q.astype(np.float32) / scale

# float residuals (adapters)
R0 = (W0 - base).astype(np.float32)
R1 = (W1 - base).astype(np.float32)

def route(x):
    # simple router: parity of sum
    return 0 if (x.sum() >= 0) else 1

def forward(x, expert):
    W = base + (R0 if expert == 0 else R1)
    return W @ x

# test
x = rng.normal(size=4)
e = route(x)
y = forward(x, e)
# reference
Wref = W0 if e == 0 else W1
yref = Wref @ x
print("expert", e)
print("y", y)
print("yref", yref)
print("maxdiff", np.abs(y-yref).max())
print("base_int_bytes", Q.nbytes, "residual_bytes", R0.nbytes+R1.nbytes)
