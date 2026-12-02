@echo off
rem usage: gpu_p2p_bench.bat [src] [dst]
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=I:\cuda_temp\bin;%PATH%
cd /d %~dp0..
if not exist build mkdir build
nvcc -O2 -arch=sm_61 -o build\gpu_p2p_bench.exe bench\gpu_p2p_bench.cu || exit /b 1
build\gpu_p2p_bench.exe %1 %2
