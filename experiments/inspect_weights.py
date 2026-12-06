import gguf, numpy as np
path = r"F:\model\assembled\qwen3-06b-from-pack.gguf"
r = gguf.GGUFReader(path)
print("tensors", len(r.tensors))
mins=[]; maxs=[]
for t in r.tensors[:5]:
    arr = t.data
    mins.append(float(np.min(arr)))
    maxs.append(float(np.max(arr)))
    print(t.name, arr.dtype, "min", mins[-1], "max", maxs[-1], "shape", arr.shape)
print("overall min", min(mins), "max", max(maxs))
