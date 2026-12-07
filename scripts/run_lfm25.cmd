@echo off
REM Run LFM2.5-8B-A1B tesspack server
REM NOTE: TESS_NGPU=0 (CPU only) because callback model (llama_model_init_from_user)
REM       cannot offload to GPU — host buffers are not Vulkan-accessible.
REM       For GPU acceleration, use a standard GGUF + llama-server instead.
REM Usage: run_lfm25.cmd [port]
set TESS_NGPU=0
set TESS_MOE_K=4
set PATH=I:\llama\llama-v040-bin-win-vulkan-x64;%PATH%
build\tesspack_server.exe F:/model/lfm25-8b-a1b-q4km-NEW.tesspack %1 I:/llama/llama-v040-bin-win-vulkan-x64
pause