"""gen_swarm.py — build mockup_swarm.html: canvas swarm, hover shows only
locked/matching points (non-matching points are not drawn at all).

Data: ALL 10000 bge docs. Position = top-2 PCA of the real 1024d vectors
(scaled to [0,1]). Fingerprint = int8 codes at 15 random dims (rng seed 0,
same cols as the v1 mockup). Interaction: pick a target by hovering/clicking
near a point OR random button; seed-count slider (1..15, presets 3/12/15);
LOCK button pins current matches (accumulates across seed changes, like
the swarm_locked_checked.html principle: locked points stay, new ones add).
Only matching-or-locked points are drawn — everything else is invisible.
"""
import json, pathlib
import numpy as np

DOCS = r'experiments\totem-thai-2026-12-21\null_test\bge_docs.npy'
OUT = pathlib.Path(r'experiments\small-gpu-embed-2026-12-30\mockup_swarm.html')

d = np.load(DOCS).astype(np.float32)
n = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-12)
# PCA top-2 via covariance eigendecomposition (1024x1024, fine)
mu = n.mean(axis=0)
cov = (n - mu).T @ (n - mu) / len(n)
vals, vecs = np.linalg.eigh(cov)
W = vecs[:, -2:]                                  # top-2 eigenvectors
xy = (n - mu) @ W
lo, hi = xy.min(axis=0), xy.max(axis=0)
xy = (xy - lo) / np.maximum(hi - lo, 1e-12)
scale = np.max(np.abs(n), axis=1, keepdims=True) / 127.0
codes = np.round(n / np.maximum(scale, 1e-12)).astype(np.int8)
cols = np.random.default_rng(0).choice(1024, size=15, replace=False)
fp = codes[:, cols]
print(f'points={len(d)} var explained top2={vals[-2:].sum()/vals.sum():.3f} '
      f'unique15={len(np.unique(fp,axis=0))}')

html = """<!doctype html>
<html lang="th"><head><meta charset="utf-8">
<title>Swarm 15-seed — hover เห็นเฉพาะจุดที่ล็อก/ตรง</title>
<style>
 :root{color-scheme:light dark} body{font-family:system-ui,Segoe UI,Tahoma,sans-serif;margin:0 auto;max-width:1000px;padding:16px}
 h1{font-size:20px} .sub{color:#888;font-size:13px;margin-bottom:10px}
 #c{width:100%;height:520px;display:block;background:#111;border-radius:10px;cursor:crosshair}
 .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0}
 button{font-size:15px;padding:8px 14px}
 button.on{background:#e67e22;color:#fff}
 #status{font-size:16px;margin:8px 0} .mono{font-family:ui-monospace,monospace;font-size:12px}
 input[type=range]{width:220px}
</style></head><body>
<h1>Swarm สนามเบา — hover เห็นเฉพาะจุดที่ล็อก/ตรง</h1>
<div class="sub">mockup v2 · จุดจริง 10,000 ตัว (bge corpus, วางด้วย PCA 2 มิติ) · พื้นสนามจางๆ ตลอด, จุดที่ตรง/ล็อกเด่นทับบน · hover แค่ลากวง คลิกตั้งเป้าหมาย · ล็อก = ตรึงกลุ่มที่ชนไว้ เปิด seed เพิ่ม/ลด กลุ่มที่ล็อกยังอยู่ (สะสมแบบ swarm_locked_checked)</div>
<div class="row">
 <button id="pick">🎲 สุ่มเป้าหมาย</button>
 <label>seeds ที่เปิด: <b id="klabel">3</b></label>
 <input id="k" type="range" min="1" max="15" value="3">
 <button data-k="3">3 หยาบ</button><button data-k="12">12 แยก</button><button data-k="15">15 แน่นอน</button>
 <button id="lock">🔒 ล็อกกลุ่มที่ตรง</button>
 <button id="clear">ปลดล็อกหมด</button>
</div>
<div id="status">เอาเมาส์ไป.hover บนสนามเพื่อเลือกเป้าหมายใกล้สุด หรือกดสุ่ม — จุดที่ไม่ตรงจะไม่แสดงเลย</div>
<canvas id="c"></canvas>
<div class="mono" id="info"></div>
<script>
const XY = __XY__, FP = __FP__;
const N = XY.length;
const cv = document.getElementById('c'), ctx = cv.getContext('2d');
let target = -1, K = 3;
const locked = new Set();
function fit() {
  const dpr = Math.min(devicePixelRatio || 1, 2);
  cv.width = cv.clientWidth * dpr; cv.height = cv.clientHeight * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}
function matches(i) {
  if (target < 0) return false;
  for (let k = 0; k < K; k++) if (FP[i][k] !== FP[target][k]) return false;
  return true;
}
function draw(hoverIdx = -1) {
  const W = cv.clientWidth, H = cv.clientHeight;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = '#223'; ctx.fillRect(0, 0, W, H);
  let shown = 0;
  // พื้นหลัง: ทุกจุดจางๆ เสมอ (สนามไม่เคยโล่ง) — ตรง/ล็อกวาดทับเด่นด้านบน
  ctx.fillStyle = 'rgba(120,160,210,0.22)';
  for (let i = 0; i < N; i++) {
    ctx.beginPath(); ctx.arc(XY[i][0] * W, XY[i][1] * H, 1.4, 0, 7); ctx.fill();
  }
  for (let i = 0; i < N; i++) {
    const isL = locked.has(i), isM = matches(i);
    if (!isL && !isM) continue;               // ไม่ตรงและไม่ล็อก = ไม่วาดเด่น (เหลือแค่พื้นจาง)
    shown++;
    const x = XY[i][0] * W, y = XY[i][1] * H;
    ctx.beginPath();
    ctx.fillStyle = i === target ? '#e74c3c' : isL ? '#f39c12' : '#2ecc71';
    ctx.arc(x, y, i === target ? 6 : 3, 0, 7); ctx.fill();
  }
  if (hoverIdx >= 0) {
    ctx.strokeStyle = '#fff'; ctx.beginPath();
    ctx.arc(XY[hoverIdx][0] * W, XY[hoverIdx][1] * H, 10, 0, 7); ctx.stroke();
  }
  const st = document.getElementById('status');
  st.textContent = target < 0
    ? 'hover แค่ลากวงดูจุดใกล้สุด · คลิกบนสนามเพื่อตั้งเป้าหมาย (หรือกดสุ่ม) · จุดตรง/ล็อกจะเด่นขึ้นมา'
    : `เป้าหมาย #${target} · seeds=${K} · แสดง ${shown} จุด (ตรง ${[...Array(N).keys()].filter(matches).length} + ล็อก ${locked.size} รวมบางส่วน)`;
  document.getElementById('info').textContent = target < 0 ? '' :
    `ลายนิ้วมือ[${K}]: [${FP[target].slice(0, K).join(', ')}]${locked.size ? ' · 🔒 ล็อกสะสม ' + locked.size + ' จุด' : ''}`;
}
function nearest(mx, my) {
  const W = cv.clientWidth, H = cv.clientHeight;
  let best = -1, bd = 1e18;
  for (let i = 0; i < N; i++) {
    const dx = XY[i][0] * W - mx, dy = XY[i][1] * H - my, d = dx * dx + dy * dy;
    if (d < bd) { bd = d; best = i; }
  }
  return best;
}
let hoverIdx = -1;
cv.addEventListener('pointermove', e => {
  const r = cv.getBoundingClientRect();
  hoverIdx = nearest(e.clientX - r.left, e.clientY - r.top);
  draw(hoverIdx);                              // hover แค่ลากวง ไม่เปลี่ยนเป้าหมาย
});
cv.addEventListener('pointerdown', e => {      // คลิกตั้งเป้าหมาย
  const r = cv.getBoundingClientRect();
  target = nearest(e.clientX - r.left, e.clientY - r.top);
  draw(target);
});
document.getElementById('pick').onclick = () => { target = Math.floor(Math.random() * N); draw(); };
const kEl = document.getElementById('k');
kEl.oninput = () => { K = +kEl.value; document.getElementById('klabel').textContent = K; draw(); };
document.querySelectorAll('[data-k]').forEach(b => b.onclick = () => {
  K = +b.dataset.k; kEl.value = K; document.getElementById('klabel').textContent = K; draw();
});
const lockBtn = document.getElementById('lock');
lockBtn.onclick = () => {
  if (target < 0) return;
  for (let i = 0; i < N; i++) if (matches(i)) locked.add(i);
  lockBtn.classList.toggle('on', locked.size > 0);
  draw();
};
document.getElementById('clear').onclick = () => { locked.clear(); lockBtn.classList.remove('on'); draw(); };
addEventListener('resize', () => { fit(); draw(); });
fit(); draw();
</script></body></html>"""

OUT.write_text(html.replace('__XY__', json.dumps(np.round(xy, 4).tolist()))
                    .replace('__FP__', json.dumps(fp.tolist())), encoding='utf-8')
print(f'wrote {OUT} ({OUT.stat().st_size/1024:.0f} KB)')
# ladder stats for the targets used in this session's earlier tests
for t in (0, 123, 4999):
    counts = [int(sum(1 for r in fp if list(r[:k]) == list(fp[t][:k]))) for k in (3, 12, 15)]
    print(f'target #{t}: matching at seeds 3/12/15 = {counts}')
