"""gen_mockup.py — build mockup_seed_field.html with REAL fingerprints.

Fingerprints: first 500 docs of bge_docs.npy, int8 per-vector codes,
15 random dims (rng seed 0) — the "15 seeds" of the light-field interface.
Regenerate: python experiments/small-gpu-embed-2026-12-30/gen_mockup.py
"""
import numpy as np, pathlib

DOCS = r'experiments\totem-thai-2026-12-21\null_test\bge_docs.npy'
OUT = pathlib.Path(r'experiments\small-gpu-embed-2026-12-30\mockup_seed_field.html')
N = 500

d = np.load(DOCS)[:N].astype(np.float32)
d = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-12)
scale = np.max(np.abs(d), axis=1, keepdims=True) / 127.0
codes = np.round(d / np.maximum(scale, 1e-12)).astype(np.int8)
cols = np.random.default_rng(0).choice(1024, size=15, replace=False)
fp = codes[:, cols]
uniq15 = len(np.unique(fp, axis=0))
print(f'fingerprints: {N} docs, {uniq15} unique at 15 seeds (cols={cols.tolist()})')

import json
data_js = json.dumps(fp.tolist())

html = """<!doctype html>
<html lang="th"><head><meta charset="utf-8">
<title>15-seed Light Field — mockup</title>
<style>
 :root{color-scheme:light dark} body{font-family:system-ui,Segoe UI,Tahoma,sans-serif;margin:0 auto;max-width:980px;padding:16px}
 h1{font-size:20px} .sub{color:#888;font-size:13px;margin-bottom:10px}
 .gears{display:flex;gap:10px;align-items:stretch;margin:12px 0}
 .gear{flex:1;border:2px solid #4a90d9;border-radius:10px;padding:10px;text-align:center}
 .gear.db{border-color:#888;opacity:.75} .arrow{display:flex;align-items:center;font-size:26px}
 .gear b{display:block;font-size:16px} .gear span{font-size:12px;color:#888}
 #grid{display:grid;grid-template-columns:repeat(25,1fr);gap:3px;margin:12px 0}
 .cell{aspect-ratio:1;border-radius:3px;background:#3a7bd5;cursor:pointer}
 .cell.dim{opacity:.12} .cell.target{background:#e74c3c;outline:2px solid #fff}
 .cell.hit{background:#2ecc71}
 button{font-size:15px;padding:8px 14px;margin-right:8px}
 #status{font-size:17px;margin:10px 0} .mono{font-family:ui-monospace,monospace;font-size:12px;word-break:break-all}
 #db{border:2px dashed #888;border-radius:10px;padding:12px;margin-top:12px}
</style></head><body>
<h1>สนามเบา 15 seed — interface หาแล้วค่อย lookup DB</h1>
<div class="sub">mockup (ไม่ใช่ตัว ann_ui จริง) · ลายนิ้วมือจริงจาก bge corpus 500 เอกสารแรก (int8, มิติสุ่ม seed 0) · เกียร์ 1 = สนามลายนิ้วมือ, เกียร์ 2 = DB ข้างหลัง</div>
<div class="gears">
 <div class="gear"><b>⚡ สนามเบา (15 seeds)</b><span>อยู่ใน RAM/การ์ดเล็ก · ~15 ไบต์/รายการ<br>หน้าที่: หาตัวตน (identity) เท่านั้น</span></div>
 <div class="arrow">➜</div>
 <div class="gear db"><b>🗄 DB หนัก (ข้างหลัง)</b><span>เวกเตอร์เต็ม 1024d · payload<br>ถูกแตะเฉพาะตอน lookup เจอตัวจริง</span></div>
</div>
<button id="pick">🎲 สุ่มเป้าหมาย</button>
<button id="step">เปิด seed ทีละตัว ➜</button>
<button id="all">เปิดครบ 15 ทีเดียว</button>
<div id="status">กด “สุ่มเป้าหมาย” แล้วเปิด seed ทีละตัว ดูผู้ต้องสงสัยหดเหลือ 1</div>
<div id="grid"></div>
<div class="mono" id="seeds"></div>
<div id="db">🗄 DB: ยังไม่ lookup — สนามยังหาเป้าหมายไม่เจอตัวเดียว</div>
<script>
const FP = __DATA__;
const N = FP.length, K = 15;
let target = -1, revealed = 0;
const grid = document.getElementById('grid');
const cells = FP.map((_, i) => {
  const c = document.createElement('div'); c.className = 'cell'; c.title = 'doc #' + i;
  c.onclick = () => pick(i);
  grid.appendChild(c); return c;
});
function remaining() {
  if (target < 0) return N;
  let n = 0;
  for (let i = 0; i < N; i++) {
    let ok = true;
    for (let k = 0; k < revealed; k++) if (FP[i][k] !== FP[target][k]) { ok = false; break; }
    if (ok) n++;
  }
  return n;
}
function draw() {
  let rem = 0;
  for (let i = 0; i < N; i++) {
    let ok = target < 0;
    if (target >= 0) { ok = true; for (let k = 0; k < revealed; k++) if (FP[i][k] !== FP[target][k]) { ok = false; break; } }
    cells[i].className = 'cell' + (i === target ? ' target' : ok ? '' : ' dim');
    if (ok) rem++;
  }
  const st = document.getElementById('status');
  if (target < 0) { st.textContent = 'กด “สุ่มเป้าหมาย” แล้วเปิด seed ทีละตัว ดูผู้ต้องสงสัยหดเหลือ 1'; }
  else {
    st.textContent = `เป้าหมาย #${target} · เปิดแล้ว ${revealed}/15 seeds · เหลือผู้ต้องสงสัย ${rem} รายการ` +
      (rem === 1 && revealed > 0 ? '  ✅ เจอตัวเดียวแล้ว!' : '');
  }
  document.getElementById('seeds').textContent = target < 0 ? '' :
    'ลายนิ้วมือเป้าหมาย: [' + FP[target].slice(0, revealed).join(', ') + (revealed ? ' ]' : '');
  const db = document.getElementById('db');
  if (rem === 1 && target >= 0 && revealed > 0) {
    db.innerHTML = `🗄 DB lookup สำเร็จ → เอกสาร #${target} · เวกเตอร์เต็ม 1024d (f32 = 4,096 ไบต์) ดึงมาจาก DB หลังสนาม<br>สนามใช้ไปแค่ ${revealed} seeds ≈ ${revealed} ไบต์ในการหา`;
  } else {
    db.textContent = '🗄 DB: ยังไม่ lookup — สนามยังหาเป้าหมายไม่เจอตัวเดียว';
  }
}
function pick(i) { target = i; revealed = 0; draw(); }
document.getElementById('pick').onclick = () => pick(Math.floor(Math.random() * N));
document.getElementById('step').onclick = () => { if (target < 0) return; revealed = Math.min(K, revealed + 1); draw(); };
document.getElementById('all').onclick = () => { if (target < 0) return; revealed = K; draw(); };
draw();
</script></body></html>"""

OUT.write_text(html.replace('__DATA__', data_js), encoding='utf-8')
print(f'wrote {OUT} ({OUT.stat().st_size/1024:.0f} KB)')
