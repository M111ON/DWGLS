@echo off
rem Build sv_topk_scale.exe (Saturn top-k vs N). Needs VS2022 BuildTools + CUDA (I:\cuda_temp).
set ROOT=I:\DWGLS-native-fs
set OUT=%~dp0out
if not exist %OUT% mkdir %OUT%
cd /d %~dp0
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=I:\cuda_temp\bin;%PATH%
nvcc -O2 -arch=sm_61 -Xcompiler /utf-8 -I%ROOT%\core -I. -o %OUT%\sv_topk_scale.exe sv_topk_scale.cu || exit /b 1
echo BUILD OK %OUT%\sv_topk_scale.exe