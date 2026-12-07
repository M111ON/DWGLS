# FPGA Neural Network × DWGLS — ศึกษาเปรียบเทียบและแนวทางเสริม

**วันที่:** 2026-11-26  
**ผู้ทำ:** OpenCode agent  
**สถานะ:** วิจัย/เปรียบเทียบ (ยังไม่ implement)  
**แหล่งข้อมูล:** สรุปคลิป "how you put a neural network on an fpga" (Founders, Inc. / Common Knowledge) ที่ผู้ใช้ให้มา + ความรู้ทั่วไปด้าน FPGA/HLS/คอมไพเลอร์ (ไม่ได้ดึง transcript; web search ใช้ไม่ได้ใน session นี้)

---

## 0. ขอบเขตและข้อจำกัด

- สิ่งที่ "จากคลิป" = มาจากหัวข้อบทและคำอธิบายที่ผู้ใช้สรุป
- สิ่งที่ "ขยายความ" = ความรู้ทั่วไปด้าน FPGA, HLS, IR, cost model, verification ที่เติมเพื่อให้ต่อยอดได้ **ไม่ใช่** สิ่งที่คลิปยืนยัน
- ถ้าต้องการตรงกับคำพูดทุกจุด ต้องมี transcript
- โปรเจกต์ DWGLS ถูกอ่านจาก repo จริง (`core/`, `tools/tesspack_server.c`, `tests/`, `docs/STATUS-REPORT-2026-11-22.md`) ไม่ได้อาศัยการเดา

---

## 1. สรุปคลิป (จากหัวข้อบท)

- **เป้าหมาย:** คอมไพเลอร์ที่รับโมเดล PyTorch แล้วแปลงเป็น Verilog สำหรับรันบน FPGA
- **ปัญหา:** การนำโมเดลลง FPGA ด้วยมือใช้เวลาเป็นสัปดาห์ถึงเดือน
- **แนวคิดหลัก:** ลดระดับ (lower) โมเดลทีละชั้นจากซอฟต์แวร์ลงฮาร์ดแวร์ และเติมรายละเอียดฮาร์ดแวร์ระหว่างทาง
- **ลำดับในคลิป:** FPGA คืออะไร → ทำไมแปลโมเดลนาน → เลเยอร์กลายเป็นวงจร → matmul เป็น nested loops → threads/ความเร็ว/พื้นที่ → ปัญหา optimization ก้อนใหญ่ → คอมไพเลอร์ทีละระดับ → ลำดับ pass สำคัญ → เติมรายละเอียดฮาร์ดแวร์ → สรุป "It's all just math"
- **ประเด็นเด่น:** double transpose ที่หักล้างกันได้ถ้า optimize ตอนยังเห็นโครงสร้าง; ถ้าลดระดับก่อนจะมองไม่เห็นอีก
- **ทรัพยากร:** LUT, DSP, BRAM, routing มีจำกัด; ดีไซน์ที่เร็วที่สุดไม่จำเป็นต้องใส่ชิปได้

---

## 2. แนวคิด FPGA Compiler (ขยายความ)

### 2.1 ระดับ IR (multi-level lowering)

```
PyTorch graph
  → high-level tensor IR (constant folding, transpose cancellation)
  → loop IR (tiling, unrolling, pipelining)
  → hardware IR (memory banking, buffers, handshake)
  → Verilog
```

### 2.2 Cost model

- ประมาณ LUT, DSP, BRAM, latency, throughput, power, clock frequency
- ค้นหา design space ให้ latency ต่ำสุดภายใต้ข้อจำกัดของชิป (ILP/heuristic)

### 2.3 Verification

- Verilator หรือ cocotb เทียบกับ PyTorch
- synthesis (เช่น Vivado) แล้ววัด latency, throughput, พลังงาน, clock frequency

### 2.4 ประเด็นที่ DWGLS สนใจเป็นพิเศษ

- **Transpose pair / collision-free routing:** คลิปพูดถึง double transpose ที่หักล้างกันได้ ถ้า optimize ก่อนลดระดับ
- **Memory banking:** แบ่งหน่วยความจำเป็น bank เพื่อหลีกเลี่ยง conflict
- **Pipelining:** แบ่งงานเป็น stage ตาม latency
- **Tiling/unrolling:** เลือกขนาด tile ตามทรัพยากร

---

## 3. แมปเข้า DWGLS (ตาราง)

| แนวคิดจากคลิป/FPGA | DWGLS ที่มีอยู่แล้ว | ความสัมพันธ์ |
|---|---|---|
| PyTorch graph → IR | `core/tess_resolver.h`, `core/tess_jump.h` | ฟิลด์ DWGLS เป็น IR ระดับ address ไม่ใช่ tensor graph |
| Constant folding / transpose cancellation | `chain_compile()` (compiled affine-modular hops) | ถ้า moduli nested จะ collapse เป็น multiplier+offset; ถ้าไม่ nested จะ refuse (`COMPILE_NOT_NESTED`) |
| Memory banking | Capo (แต่ละ capo = mmap view แยก) | แต่ละ capo เป็น bank ธรรมชาติ; stride-37 bijection ทำให้ไม่ชน (coprime with 20736) |
| Tiling | `TESS_TOTAL_SLOTS = 20736` (144²) | tile ขนาดคงที่; capo count ปรับได้ตามโมเดล |
| Pipelining | Quadtree cascade (leaf → L16 → L4 → root) | cascade เป็น stage ธรรมชาติ (rewind = ย้อนกลับ) |
| Handshake/backpressure | Jet (discrete leads, continuous chases) | snap to 144×144; discrete ตัดสินก่อน continuous |
| Zero-copy data movement | `tess_pack_get_capo_mmap` + `TessCubeView` | pointer arithmetic ไม่มี memcpy จาก source |
| Verification vs reference | `test_cube_wire` (GGUF byte-identical) | oracle = GGUF bytes; memcmp ทุก byte |
| Cost model | ❌ ยังไม่มี | ต้องเพิ่ม LUT/DSP/BRAM/latency estimate |
| Verilog generation | ❌ ยังไม่มี | DWGLS เป็น C/field ไม่ใช่ HDL |
| Design space search | ❌ ยังไม่มี | ต้องเพิ่ม heuristic/ILP สำหรับ capo size, stride, cascade depth |

**สรุป:** DWGLS มี "address IR" ที่แข็งแรงกว่า (bijective, compiled, value-blind) แต่ยังไม่มี "hardware IR" และ cost model ที่คลิปเสนอ

---

## 4. สิ่งที่ DWGLS มี "โหดกว่า" (จาก repo จริง)

1. **Value-blindness (#7171):** light-index เก็บแค่ coordinates + hashes + counters, ไม่เคยอ่าน payload; fault path memcpy span โดยไม่ตีความ bytes; Wang colors derive จาก (node, layer, slide) ไม่ใช่ values
2. **MAP not COMPRESS (#6192, #8350):** coordinates = addresses ไม่มี hash lookup; transforms อนุรักษ์ bits (bijection/CRT); stored size = H(q) + log2(s); ratio ≥ 1.0 → pass-through
3. **Compiled transforms (#7068-7070):** multi-hop reshape/jump chain ลดเป็น multiplier+offset ต่อ tensor; runtime ไม่ replay move log; reversibility อยู่ใน rule ไม่ใช่ fingerprint
4. **Climate/capo shift (#7808):** เปลี่ยน capo ไม่ต้อง move payload; pattern ทั้งหมดเลื่อนตาม capo
5. **Tombstone/totem (#7502, #7799):** บันทึก path ที่เดิน ไม่ใช่ "ข้อมูลถูกลบ"; replay ได้
6. **Multi-dimensional transfer (#7159):** tensor อ่านโดยเดิน field ข้ามมิติ (affine-modular bijective transfer) ไม่ใช่ reorder flat file

**ข้อได้เปรียบหลัก:** คลิปลดระดับ tensor graph → Verilog; DWGLS มี field/address layer ที่ทำให้ "transpose" เป็นการคำนวณ address ไม่ใช่การย้ายข้อมูล → hardware สามารถใช้ address generation unit (AGU) แทน data mover

---

## 5. สิ่งที่ควรมายืม (actionable, ยังไม่ implement)

### 5.1 ยืมได้ทันที (low risk)

1. **Transpose cancellation pass** — ถ้ามี transform T ตามด้วย T⁻¹ ให้หักล้างก่อนลดระดับ (DWGLS มี inverse pair อยู่แล้ว; ต้องเพิ่ม pass ใน chain_compile)
2. **Constant folding สำหรับ address constants** — capo_id, cell_size, stride เป็น constant; precompute เป็น AGU constants
3. **Verification oracle pattern** — คลิปใช้ Verilator/cocotb vs PyTorch; DWGLS ใช้ GGUF byte-identical (test_cube_wire) — ขยายเป็น per-tensor oracle ใน CI

### 5.2 ยืมได้ปานกลาง (ต้องออกแบบ)

4. **Cost model สำหรับ hardware** — ประมาณ BRAM (capo size × cell_size × n_capos), LUT (resolver logic), DSP (stride multiply), latency (cascade depth)
5. **Tiling parameterization** — ปัจจุบัน TESS_TOTAL_SLOTS = 20736 คงที่; ควร parameterize ตาม BRAM size ของ FPGA target
6. **Pipelining ตาม cascade** — leaf/L16/L4/root เป็น stage; เพิ่ม register between stages
7. **Memory banking strategy** — capo = bank; ใช้ stride-37 เป็น bank selector (coprime รับประกันไม่ชน)

### 5.3 ยืมไม่ได้/ไม่จำเป็น

8. **Verilog generation** — DWGLS เป็น C/field; ถ้าต้องการ HDL ต้องมี backend แยก (ไม่ใช่ core)
9. **PyTorch graph lowering** — DWGLS ไม่ได้รับ PyTorch graph; รับ bytes (GGUF) ผ่าน adapter
10. **Design space search (ILP)** — มีประโยชน์แต่ต้องมี cost model ก่อน

---

## 6. Self-Eval / Oracle Plan (ให้ระบบ fail แบบตั้ง ไม่รับคำตอบที่คาดเดา)

### 6.1 หลักการ

- **Oracle = reference implementation ที่ independent** (GGUF bytes, PyTorch output, หรือ brute-force bijection)
- **Fail = loud** (exit code 1, ไม่ใช่ silent empty)
- **ห้ามรับ guessed answer** — ถ้าไม่มี oracle ให้ fail ไม่ใช่ guess

### 6.2 Oracle checks ที่ควรมี

| # | Check | Oracle | Fail condition |
|---|---|---|---|
| 1 | Stride-37 bijection | brute force (slot→cell→slot) | ถ้ามี slot ที่ s2 != s |
| 2 | Wire proof | GGUF bytes | ถ้า resolved[i] != gguf[i] แม้ byte เดียว |
| 3 | Chain compile | nested modulus test | ถ้า hop moduli ไม่ nested → refuse (COMPILE_NOT_NESTED) |
| 4 | Sidecar freshness | state.n_prev + state.last_sid | ถ้า prefix ไม่ตรง → refuse sidecar |
| 5 | ANN query self | exclude query row from oracle + candidate | ถ้า query row โผล่ในผลลัพธ์ → fail |
| 6 | Tombstone/totem | path replay | ถ้า replay ไม่ตรงกับ walk log → fail |
| 7 | Value-blindness | static check (grep payload access) | ถ้า code อ่าน payload bytes ใน light-index → fail |

### 6.3 Deliberate fail tests (ทำให้ระบบ fail แบบตั้ง)

1. **Non-nested modulus** — ใส่ hop ที่ modulus ไม่ nested → chain_compile ต้อง refuse (ไม่ emit descriptor)
2. **Stale sidecar** — เปลี่ยน index version แต่ใช้ sidecar เก่า → loader ต้อง refuse
3. **Tampered tensor** — เปลี่ยน byte ใน .tesspack → wire proof ต้อง detect
4. **Query self-match** — ใส่ query row ใน candidate set → bench ต้อง flag
5. **Non-coprime stride** — ใช้ stride ที่ gcd(stride, 20736) != 1 → bijection test ต้อง fail
6. **Value access in light-index** — เพิ่ม payload read ใน light-index → static check fail

### 6.4 Metrics ที่ใช้ (ไม่ใช้ recall% สำหรับ field layer)

- Topology roundtrip (slot→cell→slot identity)
- Unique span resolution (ไม่มี collision)
- Wire proof (byte-identical)
- Latency (q/s, us/q)
- RSS (MB)
- Chain compile (nested modulus pass/fail)

---

## 7. Implementation Roadmap (ยังไม่ลงมือ)

### Phase 1: Cost model (DWGLS hardware IR)
- เพิ่ม `core/tess_hw_cost.h` ประมาณ BRAM/LUT/DSP/latency สำหรับ capo configuration
- Input: capo_count, cell_size, cascade_depth, stride
- Output: estimated BRAM (bytes), LUT count, latency (cycles)

### Phase 2: Parameterization
- ทำ TESS_TOTAL_SLOTS configurable (ปัจจุบัน 20736 คงที่)
- เพิ่ม FPGA target profiles (BRAM size, DSP count, LUT count)
- Design space search: เลือก capo size ให้ latency ต่ำสุดภายใต้ BRAM limit

### Phase 3: Transpose cancellation pass
- เพิ่ม pass ใน chain_compile: ถ้า T ตามด้วย T⁻¹ → หักล้าง
- ใช้ modular inverse ที่มีอยู่ (16813 สำหรับ stride-37)

### Phase 4: Verification oracle (CI)
- เพิ่ม test harness ที่รัน wire proof ทุก tensor ไม่ใช่แค่ 2 ตัว
- เพิ่ม deliberate fail tests (6 ตัวใน §6.3)
- เพิ่ม static check สำหรับ value-blindness

### Phase 5: FPGA backend (แยก, ไม่ใช่ core)
- ถ้าต้องการ Verilog: สร้าง backend ที่อ่าน field IR แล้ว emit HDL
- ใช้ Verilator/cocotb สำหรับ verification
- วัด synthesis results (Vivado)

---

## 8. ความเสี่ยง/ข้อควรระวัง

1. **อย่าทำให้ field layer กลายเป็น hardware-specific** — MAP not COMPRESS ต้องคงอยู่; hardware เป็น adapter ไม่ใช่ identity
2. **อย่าใช้ recall% สำหรับ field layer** — ใช้ topology roundtrip + unique span resolution
3. **อย่าแตะ ANN จนกว่า owner อนุมัติ** — "Ann ยังไม่ต้องไปยุ่ง"
4. **อย่าแตะ LFM จนกว่า owner อนุมัติ** — "lfm ไว้หลังสุด"
5. **Cost model ต้องเป็น estimate ไม่ใช่ exact** — FPGA synthesis ผลลัพธ์จริงอาจต่าง
6. **Transpose cancellation ต้องพิสูจน์ bitwise** — ไม่ใช่แค่ "น่าจะหักล้างได้"

---

## 9. สรุปสั้น (สำหรับตัดสินใจ)

- คลิปเสนอ compiler pipeline: PyTorch → IR → loop → hardware → Verilog พร้อม cost model และ verification
- DWGLS มี address/field layer ที่แข็งแรงกว่า (bijective, compiled, value-blind, zero-copy) แต่ยังไม่มี hardware IR และ cost model
- สิ่งที่ควรมายืม: transpose cancellation pass, cost model, tiling parameterization, verification oracle
- สิ่งที่ไม่ควรมายืม: Verilog generation (แยก backend), PyTorch graph lowering (DWGLS รับ bytes ไม่ใช่ graph)
- Self-eval: ใช้ GGUF bytes เป็น oracle, fail loud, ไม่รับ guessed answer, เพิ่ม deliberate fail tests

**ขั้นตอนถัดไป:** รอ owner อนุมัติ Phase 1 (cost model) หรือเลือก item จากรายการ pending
