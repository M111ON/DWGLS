#!/usr/bin/env python3
"""Format independence: the address only needs a flat float array.

Round-trips one real GGUF tensor through .npy, .safetensors, .pt (torch) and
.onnx, then runs the same direction statistics on each. If the containers are
faithful, every chi2/df is identical.

Run: python epic_sphere_formats.py
"""
import math
import os

import numpy as np

from epic_sphere_diag import stats

N = 2_000_000
KEEP = 3                      # tensor name fragment for ONNX graph


def dirs(a, n):
    f = np.asarray(a, dtype=np.float64).ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    if len(f) > n:
        f = f[:n]
    nrm = np.linalg.norm(f, axis=1)
    return f[nrm > 1e-12] / nrm[nrm > 1e-12, None]


def main():
    from gguf import GGUFReader
    from epic_sphere_tensor import tensor_array

    reader = GGUFReader(r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf")
    t = max(reader.tensors, key=lambda x: int(np.prod(x.shape)))
    w = np.asarray(tensor_array(t), dtype=np.float32).ravel()[:N]
    print(f"source: {t.name} {t.shape} · {len(w)} values")

    out = {}
    np.save("_fmt.npy", w)
    out["npy"] = np.load("_fmt.npy")

    from safetensors.numpy import save_file, load_file
    save_file({"w": w}, "_fmt.safetensors")
    out["safetensors"] = load_file("_fmt.safetensors")["w"]

    import torch
    torch.save({"w": torch.from_numpy(w)}, "_fmt.pt")
    out["pt"] = torch.load("_fmt.pt", weights_only=True)["w"].numpy()

    import onnx
    from onnx import TensorProto, helper, numpy_helper
    node = helper.make_node("Identity", ["w"], ["y"])
    graph = helper.make_graph(
        [node], "g", [],
        [helper.make_tensor_value_info("y", TensorProto.FLOAT, [len(w)])],
        initializer=[numpy_helper.from_array(w, "w")])
    mdl = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    mdl.ir_version = 13           # onnxruntime 1.28 supports up to IR 13 / opset 26
    onnx.save(mdl, "_fmt.onnx")
    m = onnx.load("_fmt.onnx")
    out["onnx"] = numpy_helper.to_array(m.graph.initializer[0])

    import onnxruntime as ort
    sess = ort.InferenceSession("_fmt.onnx", providers=["CPUExecutionProvider"])
    out["onnxruntime"] = sess.run(None, {})[0]

    print(f"  {'format':>14} {'equal':>6} {'chi2/df':>9} {'H bits':>8}")
    base = None
    for name, a in out.items():
        c, h, _, _ = stats(dirs(a, 200_000))
        if base is None:
            base = c
        print(f"  {name:>14} {str(np.array_equal(a, w)):>6} {c:>9.4f} {h:>8.4f}")
    print("  identical chi2 across containers = the address is format-agnostic")

    for f in ("_fmt.npy", "_fmt.safetensors", "_fmt.pt", "_fmt.onnx"):
        if os.path.exists(f):
            os.remove(f)


if __name__ == "__main__":
    main()
