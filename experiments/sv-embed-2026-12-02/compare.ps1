# compare.ps1 — in-process sv_embed.exe vs sidecar :18095 (cosine per text, incl. >512-token texts)
$d = $PSScriptRoot; $L = 'I:\llama\llama-b12032-win-vulkan-x64'; $URL = 'http://127.0.0.1:18095/v1/embeddings'
$env:PATH = "$L;$env:PATH"; Set-Location $d
$base = 'Vector search on spare GPU memory is memory-bound so brute force beats ANN at this scale. ระบบค้นหาเวกเตอร์บน GPU ใช้ log บน SSD เป็น source of truth และโหลดเข้า VRAM ทีละ chunk. '
$cases = [ordered]@{ short = 'hello world'; thai = 'ระบบค้นหาเวกเตอร์บน GPU memory-bound'; mid = ($base * 6); long700 = ($base * 22); long1500 = ($base * 48) }
foreach ($k in $cases.Keys) {
  $t = $cases[$k]
  Remove-Item vec_inproc.txt -ErrorAction SilentlyContinue
  $o = cmd /c ".\sv_embed.exe `"$t`" vec_inproc.txt 2>&1" | Select-Object -Last 1
  $q = if (Test-Path vec_inproc.txt) { @(Get-Content vec_inproc.txt | ForEach-Object { [double]$_ }) } else { @() }
  try {
    $r = Invoke-RestMethod -Uri $URL -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes((@{input=$t}|ConvertTo-Json)))
    $v = @($r.data[0].embedding); $ptok = $r.usage.prompt_tokens
  } catch { $v = @(); $ptok = "ERR: " + $_.Exception.Message.Substring(0,[Math]::Min(80,$_.Exception.Message.Length)) }
  if ($v.Count -eq 768 -and $q.Count -eq 768) {
    $dot=0;$na=0;$nb=0; for($i=0;$i -lt 768;$i++){$dot+=$v[$i]*$q[$i];$na+=$v[$i]*$v[$i];$nb+=$q[$i]*$q[$i]}
    $cos = '{0:N7}' -f ($dot/[math]::Sqrt($na*$nb))
  } else { $cos = "n/a (server=$($v.Count) inproc=$($q.Count))" }
  "{0,-9} server_tokens={1,-6} cosine={2}   [{3}]" -f $k, $ptok, $cos, $o
}
