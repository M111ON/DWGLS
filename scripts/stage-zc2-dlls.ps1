# stage-zc2-dlls.ps1 - canonical staging of the PATCHED llama (build_zc2).
#
# WHY THIS EXISTS
#   Windows loads a DLL by NAME from the exe's own directory FIRST, then PATH.
#   This box has >=3 llama.dll: stock v040, patched build_zc2, and I:/FGLS_new.
#   Any exe run from a directory holding a stock llama.dll silently loses the
#   DWGLS user-buffer patch -> zero-copy dies (served=1 instead of 291/291),
#   with NO error. So: stage into ONE dir, verify by hash, and run exes there.
#
# USAGE
#   .\scripts\stage-zc2-dlls.ps1           # stage + verify (run before any llama exe)
#   .\scripts\stage-zc2-dlls.ps1 -Audit    # list every llama.dll on the box + tag it
#
# RULE: a llama-linked exe MUST be run from build/llama_zc2 (copy it there).
#       Never run it from build/ root - that is where stock gets written.
param([switch]$Audit)
$ErrorActionPreference = "Stop"

$Src = "I:\llama\llama.cpp\build_zc2\bin\Release"
$Dst = "I:\DWGLS-native-fs\build\llama_zc2"

function Get-Hash([string]$p) { if (Test-Path $p) { (Get-FileHash $p -Algorithm SHA256).Hash } else { "" } }

if ($Audit) {
    $zc2 = Get-Hash (Join-Path $Src "llama.dll")
    "patched reference (build_zc2) llama.dll sha256 = $zc2" | Write-Host
    $roots = @("I:\llama", "I:\DWGLS-native-fs\build", "I:\FGLS_new\runner")
    foreach ($r in $roots) {
        if (-not (Test-Path $r)) { continue }
        Get-ChildItem $r -Recurse -Filter llama.dll -ErrorAction SilentlyContinue | ForEach-Object {
            $h = Get-Hash $_.FullName
            $tag = if ($h -eq $zc2) { "PATCHED" } else { "stock  " }
            "{0}  {1}  {2}" -f $tag, $h.Substring(0,16), $_.FullName | Write-Host
        }
    }
    exit 0
}

$srcLlama = Join-Path $Src "llama.dll"
if (-not (Test-Path $srcLlama)) { "[FAIL] patched source missing: $Src" | Write-Error; exit 2 }

New-Item -ItemType Directory -Force $Dst | Out-Null
Copy-Item (Join-Path $Src "*.dll") $Dst -Force

$sh = Get-Hash $srcLlama
$dh = Get-Hash (Join-Path $Dst "llama.dll")
if ($sh -ne $dh) { "[FAIL] staged llama.dll != build_zc2 (a stock copy shadowed it)" | Write-Error; exit 3 }

$n = (Get-ChildItem $Dst -Filter *.dll).Count
"staged $n DLLs -> $Dst" | Write-Host
"[OK] llama.dll sha256 $dh  (== patched build_zc2)" | Write-Host
Set-Content (Join-Path $Dst "DWGLS_ZC2_STAMP.txt") ("staged {0}  sha256={1}" -f (Get-Date -Format s), $dh)

# CPU-only backend subset: zero-copy needs the plain CPU buft; if ggml-vulkan.dll
# is present the loader picks Vulkan_Host, which cannot wrap field pointers, and
# the user callback is skipped (served drops to 1/291). Point tools at this dir.
$Cpu = Join-Path $Dst "cpu"
if (Test-Path $Cpu -PathType Leaf) { Remove-Item $Cpu -Force }   # a stray file named "cpu" from an old run
New-Item -ItemType Directory -Force $Cpu | Out-Null
foreach ($f in @("llama.dll","ggml.dll","ggml-base.dll","ggml-cpu-x64.dll","ggml-cpu-sse42.dll","libomp.dll")) {
    $p = Join-Path $Src $f
    if (Test-Path $p) { Copy-Item $p (Join-Path $Cpu $f) -Force }
}
"staged CPU-only backend -> $Cpu (no ggml-vulkan.dll)" | Write-Host

# Guard: warn if build/ root holds a llama.dll - that shadows nothing when we run
# from llama_zc2, but it is the trap that caused past outages. Flag it loudly.
$rootLlama = "I:\DWGLS-native-fs\build\llama.dll"
if (Test-Path $rootLlama) {
    $rh = Get-Hash $rootLlama
    if ($rh -ne $dh) { "[WARN] build\llama.dll is STOCK - do not run llama exes from build\ root; run from $Dst" | Write-Host }
}
