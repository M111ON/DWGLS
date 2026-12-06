# molab CUDA test — archived evidence (2026-12-07)

Everything here was pulled from the molab sandbox so the results survive closing it.

- `evidence.tar.gz` — BACKUP-MANIFEST.md + all 58 run logs + probe.c
  sha256 `09feb1d3488dda4c9d655bb1fb0ee4c2c558ae61e482c5553a97ab9263332bde` (241,714 bytes, verified on pull)
- `BACKUP-MANIFEST.md` — versions, sha256 of binaries/probe, full results table, reproduce commands
- `probe.c` — the Linux zero-copy probe (`llama_model_init_from_user` + `llama_batch_ext`/`llama_process`)

## What is NOT here (and why it is safe)
The 787 MB binary bundle (`llama-b13032-linux-cuda.tar.gz`: llama.cpp CUDA build b13032 + cudart 12.8 +
headers) stays only in the sandbox at `/mnt/first/backup/`. It is fully reproducible:

```
curl -L -o cr.tar.gz https://github.com/ggml-org/llama.cpp/releases/download/b13032/cudart-llama-b13032-bin-ubuntu-cuda-12.8-x64.tar.gz
curl -L -o bin.tar.gz https://github.com/ggml-org/llama.cpp/releases/download/b13032/llama-b13032-bin-ubuntu-cuda-12.8-x64.tar.gz
# headers at commit 845648f8a: include/llama.h + ggml/include/*.h
# models: LiquidAI/LFM2.5-8B-A1B-GGUF  (Q4_K_M 5.15 GB, Q8_0 9.01 GB)
```

## Headline numbers (see docs/MOLAB-CUDA-TEST-2026-12-07.md for the tables)
- baseline llama-cli GPU 379.7 tok/s (Q4_K_M) / 308.8 (Q8_0); CPU 52.7
- our loop + llama's loader: CPU 49.4 tok/s; GPU eval 539 tok/s, end-to-end 325
- our loop + `init_from_user`: CPU 17.0 tok/s; GPU CUDA abort (ggml_cuda_kernel_can_use_pdl)
- concurrency fan-out: N=1 225.9 / N=2 551.4 / **N=4 711.9** / N=8 611.5 aggregate tok/s
- idle host RSS (ngl99): ~1.0 GB, flat at 30 s for auto/mlock/mmap+mlock