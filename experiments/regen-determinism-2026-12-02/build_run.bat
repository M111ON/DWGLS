@echo off
rem Build 3 flag sets and run each. Needs VS2022 BuildTools + CUDA 12.6 (I:\cuda_temp).
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=I:\cuda_temp\bin;%PATH%
cd /d %~dp0
nvcc -O2 -arch=sm_61 -o det_default.exe regen_det.cu || exit /b 1
nvcc -O2 -arch=sm_61 --fmad=false -o det_nofmad.exe regen_det.cu || exit /b 1
nvcc -O2 -arch=sm_61 --use_fast_math -o det_fast.exe regen_det.cu || exit /b 1
echo ===== DEFAULT (fmad=true) =====
det_default.exe
echo ===== --fmad=false =====
det_nofmad.exe
echo ===== --use_fast_math =====
det_fast.exe
