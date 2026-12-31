"""gen_swarm.py — build mockup_swarm.html: canvas swarm, hover shows only
locked/matching points (non-matching points are not drawn at all).

Data: ALL 10000 bge docs. Position = top-2 PCA of the real 1024d vectors
(scaled to [0,1]). Fingerprint = int8 codes at 15 random dims (rng seed 0,
same cols as the v1 mockup). Interaction: pick a target by hovering/clicking
near a point OR random button; seed-count slider (1..15, presets 3/12/15);
LOCK button pins current matches (accumulates across seed changes, like
the swarm_locked_checked.html principle: locked points stay, new ones add).
Only matching-or-locked points are drawn — everything else is invisible.

Inner-pair engine (owner 2026-12-31): each seed byte b=code+128 splits
by the decode-book rule token=b//4 (0..63: 52 letters + 12 numbers pool),
symbol=b%4. The 12 layer-2 seeds (idx 3..14) carry INNER PAIRS: outer
token seen on the face, inner partner = same token with symbol mirrored
(3-sym). PAIRMODE (default on): match requires token equality on every
revealed seed, plus symbol equality on layer-2 seeds (k>=3) — the inner
pair is a separate refinement stage, not bundled into raw byte equality.
Partner values are derived in JS from FP (decode-book rule), never stored.
"""
import json, pathlib
import numpy as np

DOCS = r'experiments\totem-thai-2026-12-21\null_test\bge_docs.npy'
OUT = pathlib.Path(__file__).with_name('mockup_swarm.html')  # tools/ann copy (ANN line home)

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
 .layout{display:flex;gap:12px;align-items:flex-start}
 .layout .cvwrap{flex:1} .layout #c{height:560px}
 #dice{width:330px;border:2px solid #4a90d9;border-radius:10px;padding:10px}
 #dice h3{margin:4px 0 8px;font-size:15px}
 #dice .mono{white-space:pre-line}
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
 <button id="pairbtn" class="on">🧩 inner pair 12 คู่: เปิด</button>
 <label>🔍 เลนส์ <b id="lenslabel">1.0×</b></label>
 <input id="lens" type="range" min="100" max="600" value="100">
 <button id="lensbtn" class="on">เลนส์: เปิด</button>
</div>
<div id="status">เอาเมาส์ไป.hover บนสนามเพื่อเลือกเป้าหมายใกล้สุด หรือกดสุ่ม — จุดที่ไม่ตรงจะไม่แสดงเลย</div>
<div class="layout">
 <div class="cvwrap"><canvas id="c"></canvas></div>
 <div id="dice"><h3>🎲 Cube 2 ชั้น — ยังไม่ได้เลือกจุด</h3>
 <div class="mono">คลิกจุดในสนามเพื่อเปิด cube ของจุดนั้น</div>
 <div id="diceSvg"></div><div class="mono" id="diceInfo"></div></div>
</div>
<div class="mono" id="info"></div>
<script>
const XY = __XY__, FP = __FP__;
const N = XY.length;
const cv = document.getElementById('c'), ctx = cv.getContext('2d');
let target = -1, K = 3;
const locked = new Set();
let PAIRMODE = true;   // inner pair engine: token stage + symbol stage
function fit() {
  const dpr = Math.min(devicePixelRatio || 1, 2);
  cv.width = cv.clientWidth * dpr; cv.height = cv.clientHeight * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}
// decode-book split of a seed code — dual format, bounds-safe (2026-12-31):
// legacy 8-bit: byte = code+128, token = byte>>2 (0..63), symbol = byte&3.
// new 16-bit: token = bits15-10, symbol = bits9-8, colour = bits7-0.
// Format auto-detected from FP range; fields masked to bit-width.
const SEED16 = FP.some(row => row.some(v => v < -128 || v > 255));
function seedParts(v) {
  if (SEED16) { const u = v & 0xFFFF; return { token: (u >> 10) & 63, symbol: (u >> 8) & 3, colour: u & 255 }; }
  const b = (v + 128) & 255;
  return { token: (b >> 2) & 63, symbol: b & 3, colour: b };
}
function tokOf(v) { return seedParts(v).token; }
function symOf(v) { return seedParts(v).symbol; }
function colOf(v) { return seedParts(v).colour; }
// inner partner: same token, symbol mirrored 3-sym (inside<->outside pair)
function innerPartner(v) {
  if (SEED16) { const u = v & 0xFFFF; return (u & ~0x300) | ((3 - ((u >> 8) & 3)) << 8); }
  const b = (v + 128) & 255;
  return ((b & ~3) | (3 - (b & 3))) - 128;
}
function matches(i) {
  if (target < 0) return false;
  const kw = Math.min(K, FP[i].length, FP[target].length); // bounds guard
  for (let k = 0; k < kw; k++) {
    if (PAIRMODE) {
      if (tokOf(FP[i][k]) !== tokOf(FP[target][k])) return false;
      if (k >= 3 && symOf(FP[i][k]) !== symOf(FP[target][k])) return false;
    } else if (FP[i][k] !== FP[target][k]) return false;
  }
  return true;
}
let lastDice = -2;
function drawDice() {
  if (target === lastDice) return; lastDice = target;
  const panel = document.getElementById('dice');
  const box = document.getElementById('diceSvg'), info = document.getElementById('diceInfo');
  if (target < 0) { box.innerHTML = ''; return; }
  const S = FP[target], CX = 155, CY = 82, U = 40;
  const P = (x, y, z) => [CX + (x - y) * U, CY + (x + y) * U * 0.5 - z * U * 1.05];
  const quad = pts => pts.map(p => p.map(v => v.toFixed(1)).join(',')).join(' ');
  const cen = pts => [pts.reduce((a, p) => a + p[0], 0) / 4, pts.reduce((a, p) => a + p[1], 0) / 4];
  let svg = '<svg viewBox="-18 -34 346 335" width="100%">';
  const texts = [];
  const face = (pts, fill, label, pushOut = false, small = '') => {
    svg += `<polygon points="${quad(pts)}" fill="${fill}" stroke="#333" stroke-width="1.2" opacity="0.92"/>`;
    const c0 = cen(pts);
    let c = c0;
    if (pushOut) {  // ช่องติดจุดกลาง: ขยับเลข seed ออก 8px ยังอยู่ในช่องตัวเอง
      const ctrPt0 = P(2, 2, 2);
      let dx = c0[0] - ctrPt0[0], dy = c0[1] - ctrPt0[1];
      const len = Math.hypot(dx, dy) || 1;
      c = [c0[0] + dx / len * 8, c0[1] + dy / len * 8];
    }
    // seed คือตัวอักษร (ป้ายหลักกลางหน้า); ตัวเลข int8 คือข้อมูลด้านใน (ตัวเล็กมุมช่อง)
    texts.push({ x: c[0], y: c[1] + 2, str: small, size: 14, fill: '#111' });
    const lp = [c0[0] + (pts[0][0] - c0[0]) * 0.62, c0[1] + (pts[0][1] - c0[1]) * 0.62];
    texts.push({ x: lp[0], y: lp[1] + 3, str: label, size: 9, fill: '#222', opacity: 0.8 });
  };
  // ด้านซ้าย (y=2) -> seeds[7..10] ตัวเล็ก a-d; ขวา (x=2) -> seeds[11..14] e-h; บน (z=2) -> seeds[3..6] i-l
  let j = 0;
  for (let z = 1; z >= 0; z--) for (let x = 0; x < 2; x++)
    face([P(x,2,z), P(x+1,2,z), P(x+1,2,z+1), P(x,2,z+1)], '#7fb3e8', PAIRMODE ? innerPartner(S[7 + j]) : S[7 + j], x === 1 && z === 1, 'abcd'[j]), j++;
  j = 0;
  for (let z = 1; z >= 0; z--) for (let y = 0; y < 2; y++)
    face([P(2,y,z), P(2,y+1,z), P(2,y+1,z+1), P(2,y,z+1)], '#e88a7b', PAIRMODE ? innerPartner(S[11 + j]) : S[11 + j], y === 1 && z === 1, 'efgh'[j]), j++;
  j = 0;
  for (let y = 0; y < 2; y++) for (let x = 0; x < 2; x++)
    face([P(x,y,2), P(x+1,y,2), P(x+1,y+1,2), P(x,y+1,2)], '#f7d774', PAIRMODE ? innerPartner(S[3 + j]) : S[3 + j], x === 1 && y === 1, 'ijkl'[j]), j++;
  // ตัวใหญ่ A/B/C สกรีนเป็นพื้นหลังของแต่ละหน้าใหญ่ตามสี (วาดทับพื้นหน้า ใต้เลข seed)
  const marks = [['A', P(1,1,2), '#b8860b'], ['B', P(1,2,1), '#2b5ea7'], ['C', P(2,1,1), '#b03a2e']];
  for (const [ch, c, fill] of marks)
    svg += `<text x="${c[0]}" y="${c[1] + 20}" text-anchor="middle" font-size="58" font-weight="900" fill="${fill}" opacity="0.30">${ch}</text>`;
  for (const t of texts)
    svg += `<text x="${t.x.toFixed(1)}" y="${t.y.toFixed(1)}" text-anchor="middle" font-size="${t.size}" font-weight="bold" fill="${t.fill}"${t.opacity ? ` opacity="${t.opacity}"` : ''}>${t.str}</text>`;
  svg += '</svg>';
  box.innerHTML = svg;
  panel.querySelector('h3').textContent = '🎲 Cube 2 ชั้น — เป้าหมาย #' + target;
  info.textContent =
    `จัดวาง 2x2:  A D / B C\n` +
    `ลิงก์: ab ✓ · bc ✓ · cd ✓ · ad ✗ (รอยต่อเปิด = ทางเข้าออกระดับบน)\n` +
    `ชั้น 1 seed: A(บน)=${S[0]} B(ซ้าย)=${S[1]} C(ขวา)=${S[2]}\n` +
    `ชั้น 2 seed: i-l(บน)=[${S.slice(3,7).join(',')}] a-d(ซ้าย)=[${S.slice(7,11).join(',')}] e-h(ขวา)=[${S.slice(11,15).join(',')}] — ตัวอักษรคือ seed, เลขในวงเล็บคือข้อมูลด้านใน\n` +
    (PAIRMODE
      ? `inner pair 12 คู่ (token/sym → คู่ตรงข้าม): ` +
        S.slice(3).map((v, i) => `${'ijklabcd efgh'.replace(' ', '')[i]}:${tokOf(v)}/${symOf(v)}→${innerPartner(v)}`).join(' ') + `\n`
        + `มุมช่องตอนนี้โชว์ค่าคู่ใน (partner) ไม่ใช่ค่าเดิม\n`
      : ``) +
    `ด้านหลังอีก 12 หน้า (m-x) อยู่ฝั่งมองไม่เห็นจากมุมนี้`;
}
// ── เลนส์ (lens): วงขยายตามจุดที่ hover/เป้าหมาย — แสดงทุกจุดข้างในแบบขยาย
// 10,000 จุดบน canvas ล้วน ไม่หนักอะไร (owner: แสดงเยอะได้เลย)
let lensOn = true, lensZoom = 1.0;
function drawLens(hoverIdx, W, H) {
  if (!lensOn) return;
  const cIdx = hoverIdx >= 0 ? hoverIdx : target;
  const cx = cIdx >= 0 ? XY[cIdx][0] * W : W / 2, cy = cIdx >= 0 ? XY[cIdx][1] * H : H / 2;
  const R = Math.min(W, H) * 0.22, srcR = R / lensZoom;
  ctx.save();
  ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.clip();
  ctx.fillStyle = 'rgba(255,255,255,0.10)'; ctx.fillRect(cx - R, cy - R, R * 2, R * 2);
  for (let i = 0; i < N; i++) {
    const dx = XY[i][0] * W - cx, dy = XY[i][1] * H - cy;
    if (dx * dx + dy * dy > srcR * srcR) continue;
    ctx.fillStyle = i === target ? '#e74c3c' : locked.has(i) ? '#f39c12'
                  : matches(i) ? '#2ecc71' : 'rgba(210,230,255,0.95)';
    ctx.beginPath(); ctx.arc(cx + dx * lensZoom, cy + dy * lensZoom, i === target ? 5 : 2.5, 0, 7); ctx.fill();
  }
  ctx.restore();
  ctx.strokeStyle = 'rgba(255,255,255,0.85)'; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.stroke();
  ctx.fillStyle = '#fff'; ctx.font = '12px sans-serif';
  ctx.fillText('🔍 ' + lensZoom.toFixed(1) + '×', cx + 8, cy - R + 16);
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
  drawLens(hoverIdx, W, H); // เลนส์: วงขยายรอบ hover/เป้าหมาย แสดงทุกจุดข้างในไม่หนัก (10k จุด canvas ล้วน)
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
  drawDice();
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
// capacity follows the data: slider max = fingerprint width (was hard 15)
kEl.max = FP[0] ? FP[0].length : 15;
function setK(n) {
  K = Math.max(1, Math.min(+n || 1, FP[0] ? FP[0].length : 15));
  kEl.value = K; document.getElementById('klabel').textContent = K;
}
kEl.oninput = () => { setK(kEl.value); draw(); };
document.querySelectorAll('[data-k]').forEach(b => b.onclick = () => {
  setK(b.dataset.k); draw();
});
const lockBtn = document.getElementById('lock');
lockBtn.onclick = () => {
  if (target < 0) return;
  for (let i = 0; i < N; i++) if (matches(i)) locked.add(i);
  lockBtn.classList.toggle('on', locked.size > 0);
  draw();
};
document.getElementById('clear').onclick = () => { locked.clear(); lockBtn.classList.remove('on'); draw(); };
const pairBtn = document.getElementById('pairbtn');
pairBtn.onclick = () => {
  PAIRMODE = !PAIRMODE;
  pairBtn.textContent = PAIRMODE ? '🧩 inner pair 12 คู่: เปิด' : '🧩 inner pair 12 คู่: ปิด (raw)';
  pairBtn.classList.toggle('on', PAIRMODE);
  lastDice = -2; draw();   // invalidate cube cache so face values re-render
};
const lensEl = document.getElementById('lens'), lensBtn = document.getElementById('lensbtn');
lensEl.oninput = () => {
  lensZoom = Math.max(1, Math.min(6, +lensEl.value / 100));
  document.getElementById('lenslabel').textContent = lensZoom.toFixed(1) + '×';
  draw(hoverIdx);
};
lensBtn.onclick = () => {
  lensOn = !lensOn;
  lensBtn.textContent = lensOn ? 'เลนส์: เปิด' : 'เลนส์: ปิด';
  lensBtn.classList.toggle('on', lensOn);
  draw(hoverIdx);
};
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
# pair-mode ladder: token-only (coarse) -> +inner symbol on layer2 seeds
_b = fp.astype(np.int16) + 128
_tok, _sym = _b // 4, _b % 4
for t in (0, 123, 4999):
    def _pm(k):
        n = 0
        for r in range(len(fp)):
            if PAIR_OK(r, t, k):
                n += 1
        return n
    def PAIR_OK(r, t, k):
        import numpy as _np
        if not _np.all(_tok[r][:k] == _tok[t][:k]):
            return False
        return bool(_np.all(_sym[r][3:k] == _sym[t][3:k])) if k > 3 else True
    pc = [_pm(k) for k in (3, 12, 15)]
    print(f'target #{t}: PAIR ladder token3 / pair12 / pair15 = {pc}')
