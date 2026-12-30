# run_embed.ps1 - keep llama-server alive for the embedding run, then stop it.
$ErrorActionPreference = 'Stop'
$exe = 'D:\llama\llama-b13532-cuda13.5\llama-server.exe'
$wd = 'D:\llama\llama-b13532-cuda13.5'
$log = 'D:\DWGLS-native-fs\experiments\totem-thai-2026-12-21\v2\sidecar.log'
$srv = Start-Process -FilePath $exe -WorkingDirectory $wd -WindowStyle Hidden -PassThru `
  -ArgumentList @('-m', 'D:\models\nomic-embed-text-v2-moe.f16.gguf', '--host', '127.0.0.1',
                 '--port', '18095', '--embeddings', '--pooling', 'mean', '-c', '2048',
                 '-b', '2048', '--ubatch-size', '2048', '-ngl', '99') `
  -RedirectStandardOutput $log -RedirectStandardError "$log.err"
try {
  $ok = $false
  for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    try { $r = Invoke-RestMethod -Uri http://127.0.0.1:18095/health -TimeoutSec 2; if ($r.status -eq 'ok') { $ok = $true; break } } catch {}
  }
  if (-not $ok) { throw 'sidecar did not become healthy' }
  $env:PYTHONUTF8 = '1'
  python D:\DWGLS-native-fs\experiments\totem-thai-2026-12-21\v2\embed_v2.py
  $code = $LASTEXITCODE
} finally {
  Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
}
exit $code
