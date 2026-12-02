@echo off
rem Two separate processes over TCP loopback. usage: saturn_sync_proc.bat [tx_dev=0] [rx_dev=1]
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
set PATH=I:\cuda_temp\bin;%PATH%
cd /d %~dp0..
if not exist build mkdir build
nvcc -O2 -arch=sm_61 -o build\saturn_sync_proc.exe bench\saturn_sync_proc.cu -lws2_32 || exit /b 1
set TX=%1
set RX=%2
if "%TX%"=="" set TX=0
if "%RX%"=="" set RX=1
set PORT=47101
for %%S in (4096 65536 1048576) do (
  start "" /b cmd /c "build\saturn_sync_proc.exe rx %RX% %PORT% %%S > build\rx_%%S.log 2>&1"
  build\saturn_sync_proc.exe tx %TX% %PORT% %%S
  ping -n 3 127.0.0.1 >nul
  type build\rx_%%S.log
  set /a PORT+=1
)
