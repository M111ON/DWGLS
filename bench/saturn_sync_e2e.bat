@echo off
rem usage: saturn_sync_e2e.bat [src] [dst]
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=I:\cuda_temp\bin;%PATH%
cd /d %~dp0..
if not exist build mkdir build
nvcc -O2 -arch=sm_61 -o build\saturn_sync_e2e.exe bench\saturn_sync_e2e.cu || exit /b 1
build\saturn_sync_e2e.exe %1 %2
