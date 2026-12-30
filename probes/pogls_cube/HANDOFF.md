# Handoff: 4³ Hilbert / LetterCube / slack ใน bf16
วันที่: 2026-12-19 · ผู้ใช้: Win · ภาษาที่คุยกัน: ไทย (ตอบสั้นแบบแชท โค้ดให้เต็ม)

## เป้าหมาย
ศึกษา "ซอก/ช่องว่างระหว่าง cell" ในโครง container 4³ (7 ระนาบ, 14 ทิศ, 8 octant) ว่าใช้ทำอะไรได้จริง
(finetune ดึงค่า, paste board/scratch, ที่อยู่ที่กระโดดตรงได้) และออกแบบระบบคีย์ LetterCube

## ตัดสินใจแล้ว (ผู้ใช้เลือกเอง)
- cube ซ้อน: กรอบ 1³ ครอบ mini 8 ก้อน (2³) = 54 หน้า = 27 คู่ ไม่ใช่กริด 4³ แบน
- ข้างใน (12 คู่ กลางเส้น) = การ์ด 1–13 เขียนเป็นตัวเลข; ข้างนอก (ปลายเส้น 12 + กรอบ 3) = letter A–Z
- pool ใช้ 26 คู่ตามเดิม; J/joker สำรองที่จุดกลาง ยังไม่เปิด (ค่อย +1 ถ้าไม่พอ)
- ใหญ่/เล็กของ letter derive จากพาริตีรหัสตัวอักษร (0 bit) การ์ดใช้ + / −
- เป้าหมายเสริมที่เปิดไว้: matryoshka/nested (dim เล็กชี้คลังใหญ่, cascade ด้วย gate)

## ผลที่พิสูจน์/วัดแล้ว
1. วงจร C1→C2→C4→C3→C7→C8→C6→C5→C1 = Gray cycle บน Q3 = ลำดับ octant ของ Hilbert 3D (ปิดวง) เทียบแล้วเท่ากันภายใต้สมมาตร cube; capo (C1–C3, C2–C6, C4–C8, C5–C7) เป็น perfect matching ตก mini ก้อนละ 1  (code/proof.py)
2. Locality/seam บน 4³: ค่าเฉลี่ย |ΔI| ทุกแบบ ≈ 7; Hilbert 3D ต่อเนื่องเต็ม (0 jump) แต่ max 59; floor ธรรมดา jump 3 จุด, floor งูเลื้อย 0 jump  (code/seek.py, seek2.py)  — วัดแค่ระยะ index ไม่ใช่เวลา seek
3. ถ้า letter/การ์ดเป็น address ตรง ระยะ index ไม่กระทบ random access
4. นับหน้า: mini 48 (ใน 24 + นอก 24) + กรอบ 6 = 54 = 27 คู่  (code/pool_check.py)
5. การ์ดข้างใน: 8 ขอบวงจร = 1–8, capo = 9–12, 13 = สำรอง/ตัวตรวจ ("ตัวที่เหลือ")  (code/card_inside.py)
6. viz v2 (viz/LetterCube Chain v2.html): โหมดแถวข้อต่อตรงครบถึง n=32 (476,160/476,160); โหมดต่อก้อนก่อนหน้าตรงราว 37% (ไม่รับประกัน)  (code/harness.js ตรวจด้วย node)
7. น้ำหนักจริง Qwen3: ไม่มีโครงสร้างเชิงพื้นที่ (autocorr ≈ 0) vertex smoothing ไม่ชนะ shrink; low-rank ไม่คุ้ม; ค่า vertex ที่เก็บตอนเขียนได้ ~42% ของ noise ที่ 27/64 memory (ไม่ขึ้นกับข้อมูล)
8. Scratch ในซอก: ใช้ได้เมื่อจองที่จริง (isolation + carry ผ่าน) แต่ไม่ฟรี: ช่อง 16 bit +23.4%, 8 bit +11.7%, คีย์ +12%; ถ้าไม่จองที่ ต้องดัน cell ให้ผิดระหว่างถือค่า  (code/scratch_test.py)
9. bf16 มีที่ว่าง lossless ~34% (เอนโทรปี 10.6/16, exponent ~2.65 bit) ผลจริง layer 0 q_proj/down_proj; ก้อน 64 ที่งบ 12 bit/ค่า ล้น 0.1–0.6%, ที่ 11 bit ล้น 4–8% (code/slack_test.py, slack_test2.py)
10. nested precision: slice แบบ round = direct เมื่อ baseline แฟร์ (int8 ~44 dB, int4 ~19.6, int2 ~7.4)
11. codec ก้อน 64 ค่า สล็อต 1,024 bit: A (768 bit) = sign+mantissa ดิบ + exponent Huffman, R (256 bit) = คีย์ 123 + scratch 15×8 = 243; ก้อนล้น → flag + spill. ข้อมูลจำลอง: bit-exact ทุกก้อน (รวม NaN/inf/subnormal/−0), memory ≈ 100% ของ bf16 ดิบ  (code/codec_test.py)

## ยังไม่ได้ทำ / ข้อจำกัด
- codec_test.py ยังไม่ได้รันบนน้ำหนักจริง ← ข้อตัดสินถัดไป
- ยังไม่ได้ผูกคีย์กับ cell ใน Hilbert 4³ และไม่ได้วัดเวลา seek ใน C/GPU
- วัด SQNR ของน้ำหนัก ไม่ใช่ perplexity; ทดสอบแค่ชั้น 0; ก้อนเรียงตามลำดับเก็บ (ไม่ใช่ Hilbert)
- ขนาด 16 ไบต์/ก้อน และขนาดสล็อตเป็นตัวเลขคำนวณ ยังไม่มีโค้ดแพ็กจริง; ถอดรหัสเป็น Python
- ก้อนล้นไม่มีที่ว่างในตัว ต้องมี spill จริง (ตอนนี้เป็น dict); metadata ของ spill ยังไม่นับ
- ผลที่เคยมีคนสรุปว่า "slice พังเมื่อ outlier" ไม่ถูก: ที่พังคือ floor แบบไม่มีระดับศูนย์ (round ปกติ)
- ยังไม่ได้ทดสอบ: การ์ดขั้นสี/ดอก, joker, cascade retrieval ด้วย nomic/Gemini embed (HF โหลดจากเครื่อง Claude ไม่ได้)

## ถัดไปตามลำดับ
1. `python code/codec_test.py ไฟล์.safetensors q_proj` (ต้อง pip install safetensors numpy torch) ส่งผลกลับ
2. ผูกคีย์ 54 หน้า → cell/mini ใน Hilbert 4³ แล้ววัดเวลา seek ใน C เทียบสูตร Hilbert และ row-major
3. ทดสอบตรวจความผิดพลาด (สลับ letter/ก้อน) เทียบ CRC
4. nested/cascade: nomic-embed v1.5 64→768 dim, หรือ MSB-plane streaming กับน้ำหนัก

## วิธีรัน
- code/*.py: python 3 + numpy (ส่วน slack_test/codec_test ใช้ safetensors+torch กับไฟล์จริง; ใส่ --synthetic เพื่อทดสอบโดยไม่มีไฟล์)
- code/harness.js: `node code/harness.js "viz/LetterCube Chain v2.html"` (สกัดสคริปต์จากหน้า HTML แล้วรันด้วย stub)
- viz/LetterCube Chain v2.html: เปิดในเบราว์เซอร์ ปุ่ม "รันตรวจในหน้านี้" ที่ด้านล่าง

## ศัพท์ในโปรเจกต์
capo = ขอบ perfect matching นอกวงจร (4 ขอบ, ก้อนละ 1) · pid 0–11 = ข้างใน, 12–23 = ปลายเส้น · row-mode = ทุกก้อนในแถวเดียวกันใช้ letter ชุดเดียวกัน → ข้อต่อตรงเสมอ · spare card = ใบที่ 13 ที่เหลือ ใช้เป็นตัวตรวจ

## Prompt เริ่ม session ถัดไป
"อ่าน HANDOFF.md ใน POGLS_Cube_Handoff แล้วทำข้อ 1: ผมจะส่งผล codec_test.py บนน้ำหนักจริง ช่วยตีความ (อัตราก้อนล้น, memory จริง) แล้วไปข้อ 2"

---

# ผลรอบ 2026-12-19 (ทดลอง + ปรับใช้ใน I:\DWGLS-native-fs\probes\pogls_cube)

เครื่องมือใหม่ใน `code/`:
- `adaptive_codec_probe.py` — เทียบ S0 fixed slot / S1 adaptive B / S2 variable exact บนน้ำหนักจริง
- `var_codec_verify.py` — S2 codec (variable block + offset table) ตรวจ bit-exact จริง
- `multi_tensor_summary.py` — สรุปหลาย tensor
- `key_error_probe.py` — ตัวตรวจความผิดพลาดของคีย์ (distinct / missing card / XOR letter / CRC-16)
- `seek_bench.c` — benchmark address function ใน C (4³)

## ผลวัด (น้ำหนักจริง)
1. codec เดิม (fixed 1024-bit slot) bit-exact 100% ทุกกรณี; memory 100.0–100.3% ที่ B=12, 101.3–101.8% ที่ B=11; ก้อนล้น 0.19–0.56% (B=12), 5.5–6.6% (B=11)
2. entropy ของ bf16 จริง = 10.53–10.62 / 16 bit (ที่ว่าง ~34%) และ Huffman exponent ใช้เฉลี่ย 171 bit/ก้อน (p50 169, p99 242, max 348) จากช่อง 256
3. S1 adaptive B (=11/12 ต่อก้อน): memory 93.0–93.1%, ก้อนล้นเท่าเดิม 0.2–0.6%
4. S2 variable-length exact + offset u32: memory 69.4–70.0% (ไม่มี payload) · 81.4–82.0% (+คีย์) · 93.1–93.7% (+คีย์+scratch); ตรวจ bit-exact บน q_proj จริง 3,125/3,125 ก้อน (block+offset+flag = 93.92%)
5. ต้นทุนคีย์ = 1.92 bit/ค่า, scratch = 1.875 bit/ค่า → metadata สองตัวนี้กินที่ว่างทั้งหมด (3.8 bit/ค่า)
6. ตัวตรวจคีย์ (แก้ 1 ตำแหน่ง): distinct 73.8% · missing-card (4 bit) 100% ของการ์ด · XOR letter (5 bit) 100% ของ letter · CRC-16 (16 bit) 100% ทุกกรณี รวม "สลับ 2 ใบ" ที่ตัวอื่นจับไม่ได้ (0%)
7. C 4³: row-major 0.36 ns · morton 0.78 · hilbert LUT 64 = 0.89 · hilbert formula = 28.9 · decode คีย์ + seek = 87 ns/คีย์ · L1 dependent chain 4.9 ns → ต้นทุน address น้อยกว่า I/O (µs) มาก
8. Python throughput: encode ~1.0–1.2M ค่า/s · decode ~0.3–0.5M ค่า/s
9. C decoder ของ S2 (`var_decode_bench.c`): bit-exact 7,812/7,812 ก้อน, คีย์ผ่าน 7,812/7,812, **75.0 M ค่า/s (150 MB/s output bf16)** = เร็วกว่า Python ราว 150–250 เท่า; stream+offset+flag = 94.38%
10. scratch แบบ on-demand (mask 15 bit + 8 bit เฉพาะช่องที่ใช้, `ondemand_scratch_probe.py`): bit-exact 3,125/3,125; memory +คีย์ = 83.7% ที่ occupancy 0%, 89.5% ที่ 50%, 95.4% ที่ 100% (fixed 120 bit = 93.9%) → คุ้มเมื่อใช้ scratch ต่ำกว่า ~87% ของช่อง
11. C decoder แบบ mask (`var_decode_bench.c`): bit-exact 7,812/7,812, คีย์ผ่าน 7,812/7,812, scratch เฉลี่ย 3.56/15 ช่อง, **69.8 M ค่า/s (139.5 MB/s)** และ stream+offset+flag เหลือ 86.91% (จาก 94.38% แบบ fixed)
12. GGUF: ไฟล์ GGUF ที่มีในเครื่อง (`qwen3-06b-from-pack.gguf`) เป็น Q4_K 168 / Q6_K 29 / F32 113 - ไม่มี tensor bf16/f16 เลย จึงยังทดสอบ codec บน GGUF ตรงๆ ไม่ได้ (ต้อง dequant ก่อน ซึ่งไม่ใช่หน้าที่ของ codec lossless)
13. Row-mode (คีย์ชุดเดียวต่อ R ก้อน, `row_mode_probe.py`): ตรวจ bit-exact 3,120/3,120 (390 คีย์ชุดแทน 3,125 ก้อน ที่ R=8); memory (mask scratch) = R=1 86.44% · R=2 80.44 · R=4 77.44 · R=8 75.93 · R=16 75.18 · R=64 74.62% → คีย์แบบต่อก้อนคือต้นทุนหลัก และแชร์ต่อแถวประหยัด ~10.5 จุดที่ R=8
14. Row-mode R=8 ใน C (`var_stream_gen.py` + `var_decode_bench.c`): bit-exact 7,812/7,812, key groups 977/977 ผ่าน, **76.1 M ค่า/s (152.3 MB/s)**, memory รวม offset+flag+keytable = **76.37%** (จาก 86.91% แบบคีย์ต่อก้อน)
15. I/O จริงบนไฟล์ stream 44 MB (`io_seek_gen.py` + `io_seek_bench.c`, mmap, warm): แตะ 1 ไบต์/ก้อน = seq 6.8 ns · กลุ่ม 8 ก้อนติดกัน 15.4 · hilbert8 33.9 · hilbert1 120 · สุ่มทีละก้อน **148 ns** → กลุ่มติดกันถูกกว่าสุ่ม ~10 เท่า (เป็น TLB/page ไม่ใช่แบนด์วิดท์) และ Hilbert ไม่ช่วย I/O; cold (EmptyWorkingSet) seq 36 · rand8 29.7 · hilbert1 60.7 · rand1 68.5 ns
16. หน้า→cell (`face_to_cell.py`): 54 หน้า = 27 คู่; mini pair ทั้ง 24 คู่แบ่ง mini เป็น 4+4 พอดี; ทุกเซลล์อยู่ใน 3 คู่ (แกนละ 1); Hilbert index ของหน้าเดียวกันติดกันเป็นช่วงแค่บางหน้า → ต้องใช้ตาราง mapping ตรง
17. ข้อจำกัด "ตรงติดกันไม่เกิน 7 ก้าว" (`straight_limit_probe.py`): Hilbert 3D มี run ยาวสุด 3 ก้าวทุกระดับ (4³..32³) → R=7 ไม่ตัด Hilbert เลย; ใน 4³ ตรงได้สูงสุด 3 ก้าว (4 เซลล์) และ greedy snake ได้ 60/64 ที่ R≥3 (R=1: 48, R=2: 59); ผลจริงของ R=7 คือ **ข้ามก้อนได้ไม่เกิน 2 ก้อน** (n=2 = 7 ก้าวพอดี, n≥3 ตัดที่ 8 เซลล์); ทิศ Snake/Onion/Grape ที่ r=4 ไม่ซ้อนกัน (มุมตรงข้าม) แต่ r=5 ซ้อน 24 เซลล์ และมุมติดกันซ้อนที่ r=2
18. เทียบโหมดการงอก (`growth_compare.py`): **ทุกเปลือก L1 รอบจุดกลางเป็น independent set** (เส้นเชื่อมภายในชั้น = 0 ทุกชั้น r=0..6) → Onion เป็น path ไม่ได้เชิงโครงสร้าง (onion 64/64 แต่ breaks 61); grape 2 seed breaks 60, 4 seed breaks 53; snake greedy R=7 = 47/64 breaks 0; snake+onion priority = 56/64 breaks 0; **Hilbert = 64/64 breaks 0 run สูงสุด 3** → ข้อสรุป: Snake = ตัวเรียง (order), Onion = ตัวเลือกเป้า (frontier/set) เท่านั้น, Grape = หลาย snake บน frontier เดียวกัน ไม่ใช่ path เดี่ยว
19. enter anywhere (`enter_anywhere_probe.py`): Hamiltonian path เริ่มได้จากทุกจุดที่ทดสอบ 6/6 (มุม, กลาง, ขนาด), max run 3; การสแกน 3+12: 2 แถวต่างแกนตัดกัน 1 เซลล์แค่ 25% (64/256) แต่ 3 แถวระบุ 1 เซลล์ครบ 64/64 → แกนที่ 3 เป็นตัวตรวจจริง
20. เชื่อม primitive เดิม (`fan24_tantrix_rail_probe.py`): doctrine ENTER ANYWHERE อยู่ใน `fan24_gear.h` L22-25 (log เก็บ Δ ล้วน) และวัดบน Hilbert แล้ว reader เริ่ม phase ใดก็ได้ 24/24 ได้ลำดับเดิม + offset คงที่; fan24 phase = (corner·3+axis)%24 ใช้ครบ 24/24 ตำแหน่ง ไม่มี delta=0; tantrix คู่ (entry,exit) ที่เกิดจริง 27/30 แบบ; rail ระยะเชิงมุม never ready (0 ครั้ง) arriving 10/62

## สรุปการปรับใช้
- ข้อ 1 ของ "ถัดไป" ปิดแล้ว (codec_test บนน้ำหนักจริง) และ S2 ดีกว่า S0 6.2 จุดเมื่อพกคีย์+scratch
- ข้อ 2 ทำแล้วบางส่วน: address function วัดใน C แล้ว (ตารางบน); ยังไม่ได้ผูก 54 หน้าเข้ากับ cell จริงและยังไม่ได้วัด I/O seek
- ข้อ 3 ทำแล้ว: ตัวตรวจฟรีจับ error เดี่ยวได้ 100% แต่ต้อง CRC-16 เพื่อจับ permutation
- ยังเปิด: codec บน GGUF (ตอนนี้ safetensors), SQNR/perplexity, decode ด้วยภาษา C

