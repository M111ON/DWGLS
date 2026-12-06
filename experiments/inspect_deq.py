import gguf, numpy as np
from gguf.quants import dequantize
path = r"F:\model\assembled\qwen3-06b-from-pack.gguf"
r = gguf.GGUFReader(path)
vals=[]
for t in r.tensors[:3]:
    try:
        arr = dequantize(t.data, t.tensor_type)
        vals.append(arr.ravel())
        print(t.name, t.tensor_type, "deq dtype", arr.dtype, "min", float(arr.min()), "max", float(arr.max()))
    except Exception as e:
        print(t.name, "err", e)
if vals:
    a = np.concatenate(vals)
    print("sample min", float(a.min()), "max", float(a.max()))
