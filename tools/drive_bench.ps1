param([string[]]$Targets, [int]$SeqMB = 128, [int]$RandOps = 2000)
$Targets = $Targets -split ','
Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices; using System.Diagnostics;
public static class B {
 [DllImport("kernel32",SetLastError=true,CharSet=CharSet.Unicode)] static extern IntPtr CreateFile(string n,uint a,uint s,IntPtr sa,uint d,uint f,IntPtr t);
 [DllImport("kernel32",SetLastError=true)] static extern bool ReadFile(IntPtr h,IntPtr b,uint n,out uint r,IntPtr o);
 [DllImport("kernel32",SetLastError=true)] static extern bool WriteFile(IntPtr h,IntPtr b,uint n,out uint w,IntPtr o);
 [DllImport("kernel32",SetLastError=true)] static extern bool SetFilePointerEx(IntPtr h,long d,out long np,uint m);
 [DllImport("kernel32")] static extern bool CloseHandle(IntPtr h);
 [DllImport("kernel32")] static extern IntPtr VirtualAlloc(IntPtr a,UIntPtr s,uint t,uint p);
 const uint GW=0x40000000, GR=0x80000000, NB=0x20000000, WT=0x80000000;
 static IntPtr Open(string p, bool w) {
   IntPtr h = CreateFile(p, w ? (GW|GR) : GR, 3, IntPtr.Zero, w ? 2u : 3u, NB | (w ? WT : 0u), IntPtr.Zero);
   if (h == (IntPtr)(-1)) throw new Exception("open failed " + Marshal.GetLastWin32Error() + " " + p);
   return h;
 }
 static IntPtr Buf(int n) { return VirtualAlloc(IntPtr.Zero, (UIntPtr)n, 0x3000, 4); }
 // returns MB/s; bad = number of blocks failing verify on read
 public static double Seq(string p, int mb, bool write, out int bad) {
   int bs = 1 << 20; bad = 0; IntPtr b = Buf(bs); uint n;
   IntPtr h = Open(p, write); var sw = Stopwatch.StartNew();
   for (int i = 0; i < mb; i++) {
     if (write) { Marshal.WriteInt64(b, 0, i); if (!WriteFile(h, b, (uint)bs, out n, IntPtr.Zero) || n != bs) throw new Exception("write fail " + Marshal.GetLastWin32Error()); }
     else { if (!ReadFile(h, b, (uint)bs, out n, IntPtr.Zero) || n != bs) throw new Exception("read fail " + Marshal.GetLastWin32Error()); if (Marshal.ReadInt64(b, 0) != i) bad++; }
   }
   sw.Stop(); CloseHandle(h); return mb / sw.Elapsed.TotalSeconds;
 }
 // random 4K at aligned offsets inside a fileMB file; returns ops/s
 public static double Rand(string p, int fileMB, int ops, bool write, out double usPerOp) {
   int bs = 4096; IntPtr b = Buf(bs); uint n; long np; var r = new Random(1234);
   long blocks = (long)fileMB * 256;
   IntPtr h = Open(p, write && false);
   if (write) { CloseHandle(h); h = CreateFile(p, GW|GR, 3, IntPtr.Zero, 3u, NB|WT, IntPtr.Zero); if (h == (IntPtr)(-1)) throw new Exception("reopen failed " + Marshal.GetLastWin32Error()); }
   var sw = Stopwatch.StartNew();
   for (int i = 0; i < ops; i++) {
     long off = (long)(r.NextDouble() * blocks) * bs; SetFilePointerEx(h, off, out np, 0);
     if (write) { if (!WriteFile(h, b, (uint)bs, out n, IntPtr.Zero)) throw new Exception("rw fail " + Marshal.GetLastWin32Error()); }
     else { if (!ReadFile(h, b, (uint)bs, out n, IntPtr.Zero)) throw new Exception("rr fail " + Marshal.GetLastWin32Error()); }
   }
   sw.Stop(); CloseHandle(h); usPerOp = sw.Elapsed.TotalMilliseconds * 1000.0 / ops; return ops / sw.Elapsed.TotalSeconds;
 }
}
"@
foreach ($t in $Targets) {
  $f = Join-Path $t "bench.bin"; $bad = 0; $us = 0.0
  try {
    $sw = [math]::Round([B]::Seq($f, $SeqMB, $true, [ref]$bad), 1)
    $sr = [math]::Round([B]::Seq($f, $SeqMB, $false, [ref]$bad), 1)
    $rw = [math]::Round([B]::Rand($f, $SeqMB, $RandOps, $true, [ref]$us), 0); $rwUs = [math]::Round($us, 1)
    $rr = [math]::Round([B]::Rand($f, $SeqMB, $RandOps, $false, [ref]$us), 0); $rrUs = [math]::Round($us, 1)
    "{0,-22} seqW {1,8} MB/s | seqR {2,8} MB/s | rnd4K W {3,7} op/s ({4} us) | R {5,7} op/s ({6} us) | verify_bad {7}" -f $t, $sw, $sr, $rw, $rwUs, $rr, $rrUs, $bad
  } catch { "{0,-22} ERROR: {1}" -f $t, $_.Exception.Message }
  Remove-Item $f -ErrorAction SilentlyContinue
}


