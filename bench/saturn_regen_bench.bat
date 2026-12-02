@echo off
rem Needs VS2022 BuildTools + CUDA 12.6 (I:\cuda_temp). usage: saturn_regen_bench.bat [dev]
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=I:\cuda_temp\bin;%PATH%
cd /d %~dp0..
if not exist build mkdir build
nvcc -O2 -arch=sm_61 -o build\saturn_regen_bench.exe bench\saturn_regen_bench.cu || exit /b 1
build\saturn_regen_bench.exe %1
