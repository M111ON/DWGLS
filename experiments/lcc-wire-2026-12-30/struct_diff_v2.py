"""Structural diff: base vs v1 vs v2 merged safetensors (per-tensor bf16).

For each model dir triple, loads tensors by name (sharded OK) and reports,
per pair (base->v1, base->v2, v1->v2): %elements changed, mean/max |delta|,
grouped by role (self_attn / linear_attn / mlp / other) using the effective
delta magnitude; also top-5 layers by mean|delta| for the v1->v2 pair.
Usage: python struct_diff_v2.py <base_dir> <v1_dir> <v2_dir> <label>
"""
import json, struct, sys
from collections import defaultdict
from pathlib import Path
import numpy as np

def load_dir(d: Path):
    out = {}
    for p in sorted(d.glob("*.safetensors")):
        with open(p, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            hdr = json.loads(f.read(n))
            off0 = 8 + n
        for k, v in hdr.items():
            if k == "__metadata__":
                continue
            out[k] = (p, off0 + v["data_offsets"][0], v["data_offsets"][1] - v["data_offsets"][0], v["dtype"], tuple(v["shape"]))
    return out

def read(t):
    p, off, size, dt, shape = t
    with open(p, "rb") as f:
        f.seek(off); raw = f.read(size)
    if dt == "BF16":
        u = np.frombuffer(raw, dtype="<u2").astype("<u4") << 16
        return u.view("<f4")
    if dt == "F32":
        return np.frombuffer(raw, dtype="<f4")
    if dt == "F16":
        return np.frombuffer(raw, dtype="<f2").astype("<f4")
    raise ValueError(dt)

def role_of(name):
    if "self_attn" in name: return "self_attn"
    if "linear_attn" in name: return "linear_attn"
    if ".mlp." in name: return "mlp"
    return "other"

def layer_of(name):
    import re
    m = re.search(r"\.layers\.(\d+)\.", name)
    return int(m.group(1)) if m else -1

def main():
    base_d, v1_d, v2_d, label = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
    B, V1, V2 = load_dir(base_d), load_dir(v1_d), load_dir(v2_d)
    names = sorted(set(B) & set(V1) & set(V2))
    print(f"== {label}: common tensors {len(names)} (base {len(B)} v1 {len(V1)} v2 {len(V2)})")
    pairs = [("base->v1", B, V1), ("base->v2", B, V2), ("v1->v2", V1, V2)]
    agg = {p[0]: {"n": 0, "chg": 0, "abs": 0.0, "mx": 0.0} for p in pairs}
    by_role = {p[0]: defaultdict(lambda: [0, 0, 0.0]) for p in pairs}
    by_layer_v12 = defaultdict(lambda: [0, 0.0])
    touched = {"v1": 0, "v2": 0, "both": 0, "v1only": 0, "v2only": 0}
    for nm in names:
        tb, t1, t2 = read(B[nm]), read(V1[nm]), read(V2[nm])
        d1, d2, d12 = t1 - tb, t2 - tb, t2 - t1
        c1 = int(np.count_nonzero(d1)); c2 = int(np.count_nonzero(d2)); c12 = int(np.count_nonzero(d12))
        if c1: touched["v1"] += 1
        if c2: touched["v2"] += 1
        if c1 and c2: touched["both"] += 1
        elif c1: touched["v1only"] += 1
        elif c2: touched["v2only"] += 1
        for pname, d, c in (("base->v1", d1, c1), ("base->v2", d2, c2), ("v1->v2", d12, c12)):
            a = agg[pname]; a["n"] += d.size; a["chg"] += c; a["abs"] += float(np.abs(d).sum()); a["mx"] = max(a["mx"], float(np.abs(d).max()))
            r = by_role[pname][role_of(nm)]; r[0] += d.size; r[1] += c; r[2] += float(np.abs(d).sum())
        L = layer_of(nm)
        if L >= 0:
            bl = by_layer_v12[L]; bl[0] += d12.size; bl[1] += float(np.abs(d12).sum())
    print("touched tensors:", touched)
    for pname, a in agg.items():
        print(f"{pname}: changed {a['chg']/a['n']*100:.2f}%  mean|d| {a['abs']/a['n']:.6f}  max|d| {a['mx']:.6f}")
        for role, (n, c, s) in sorted(by_role[pname].items()):
            print(f"   {role:<12} changed {c/n*100:6.2f}%  mean|d| {s/n:.6f}")
    top = sorted(by_layer_v12.items(), key=lambda kv: kv[1][1] / kv[1][0], reverse=True)[:5]
    print("v1->v2 top layers by mean|d|:", [(l, round(s / n, 6)) for l, (n, s) in top])
    bot = sorted(by_layer_v12.items(), key=lambda kv: kv[1][1] / kv[1][0])[:3]
    print("v1->v2 bottom layers by mean|d|:", [(l, round(s / n, 6)) for l, (n, s) in bot])

if __name__ == "__main__":
    main()
