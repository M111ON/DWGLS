# Wave-Geometric FP16 Engine — กลไกและประวัติการเข้าใจผิด

> โฟลเดอร์: `I:\DWGLS-native-fs\experiments\Wave-Geometric FP16 Engine`
> Stack: Python + numpy (PoC) · ทดสอบแล้วบนข้อมูลจริง (ANN 54,373×384, gemma 256×512)
> วันที่: 2026-11-30

---

## 1. ภาพรวม — เราทำอะไร

**เป้าหมาย:** แปลงรหัส FP16 (16 บิต = 65,536 ค่า) ให้กลายเป็น **wave** (คลื่น) ที่ย้อนกลับได้ครบทุกบิต (lossless), deterministic, collision-free

**หลักการหลัก (MAP not COMPRESS):**
- ข้อมูลไม่ถูก "บีบ" หรือ "แปลงความหมาย" — geometry เป็น **address space** ที่ข้อมูลหาที่อยู่ของตัวเอง
- coordinate = data, ไม่มี hash, ไม่มี lookup table สำหรับ address resolution
- ผลพิสูจน์: fold/scale/reshape แล้วทุกอย่างเหมือนเดิม (memcmp/XOR match)

**สถาปัตยกรรม 9 โมดูล:**
```
FP16 INPUT → [01] Bit Decoder → [02] Data Splitter (4 nibble)
           → [03] HI/LO Relation → [04] Optical Lens (conic)
           → [05] Geometry Engine → [06] Wave Generator
           → [07] Representation → [08] Inverse Engine → FP16 OUTPUT
           → [09] Bit Validator
```

---

## 2. Core mechanism: FP16 → wave (lossless)

### 2.1 การแบ่งข้อมูล (HI/LO)

```
FP16 16 bit = HI byte (8 bit) + LO byte (8 bit)
HI = bits 15..8,  LO = bits 7..0
```

### 2.2 Ordered relation (HI vs LO)

```
s = sign(HI - LO)   → +1 (HI>LO), -1 (LO>HI), 0 (เท่ากัน)
k = |HI - LO|       → ชั้นวง (ring layer)
p = min(HI, LO)     → ตำแหน่งบนวง
```

**กฎสำคัญ:** ลำดับต้องไม่สูญหาย — คู่ที่สลับ HI/LO ต้องได้ address คนละอัน (ยกเว้น HI=LO)

### 2.3 Geometry address (nested rings)

```
ring = 0 ถ้า k=0 ไม่งั้น 1 + 2*(k-1) + (s<0)
address = RING_BASE[ring] + p   → 0..65535, dense, 0 gap
```

- จำนวน rings = 1 + 2×255 = 511
- แต่ละ ring size = 256 - k (ลดลงตาม k)
- Inverse: `searchsorted(RING_BASE, addr)` → s, k, p

### 2.4 Wave generation (phasor)

```
phase0 = p
step   = s * k   (CCW ถ้า +, CW ถ้า -)
wave[t] = COS[(p + t*step) & (M-1)] , SIN[...]   t = 0..7
```

- Phase table M = 1024 steps (10 bit), collision-free (assert unique)
- T = 8 samples, amplitude scale 2^14
- Integer phasor (int16) — ไม่ใช้ float

### 2.5 Inverse (decode)

```
ph0 = phase_of(w[0])   # arctan2
ph1 = phase_of(w[1])
step = ph1 - ph0
s = sign(step), k = |step|, p = ph0
verify: regenerate all 8 samples, must match (tamper detection)
```

### 2.6 ผลพิสูจน์ (E1–E4)

| Experiment | ผล |
|---|---|
| E1 Raw round-trip (65536 codes) | PASS 65536/65536 |
| E2 Ordered relation (swap HI/LO) | PASS — address เปลี่ยน iff HI≠LO |
| E3 Geometry coverage | PASS — 65536 unique, dense 0..65535 |
| E4 Waveform | PASS — inverse success 65536/65536, 0 collisions, tamper detected |
| E5 Dual A/B (wave vs lookup) | PASS — address ตรงกัน |
| E6 Storage | address-only 2 byte/code; waveform 32 byte/code (expansion, ไม่บีบ) |

---

## 3. สิ่งที่เข้าใจผิด + การแก้ (ตามลำดับเวลา)

### 3.1 "Wave = ที่เก็บข้อมูล" (เข้าใจผิดแรก)

**เดิม:** เก็บ wave samples (T=8 × 2 int16 = 32 byte/code) → ขยาย 16× จาก raw 2 byte

**แก้:** Wave = **rendered** ไม่ใช่ stored. เก็บ address (2 byte/code) เท่านั้น, วาด wave เมื่อต้องดู (`m06_wave` on demand)

> กฎ: Rendered Waveform ไม่ใช่ตัวเก็บข้อมูล — เก็บจำนวนเต็ม วาดเมื่อต้องดู

### 3.2 "แม่พิม (mold) จำเป็นสำหรับ storage" (เข้าใจผิด)

**เดิม:** คิดว่าต้องบันทึก mold (tables, structure) เป็นส่วนหนึ่งของข้อมูล

**แก้:** Mold = **rendering aid** (KB, บันทึกครั้งเดียว) ไม่ใช่ storage requirement. Core = bijection address ↔ code. ถ้าไม่ render → ไม่ต้องการ mold

### 3.3 "Ring-based address (256-k) ดีพอ" (เข้าใจผิด)

**เดิม:** ใช้ ring size = 256 - k (ไม่เป็น 2^n) → inverse ต้อง searchsorted (table) ต่อ code

**แก้:** Upgrade เป็น **recursive subdivision 2^n** (Morton/Z-order) → address = bit-path ล้วน, inverse = bit deinterleave (O(1), ไม่ต้อง table)

> ภาพ 4: Recursive Subdivision บริสุทธิ์ = 2^n, 16 ระดับ = 2^16 = FP16 space, address = bit-path, ย้อนกลับได้ด้วย shift

### 3.4 "Conic sections (ellipse/parabola/hyperbola) จำเป็น" (เข้าใจผิด)

**เดิม:** แผน E3 ทดลอง Conic families สำหรับ HI/LO relation

**แก้:** Lens = **DFT** (Fourier transform ที่ระนาบโฟกัส) — ไม่ต้องสมมติ conic. โมดูล Optical Lens = DFT ไม่ใช่ conic label

> ภาพ 1 = Gabor/Morlet wavelet (sinusoid × Gaussian) = phasor ที่หมุนเป็นเกลียว. เลนส์บางจริงทำ Fourier transform ให้เอง

### 3.5 "Wavelet ต้องทำตามแกน dim" (เข้าใจผิด)

**เดิม:** คิดว่าต้องทำ wavelet transform ตามแกน dim ของ embedding

**แก้:** Wavelet = **ตัวต้นไม้เอง** (ชั้น = scale, ตำแหน่ง = t₀). ไม่ต้องทำตามแกน dim — ต้นไม้ (tree) IS the wavelet

### 3.6 "กระสวย (hourglass) = จำนวน node ลดลงตอนขากลับ" (เข้าใจผิด)

**เดิม:** นับว่าจำนวน node ลดลงตอนขากลับ

**แก้:** ไม่จริง — node ชั้นล่างมีพ่อเดียว. กระสวยมีได้เฉพาะ "ที่ว่าง 3^m เทียบ 4^m" หรือซองความซ้ำซ้อนด้านเดียว. ต้นไม้ในรูป EvalTree เป็น hierarchy ของ cluster ไม่ใช่ digit tree

### 3.7 "A นำ/B นำ ล็อกช่องแรก" (เข้าใจผิด)

**เดิม:** คิดว่า A ต้องอยู่ช่องแรกเสมอ

**แก้ (Po):** ไม่ล็อก A ช่องแรก — AB/BA ไม่ต้องนิยามใครก่อน, "ซ้ำ = share" ไม่ใช่ข้อห้าม

### 3.8 "สลับ A↔B = XOR 3" (เข้าใจผิด)

**เดิม:** คิดว่าสลับ = XOR 3

**แก้:** ไม่ใช่ — ไม่ล็อก A ช่องแรก, AB/BA ไม่ต้องนิยาม

### 3.9 "LO ใช้ HI เป็นบริบทจะช่วย" (เข้าใจผิดบางส่วน)

**เดิม:** คิดว่า LO|HI จะลด entropy

**แก้:** LO|HI แย่ลงบน gemma (overfit, ตาราง 256×256 เรียนรู้จาก 65k ไม่ทัน). บน ANN แทบไม่ช่วย → ตัดความสำคัญลง

---

## 4. Recursive bit-path mold (upgrade)

### 4.1 ปัญหาของ ring-based (เดิม)

- ring size = 256 - k (ไม่เป็น 2^n)
- inverse ต้อง `searchsorted` (table) ต่อ code → O(log n)
- ไม่เข้ากับ "recursive subdivision 2^n" ของ Po

### 4.2 ทางแก้: Morton (Z-order) code

```
spread(x): byte → 16-bit, bits ในตำแหน่งคู่
morton(hi, lo) = spread(hi) | (spread(lo) << 1)
demorton(addr): deinterleave bits → hi, lo
```

- Address = bit-path ของ recursive 2D subdivision (Z-order) ของกริด 256×256
- แต่ละ bit = หนึ่งชั้น subdivision (level 0..15)
- Inverse = bit deinterleave (O(1) ต่อ element, ไม่ต้อง table)
- Bijection 65536/65536 ✅
- Swap property: address เปลี่ยน iff HI≠LO ✅
- Wave round-trip ✅
- Code round-trip ผ่าน address ✅
- Address-only storage 2 byte/code ✅ (ไม่เก็บ wave)

### 4.3 ผลทดสอบ (x_recursive_morton.py, x_recursive_morton2.py)

| Test | ผล |
|---|---|
| Bijection | 65536/65536 PASS |
| Inverse round-trip | PASS |
| Swap property | PASS |
| Wave round-trip | PASS |
| Code round-trip via addr | PASS |
| Deterministic | PASS |
| 0 waveform collisions | PASS (65536 unique) |
| Tamper detection | PASS |
| Address-only storage | PASS (65536/65536) |
| Noise (0) | PASS (100%) |
| Encode/decode speed | 1.29 ms / 9.02 ms (65536 codes) |

---

## 5. ctx codec experiments (X0–X6)

ctx codec = บีบอัด embedding FP16 ด้วย context (HI bit-tree 8 ระดับ under context + LO raw)

### 5.1 X0 baseline (reproduced, ALL PASS)

| ชุด | plain | ctx |
|---|---|---|
| gemma 256×512 | 13.598 b | 13.059 b |
| ANN 1000×384 | 13.051 b | 11.877 b |

### 5.2 X1 expand context (honest train/test)

| variant | gemma HI | ANN HI |
|---|---|---|
| baseline (prev>>2+sign) | 5.089 | 3.887 |
| (a) dim index | 5.778 | 3.957 |
| (b) prev full 256 | 5.216 | 3.909 |
| (c) two prev | 5.216 | 3.973 |
| (d) adj dim | 5.752 | 5.090 |
| (e) dim+prev | 6.927 | 4.532 |

**ผล:** ไม่มี variant ที่ดีกว่า baseline ≥0.02 → คงเดิม

### 5.3 X2 context mixing

- Weighted mix λ=0.5: ANN 3.867 (gain 0.020), gemma 5.118 (แย่)
- **ผล:** candidate เท่านั้น, marginal, ไม่ robust

### 5.4 X3 predictor low-rank + residual

| mode | gemma | ANN |
|---|---|---|
| mean | 13.583 | 11.977 |
| svd k=8 | 14.305 | 12.299 |
| svd k=32 | 16.153 | 13.463 |

**ผล:** factor cost คุม → ไม่ผ่าน (baseline ดีกว่า)

### 5.5 X4 LO trim (lossy, รอ Po อนุมัติ)

| b | cos | recall@10 | est b/val |
|---|---|---|---|
| 2 | 1.000000 | 0.9985 | 9.964 |
| 4 | 0.999994 | 0.9945 | 7.964 |
| 6 | 0.999902 | 0.9715 | 5.964 |
| 8 | 0.998480 | 0.9205 | 3.964 |

**Candidate:** b=4 (recall ≥0.99), แต่ lossy → ต้อง Po อนุมัติ

### 5.6 X5 reorder rows

- Greedy NN reorder: ANN HI 3.924 → 3.694 (gain +0.230, net +0.205 หลัง perm cost 0.025)
- PC1 sort: แย่ (-0.084)
- **Integrated (x5_reorder_codec.py):** ANN 11.877 → 11.779 (+0.098), gemma 13.059 → 13.031 (+0.027), roundtrip EXACT

**ผล:** PASS — candidate ที่ดีที่สุด

### 5.7 X6 rank energy (real weights, Qwen3-0.6B)

- Weights ไม่ low-rank: rank-8 energy 3–17%, rank-32 8–27%
- LittleBit full form ไม่คุ้มโดยไม่ QAT

---

## 6. A S C B gate (X7)

- กฎ: ช่อง `A | S | C | B`, S = ช่องร่วม, C = ทั้งสอง, ถ้า C มา S=0 → 11 สถานะ
- ทดสอบ standalone: occupancy cost 5.04 b/val (real data)
- ctx codec HI = 3.96 b/val (ดีกว่า)
- **ผล:** ไม่จำเป็นสำหรับ compression — สามารถทิ้งได้

---

## 7. Muscle / multi-string

- 2 strings × 4 harmonics = 8 harmonics, 32-bit code
- Exact decode 2000/2000 (100%)
- Superposition separable by frequency (DFT)
- Storage: N×2 byte/code + mold ครั้งเดียว

**เส้นที่ 2+ = ข้อมูลชิ้นถัดไปหรือช่องสัญญาณถัดไป** (ไม่ใช่ข้อมูลเดียวกันซ้ำ)

---

## 8. Key insights (Po's corrections)

1. **Wave = rendered, not stored** — เก็บ address 2 byte, วาดเมื่อต้องดู
2. **Mold = rendering aid, not storage** — KB ครั้งเดียว, ไม่ต่อ code
3. **Core = bijection** address ↔ code — ไม่ต้องการ mold
4. **Recursive 2^n = upgrade** ของ mold (bit-path, O(1) inverse)
5. **Lens = DFT** ไม่ใช่ conic
6. **Wavelet = ต้นไม้เอง** (ชั้น = scale)
7. **LO ไม่บีบได้** (7.998 b) — ความซ้ำซ้อนอยู่ที่ HI
8. **Compression trap:** rearrangement ไม่ลด entropy บน real data (full entropy)
9. **MAP not COMPRESS:** geometry = address space, ไม่ inspect bytes

---

## 9. สรุปสิ่งที่เหลือ

1. เปลี่ยน mold เป็น recursive bit-path ใน engine หลัก (upgrade, ไม่ใช่ feasibility)
2. ลด representation size ให้ต่ำกว่า 2 byte/code (ถ้าต้องการ compression)
3. Gaussian envelope (γ,t₀) เป็นช่องข้อมูลเพิ่ม (optional)
4. Multi-string PoC → production (ถ้าต้องการ)
5. X4 LO trim — รอ Po อนุมัติ (lossy)

**Core ผ่านแล้วตั้งแต่ E4** — ที่เหลือเป็น upgrade/optimization

---

## 10. ไฟล์สำคัญ

| ไฟล์ | หน้าที่ |
|---|---|
| `wgfp16 (2).py` | core engine v0.1 (modules 01-09, E1-E6) |
| `wgfp16_epicycle.py` | harmonic wave variant (4 rings, DFT decode) |
| `wgfp16_muscle.py` | multi-string superposition |
| `x_recursive_morton.py` | recursive bit-path mold test |
| `x_recursive_morton2.py` | extended tests (tamper, noise, speed) |
| `wgfp16_ctxcodec.py` | context compression (embeddings) |
| `x5_reorder_codec.py` | reorder integration (roundtrip EXACT) |
| `wgfp16_gate11.py` | A S C B gate (standalone, PASS) |
| `results/summary.md` | X0-X6 experiment summary |
| `FINAL_STATUS.md` | final status snapshot |
