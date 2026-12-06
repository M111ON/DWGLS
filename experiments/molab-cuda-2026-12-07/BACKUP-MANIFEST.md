# llama.cpp CUDA build + full test evidence — molab sandbox

date: 2026-12-07
gpu: NVIDIA RTX PRO 6000 Blackwell Server Edition 97887 MiB (driver 595.71.05)
host: 160 GB RAM, 20 CPUs, no cgroup quota

## artifacts

- build: b13032 (1.1.1-dev, commit 845648f8a)  /mnt/first/llama.cpp/llama-b13032
- cudart 12.8 libs: /mnt/first/llama.cpp/cudart-llama-b13032-bin-ubuntu-cuda-12.8-x64
- cpu-only backend dir: /mnt/first/llama.cpp/backend_cpu_only
- headers: /mnt/first/llama.cpp/headers
- our linux probe: /mnt/first/llama.cpp/probe.c (+probe)
- model Q4_K_M: /mnt/first/models/LFM2.5-8B-A1B-Q4_K_M.gguf  (5155564768 B)
- model Q8_0 : /mnt/first/models/LFM2.5-8B-A1B-Q8_0.gguf  (9010195680 B)

## sha256

68b5fef7d3c55932fda607152cc69dc4656c0710aee8671a8e8b41453076c091  /mnt/first/llama.cpp/llama-b13032/llama-cli
532040b7d10a0f46dd5abdd5530c8b1b708e77d1acdfd697a86064ff74cf94a3  /mnt/first/llama.cpp/llama-b13032/llama-server
2dd049a3b2ce25f54734630535b4aba9b05f424ccf1de3df501f1fcdb2e245c3  /mnt/first/llama.cpp/llama-b13032/libllama.so.1
d3650253dd20640ee8c67d1de0830ad0b06ba2e9795d79376f735bd50f6bf938  /mnt/first/llama.cpp/probe
ea5fc97a6ddfa61714adc10878499b1b92981522f0fd681678a12aa78c20ba96  /mnt/first/llama.cpp/probe.c

## logs

01_baseline_gpu.log
02_baseline_cpu.log
03_ours_cpu_zerocopy.log
04_ours_gpu_zerocopy.log
05_ours_gpu_copy.log
06_ours_gpu_nohost_16.log
07_ours_gpu_noextra.log
08_ours_gpu_noextra_copy.log
09_http_server.log
10_http_server.log
11_ours_gpu_q8.log
12_baseline_gpu_q8.log
20_ours_cpu_t0.log
20_ours_cpu_t16.log
20_ours_cpu_t4.log
20_ours_cpu_t8.log
21_base_cpu_t16.log
21_base_cpu_t4.log
21_base_cpu_t8.log
30_ours_cpu_nh1_t16.log
30_ours_cpu_nh1_t20.log
30_ours_cpu_nh1_t4.log
30_ours_cpu_nh1_t8.log
31_ours_cpu_nh0_t16.log
32_base_cpu_t16_fa0.log
40_ours_cpu_cpuonly_t16.log
41_ours_cpu_cpuonly_t4.log
50_probe_fileload_cpu_t16.log
51_probe_fileload_gpu_t16.log
52_probe_userload_gpu_t16.log
60_fileload_cpu_t16.log
61_userload_cpu_t16.log
62_fileload_gpu_t16.log
70_userload_cpu_lm_auto.log
70_userload_cpu_lm_mmap.log
70_userload_cpu_lm_none.log
71_userload_gpu_lm_auto.log
80_gpu_fa1_t20.log
81_gpu_fa0_t20.log
82_gpu_fa1_t4.log
83_gpu_fa1_t11.log
84_gpu_fa1_t20_nb512.log
85_gpu_fa1_t20_nub256.log
90_gpu_perf.log
91_gpu_file_perf.log
92_cpu_file_perf.log
93_gpu_split.log
94_gpu_sampler.log
95_gpu_greedy.log
A1_concurrency.log
A1_server.log
A2_mlock.log
A2_mmap.log
A2_nommap.log
A2b_auto.log
A2b_mlock.log
A2b_mmapmlock.log

## results (Q4_K_M unless noted, 32 tok)

baseline GPU ngl99 : 379.7 tok/s  RSS 5489 MB (Q8_0: 308.8 tok/s)
baseline CPU ngl0  :  52.7 tok/s  RSS 5623 MB
OUR loop + load_from_file : CPU 49.4 tok/s | GPU eval 539 tok/s, end-to-end 325 tok/s
OUR loop + init_from_user : CPU 17.0 tok/s (Q4_K repack skipped) | GPU CUDA abort

### per-stage (GPU, file load, 128 tok)
eval 1.86 ms/tok (539 t/s) | llama_process 0.17 | logits readback+greedy 1.83 | piece 0.04 => 325 t/s

### concurrency fan-out (llama-server -ngl 99 -np 8, 32 tok/req)
N=1 225.9 | N=2 551.4 | N=4 711.9 (peak) | N=8 611.5 tok/s aggregate

### idle residency (ngl 99; model lives in VRAM)
auto/mmolc/mmap+mlock: host RSS ~1.0 GB, flat; idle 30 s no drop => breathing/mlock has nothing to win when weights are in VRAM

## conclusion

init_from_user is the sole cause of the 3x CPU gap and the GPU abort; use load_from_file for GGUF, or bake linear-per-tensor packs for .tess. jet_select target = the N=4->N=8 collapse.

## reproduce

LD_LIBRARY_PATH=/mnt/first/llama.cpp/cudart-llama-b13032-bin-ubuntu-cuda-12.8-x64 /mnt/first/llama.cpp/llama-b13032/llama-cli -m /mnt/first/models/LFM2.5-8B-A1B-Q4_K_M.gguf -p "The capital of France is" -n 32 -ngl 99 -c 4096
LD_LIBRARY_PATH=/mnt/first/llama.cpp/cudart-llama-b13032-bin-ubuntu-cuda-12.8-x64 /mnt/first/llama.cpp/probe /mnt/first/models/LFM2.5-8B-A1B-Q4_K_M.gguf "..." 32 /mnt/first/llama.cpp/llama-b13032 0 1   # PROBE_LOAD=file for llama loader