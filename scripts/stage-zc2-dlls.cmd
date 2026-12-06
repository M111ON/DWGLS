@echo off
REM stage-zc2-dlls.cmd — delegate to the robust PowerShell stager.
REM Stages the PATCHED build_zc2 DLLs into build\llama_zc2 and verifies by hash.
REM RULE: run llama-linked exes from build\llama_zc2, never from build\ root
REM       (build\ root can hold a STOCK llama.dll that silently kills zero-copy).
REM Usage: stage-zc2-dlls.cmd          (stage + verify)
REM        stage-zc2-dlls.cmd -Audit   (list every llama.dll on the box, tagged)
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stage-zc2-dlls.ps1" %*
exit /b %ERRORLEVEL%