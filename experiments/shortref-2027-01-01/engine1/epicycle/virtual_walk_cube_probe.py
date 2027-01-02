"""54-code cube walk probe (owner design, retest 2027-01-02).

Per-unit code field (cube, 2 layers x 2 sides + inner pairs):
  outer = front15 (big3 + small12) + back15 (big3 + small12) = 30 stored codes
  inner = partners of the 24 small codes (front12 + back12), DERIVED
          by innerPartner(v): token kept (byte>>2), symbol mirrored
          (byte&3 -> 3-sym). Zero storage. Total checkable = 54.
  active working set per view = facing side 15 codes. Rotating the
  cube swaps front<->back active set. Invisible != uncheckable:
  all 54 are verified here.
Codes = int8 (Q8 gear per row) at selected dims of real weight rows
(LFM blk.0.ffn_gate 7168x2048). Dim selection variants:
  spread: 15 front dims evenly spaced, back dims interleaved offset.
  var30: 30 highest-variance dims across rows, alternated front/back.
Tests per target row: exact-match counts (full15 / pairmode rules),
shortlist-by-codecount -> exact rerank recall@10, inner-derivation
assertions, timings. Writes VIRTUALWALK-CUBE-LEDGER.md + receipt.
"""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import q4k_bigmodel_probe as q1  # noqa: E402

MODEL = r"D:\models\LFM2.5-8B-A1B-Q4_K_M.gguf"
TENSOR = "blk.0.ffn_gate.weight"
TARGETS = [0, 500, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000, 5500, 6000, 6500, 7000, 7167]
M = 100


def inner_partner(v):
    b = v.astype(np.int32) + 128
    return (((b & ~3) | (3 - (b & 3))) - 128).astype(np.int8)


def tok(v):
    return (v.astype(np.int32) + 128) >> 2


def sym(v):
    return (v.astype(np.int32) + 128) & 3


def load_mat():
    _a, tensors, ds = q1.parse_gguf(MODEL)
    meta = [t for t in tensors if t[0] == TENSOR][0]
    ne = 1
    for d in meta[1]:
        ne *= int(d)
    bb, bv = q1.BLOCK[meta[2]]
    nbytes = (ne // bv) * bb
    mm = np.memmap(MODEL, dtype=np.uint8, mode="r")
    raw = bytes(mm[ds + meta[3]: ds + meta[3] + nbytes])
    del mm
    vals = q1.dequant(raw, meta[2], ne)
    return vals.reshape(7168, 2048).astype(np.float32), nbytes


def evaluate(mat, q8, codes_f, codes_b, label, norms):
    """codes_f/codes_b: (N,15) int8. Returns dict of metrics."""
    cf, cb = codes_f.astype(np.int32), codes_b.astype(np.int32)
    both = np.hstack([cf, cb])
    res = {"exact15_f": [], "exact15_b": [], "exact30": [], "pair_f": [], "pair_b": [],
           "inner_eq": [], "rec_f": [], "rec_b": [], "rec_30": [], "ms": []}
    for t in TARGETS:
        t0 = time.perf_counter()
        # exact-match counts
        res["exact15_f"].append(int((cf == cf[t]).all(axis=1).sum() - 1))
        res["exact15_b"].append(int((cb == cb[t]).all(axis=1).sum() - 1))
        res["exact30"].append(int((both == both[t]).all(axis=1).sum() - 1))
        # pairmode: big3 token-only, small12 full byte
        def pair_count(c):
            ok = np.ones(len(c), dtype=bool)
            ok &= (tok(c[:, :3]) == tok(c[t, :3])).all(axis=1)
            ok &= (c[:, 3:] == c[t, 3:]).all(axis=1)
            return int(ok.sum() - 1)
        res["pair_f"].append(pair_count(cf))
        res["pair_b"].append(pair_count(cb))
        # inner derivation: partner match count on small codes == symbol-mirror match
        pf = inner_partner(codes_f[:, 3:])
        sf_t = sym(codes_f[t, 3:])
        mirror = (3 - sf_t)
        inner_match = int(((sym(pf) == mirror)).all(axis=1).sum() - 1)
        sym_match = int(((sym(codes_f[:, 3:]) == sf_t)).all(axis=1).sum() - 1)
        res["inner_eq"].append(1 if inner_match == sym_match else 0)
        # shortlist by code-match count -> exact rerank recall@10
        se = mat @ mat[t] / (norms * norms[t])
        se[t] = -np.inf
        ex10 = set(np.argpartition(-se, 10)[:10].tolist())
        for key, c in (("rec_f", cf), ("rec_b", cb), ("rec_30", both)):
            cnt = (c == c[t]).sum(axis=1).astype(np.float64)
            cnt[t] = -1
            short = np.argpartition(-cnt, M)[:M]
            qs = mat[short] @ mat[t] / (norms[short] * norms[t])
            top = short[np.argsort(-qs)[:10]]
            res[key].append(len(set(top.tolist()) & ex10) / 10.0)
        res["ms"].append((time.perf_counter() - t0) * 1000)
    mean = lambda k: float(np.mean(res[k]))
    return {
        "exact15_f": mean("exact15_f"), "exact15_b": mean("exact15_b"), "exact30": mean("exact30"),
        "pair_f": mean("pair_f"), "pair_b": mean("pair_b"),
        "inner_ok": float(np.mean(res["inner_eq"])),
        "rec_f": mean("rec_f"), "rec_b": mean("rec_b"), "rec_30": mean("rec_30"),
        "ms": mean("ms"),
    }


def main():
    mat, world_packed = load_mat()
    norms = np.linalg.norm(mat, axis=1)
    norms[norms == 0] = 1.0
    amax = np.abs(mat).max(axis=1, keepdims=True)
    amax[amax == 0] = 1.0
    q8 = np.clip(np.rint(mat / amax * 127), -128, 127).astype(np.int8)

    front_spread = np.unique(np.round(np.linspace(0, 2047, 15)).astype(int))
    back_spread = (front_spread + 68) % 2048
    var = mat.var(axis=0)
    top30 = np.sort(np.argsort(-var)[:30])
    var_f, var_b = top30[0::2], top30[1::2]

    variants = [
        ("spread30", front_spread, back_spread),
        ("var30", var_f, var_b),
    ]
    lines = [
        "# 54-code cube walk ledger (generated by virtual_walk_cube_probe.py)",
        "",
        f"World: {TENSOR} 7168x2048 packed={world_packed} B. Codes per row: outer30 stored int8 "
        f"(front15+back15, big3+small12 per side) + inner24 derived (partners of 24 small codes) = 54 checkable.",
        "Active/view = facing side 15. Pairmode rule: big3 token-only (byte>>2), small12 full byte.",
        "",
        "| variant | exact15 matches (front/back) | pairmode matches (f/b) | exact30 matches | recall@10 front/back/30 | inner-derived ok | ms/query |",
        "|---|---|---|---|---|---|---|",
    ]
    rec = []
    for label, df, db in variants:
        cf = q8[:, df]
        cb = q8[:, db]
        r = evaluate(mat, q8, cf, cb, label, norms)
        lines.append(f"| {label} | {r['exact15_f']:.2f} / {r['exact15_b']:.2f} | {r['pair_f']:.2f} / {r['pair_b']:.2f} | "
                     f"{r['exact30']:.2f} | {r['rec_f']:.2f} / {r['rec_b']:.2f} / {r['rec_30']:.2f} | {r['inner_ok']:.2f} | {r['ms']:.1f} |")
        rec.append(f"{label} exact15f={r['exact15_f']:.2f} exact15b={r['exact15_b']:.2f} exact30={r['exact30']:.2f} "
                   f"pairf={r['pair_f']:.2f} rec_f={r['rec_f']:.2f} rec_b={r['rec_b']:.2f} rec_30={r['rec_30']:.2f} inner_ok={r['inner_ok']:.2f}")
        print(rec[-1], flush=True)
    lines += [
        "",
        "## Reading",
        "- 54 checkable = 30 stored outer codes + 24 inner partners derived by formula (zero storage); invisible side verified by rotation (front/back both evaluated).",
        "- exact-match counts near 0 = fingerprint uniqueness (collisions rare); shortlist recall@10 = whether codes can prune for exact rerank.",
        "- Dim positions here are probe instantiations (spread / top-variance); designed code content is the remaining engineering choice.",
        "- Probe only.",
    ]
    with open(os.path.join(HERE, "VIRTUALWALK-CUBE-LEDGER.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(HERE, "receipts", "virtual_walk_cube.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(rec) + "\n")
    print("VIRTUALWALK-CUBE-LEDGER.md written", flush=True)


if __name__ == "__main__":
    main()
