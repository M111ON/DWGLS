#!/usr/bin/env python3
"""shell_dims_ann_experiment.py - Apply shell-per-dim (torus form) addressing to ANN
index layout and measure page-touch / search latency vs row-major.

Structural only: no real weights, no value access. Tests whether the DWGLS
shell-per-dim torus layout improves cache/page locality for ANN read patterns
(one vector all dims, block of vectors, single-dim column) and cosine search.
"""
import json, math, time
import numpy as np

PAGE = 4096
ELEM = 2  # fp16

def build_shell_map(N, D, plan, gear):
    # plan: list of (n_shells, dims_per_shell); returns addr(v,d)->slot index (in flat shell buffer)
    # shells stacked: base offsets accumulated by cap (12^L). Use 3/4 quad caps from helix POC (3^L) for simplicity.
    # We'll use cap = 3**L with L = ceil(log3(N*g)).
    def cap_level(need):
        L=0; c=1
        while c < need: L+=1; c*=3
        return L, c
    shells=[]; dim=0; base=0
    for (n, g) in plan:
        for _ in range(n):
            need = N*g
            L, cap = cap_level(need)
            G = gear(cap)
            shells.append(dict(first_dim=dim, g=g, L=L, cap=cap, G=G, base=base))
            dim += g
            base += cap
            assert dim <= D
    assert dim == D, (dim, D)
    # locate
    def locate(v, d):
        for sh in shells:
            if sh["first_dim"] <= d < sh["first_dim"]+sh["g"]:
                j = d - sh["first_dim"]
                rank = (v*sh["g"] + j + shells.index(sh)*sh["G"]) % sh["cap"]
                return sh["base"] + rank
        raise ValueError("dim oor")
    return shells, locate

def gear_one(cap): return 1
def gear_37(cap): return 37 if math.gcd(37, cap)==1 else 1
def gear_golden(cap):
    g0=int(round(cap/1.6180339887))
    for d in range(0, cap):
        for sign in (-1,1):
            g = g0 + sign*d
            if 1<=g<cap and math.gcd(g,cap)==1: return g
    return 1

def pages_of(addrs):
    return len({a//PAGE for a in addrs})

def main():
    N = 2048
    D = 48
    plan = [(12, 4)]  # 12 shells x 4 dims = 48
    out = {"N":N, "D":D, "plan":plan, "PAGE":PAGE}

    # --- build layouts ---
    # row-major: slot = (v*D + d)*ELEM ; we work in element units then //ELEM for page (page in bytes)
    def rm_addr(v,d): return (v*D + d)  # element index
    # shell layouts for each gear
    layouts = {"row_major": None}
    for name, gfn in [("shell_gear1", gear_one), ("shell_gear37", gear_37), ("shell_golden", gear_golden)]:
        shells, locate = build_shell_map(N, D, plan, gfn)
        layouts[name] = (shells, locate)

    # --- page touch measurements (element addresses -> byte addresses) ---
    B = 256
    v0 = 1000 % N
    results_pages = {}
    for lname, info in layouts.items():
        if lname == "row_major":
            def addr(v,d): return rm_addr(v,d)*ELEM
        else:
            shells, locate = info
            def addr(v,d): return locate(v,d)*ELEM
        # one_row: all dims of v0
        row_a = [addr(v0, d) for d in range(D)]
        # block all dims: B vectors x all dims
        blk_a = [addr(v, d) for v in range(v0, v0+B) for d in range(D)]
        # one dim column: dim 7 across B vectors
        col_a = [addr(v, 7) for v in range(v0, v0+B)]
        results_pages[lname] = {
            "one_row_pages": pages_of(row_a),
            "block_all_dims_pages": pages_of(blk_a),
            "one_dim_column_pages": pages_of(col_a),
            "block_bytes": len(blk_a)*ELEM,
        }
    out["page_touches"] = results_pages

    # --- cosine search latency: build corpus matrix in each layout, convert to (N,D) fp32/64, matmul ---
    rng = np.random.default_rng(42)
    V = rng.normal(size=(N,D)).astype(np.float32)
    Vn = V / (np.linalg.norm(V, axis=1, keepdims=True)+1e-12)
    Q = rng.normal(size=(64,D)).astype(np.float32)
    Qn = Q / (np.linalg.norm(Q, axis=1, keepdims=True)+1e-12)

    # row-major matrix is just Vn (N,D)
    # shell layout: scatter into shell buffer then gather back to (N,D) for matmul (gather cost included separately)
    def shell_to_matrix(shells, locate, dtype=np.float64):
        # build element-addressed flat buffer of size total slots
        total = shells[-1]["base"] + shells[-1]["cap"]
        buf = np.zeros(total, dtype=dtype)
        for v in range(N):
            for d in range(D):
                slot = locate(v,d)
                buf[slot] = Vn[v,d]
        # gather back to (N,D)
        M = np.zeros((N,D), dtype=dtype)
        for v in range(N):
            for d in range(D):
                M[v,d] = buf[locate(v,d)]
        return M

    lat = {}
    # row-major
    t0=time.perf_counter()
    for _ in range(5):
        _ = Qn @ Vn.T
    lat["row_major_matmul_ms"] = (time.perf_counter()-t0)/5*1000

    for name, info in [("shell_gear1", layouts["shell_gear1"]),
                       ("shell_gear37", layouts["shell_gear37"]),
                       ("shell_golden", layouts["shell_golden"])]:
        shells, locate = info
        t0=time.perf_counter()
        M = shell_to_matrix(shells, locate, dtype=np.float64)
        t_gather = (time.perf_counter()-t0)*1000
        t0=time.perf_counter()
        for _ in range(5):
            _ = Qn.astype(np.float64) @ M.T
        t_mm = (time.perf_counter()-t0)/5*1000
        lat[name] = {"gather_ms": round(t_gather,2), "matmul_ms": round(t_mm,2)}

    out["latency"] = lat
    print(json.dumps(out, indent=2))
    json.dump(out, open("shell_dims_ann_experiment_results.json","w"), indent=2)

if __name__=="__main__":
    main()
