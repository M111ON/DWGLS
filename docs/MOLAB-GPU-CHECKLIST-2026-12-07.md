# MOLAB GPU checklist — 2026-12-07 (RTX PRO 6000 96 GB)

Purpose: run the tesspack serve path on the molab CUDA box to settle the two GPU questions that
cannot be answered on the local box (S4 user-buffer abort, GPU offload of demand-filled tensors).
The box is Linux; record the exact build and backend dir with every number.

## 0. What is already known (do not re-derive)

- `llama_model_init_from_user` on GPU aborts here and on molab with:
  `CUDA error: an illegal memory access was encountered in ggml_cuda_kernel_can_use_pdl (cudaFuncGetAttributes)`
  (reproduced for Q4_K_M and Q8_0, `no_host` 0/1, `use_extra_bufts` 0/1).
- `llama_model_load_from_file` on the same GPU works (147.5 tok/s on LFM 8B in the Molab bisect).
- CPU user-buffer is correct but ~3x slower than the file loader (llama skips its Q4_K repack).
- On Linux the demand pager fills eagerly (`breathe_commit.h` POSIX branch, no userfaultfd), so the
  load-time RSS savings are a Windows-only result; the GPU question is independent of that.

## 1. Build (Linux)

```bash
M=/mnt/first/llama.cpp
export LD_LIBRARY_PATH=$M/llama-b13032:$M/cudart-llama-b13032-bin-ubuntu-cuda-12.8-x64:$LD_LIBRARY_PATH
gcc -O2 -std=c11 -I core -I $M/headers -I $M/headers/ggml/include \
    -o build/tesspack_server tools/tesspack_server.c \
    -L $M/llama-b13032 -lllama -lggml -lggml-base -lggml-cpu -lm -lpthread
```
(adjust the library dir/names to the installed release; the probe in the Molab doc was built from the same tree)

## 2. Run matrix (same prompt every row)

Prompt: `The capital of France is`, `max_tokens 16`.

| # | env | ต้องการรู้อะไร |
|---|---|---|
| 1 | `TESS_NGPU=0` | CPU baseline บนกล่องนี้ (token + prompt/gen ms) |
| 2 | `TESS_NGPU=99` | GPU offload ของ user buffers ยัง abort ไหม (S4) |
| 3 | `TESS_NGPU=99 TESS_LORA=<adapter.gguf> TESS_LORA_SCALE=1` | LoRA sidecar บน GPU |
| 4 | `TESS_NGPU=0 TESS_LOGIT_HASH=1` | hash ของ prompt logits เป็น A/B reference |
| 5 | `TESS_NGPU=0 TESS_IDLE_DECOMMIT=1 TESS_IDLE_TRIM=1` | idle residency บน Linux (eager fill) |

## 3. What to record per row

- 16 tokens ที่ได้ (เทียบ baseline)
- `prompt eval` / `gen` ms
- working set (MB) ก่อน request, หลัง request, หลัง idle
- ถ้า abort: ข้อความ error เต็ม + stack ที่พิมพ์ออกมา

## 4. Open questions this settles

1. **S4**: abort เกิดจาก user-buffer placement จริงหรือเป็น config (`-fa`, dtype, `cparams`) — ลอง `-fa 0` และ Q4_0/Q5_K ถ้ายัง abort ให้รายงาน upstream
2. GPU offload ของ demand-filled pages ได้ไหม (หน้า host ถูกแตะตอน upload แล้ว trim ได้หรือไม่)
3. LoRA adapter ทำงานบน GPU หรือไม่ (บน CPU พิสูจน์แล้วที่ local: hash เปลี่ยน, scale 4 เปลี่ยน token)
4. ตัวเลข tok/s ของ GPU หลังโหลดผ่าน user-buffer เทียบ `llama_model_load_from_file` (ช่องว่างที่เหลือคือ loop/params ไม่ใช่ load)

## 5. Pitfalls

- Linux: ใช้ `LD_LIBRARY_PATH` ไม่ใช่ `SetDllDirectory`; ถ้าโหลด `libggml-cuda.so` แม้ `-ngl 0` ให้ใช้ backend dir แบบ CPU-only สำหรับแถว CPU
- pack ต้อง upload ไป `/mnt/first` ก่อน; เริ่มจาก pack เล็ก (qwen2.5-0.5b)
- `ulimit -l` = 64 KB → mlock ไม่มีผล
- ทุกตัวเลขต้องระบุ hardware + backend dir + ว่า pack อยู่บนดิสก์อะไร
