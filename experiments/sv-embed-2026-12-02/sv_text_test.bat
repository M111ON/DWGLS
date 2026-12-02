@echo off
rem Build + run the text->store e2e test. Needs: MinGW gcc (C:\mingw64), VS2022 BuildTools, CUDA 12.6 (I:\cuda_temp), llama b12032 Vulkan dir with headers in this folder.
rem usage: sv_text_test.bat [store_dev=1]
set LL=I:\llama\llama-b12032-win-vulkan-x64
set ROOT=I:\DWGLS-native-fs
set OUT=%~dp0out
if not exist %OUT% mkdir %OUT%
set PATH=C:\mingw64\bin;%PATH%
cd /d %~dp0
gcc -O2 -shared -static-libgcc -I. sv_embed.c %LL%\llama.dll %LL%\ggml.dll -o %OUT%\sv_embed.dll || exit /b 1
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=I:\cuda_temp\bin;%PATH%
nvcc -O2 -arch=sm_61 -Xcompiler /utf-8 -I%ROOT%\core -I. -o %OUT%\sv_text_test.exe sv_text_test.cu || exit /b 1
cd /d %OUT%
sv_text_test.exe %1
