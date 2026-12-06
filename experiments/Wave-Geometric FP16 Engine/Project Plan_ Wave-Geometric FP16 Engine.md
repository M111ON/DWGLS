# **Project Plan: Wave-Geometric FP16 Engine**

**Version:** 2.1 — Experimental Blueprint  
**แนวคิดหลัก:** Reversible Optical-Geometric Representation

## **1\. เป้าหมายของโครงการ**

สร้าง Engine ที่รับข้อมูล FP16 ขนาด 16 บิต แล้วแยกข้อมูลออกเป็นส่วนย่อย นำความสัมพันธ์ระหว่างส่วนข้อมูลไปสร้างเป็นโครงสร้างเรขาคณิต โดยใช้หลักการของแสง เลนส์ วงกลม และ Conic Sections เพื่อสร้าง Circle และ Waveform ที่สามารถย้อนกลับมาประกอบเป็น FP16 ต้นฉบับได้อย่างถูกต้อง

เป้าหมายสำคัญไม่ใช่เพียงสร้างรูปทรงที่แทนค่าได้ แต่ต้องพิสูจน์ว่า Representation ที่สร้างขึ้นสามารถรักษาข้อมูลต้นฉบับได้ครบถ้วน

**คุณสมบัติที่ต้องการ**

1. Lossless: คืนค่า Bit Pattern เดิมได้ครบทุกบิต  
2. Deterministic: อินพุตเดียวกันต้องสร้าง Geometry และ Waveform แบบเดิมเสมอ  
3. Reversible: มีเส้นทาง Forward และ Inverse ที่ตรวจสอบได้  
4. Collision-free: ข้อมูลต้นฉบับต่างกันต้องไม่ถูกแทนด้วย Representation เดียวกัน  
5. Measurable: วัดต้นทุนการสร้าง การจัดเก็บ การค้นหา และการย้อนกลับได้จริง

## **2\. ขอบเขตข้อมูลเริ่มต้น**

กำหนดพื้นที่รหัส FP16 ทั้งหมดเป็น

`FP16_SPACE = 65,536 = 2^16`

หนึ่งรหัสมีขนาด 16 บิต แบ่งข้อมูลเบื้องต้นเป็น 4 ชุด ชุดละ 4 บิต (Nibble)

```
#define FP16_BITS       16
#define FP16_SPACE      65536
#define NIBBLE_BITS     4
#define NIBBLE_COUNT    4
#define NIBBLE_VALUES   16
```

โครงสร้างข้อมูลเบื้องต้น:

```
FP16
  ├── N0 (4 bit)
  ├── N1 (4 bit)
  ├── N2 (4 bit)
  └── N3 (4 bit)
```

การแบ่ง 4×4 บิตเป็นเพียงการจัดระเบียบข้อมูลให้เป็นหน่วยที่ทดลองได้ ไม่ถือว่าเป็นการบีบอัดโดยตัวมันเอง

ต้องรักษาความแตกต่างของ Raw Bit Pattern ด้วย รวมถึง Signed Zero, Infinity และ NaN payload หากขอบเขตการทดสอบครอบคลุมรหัส FP16 ทั้งหมด

## **3\. หลักการ HI / LO และ Ordered Relation**

ระบบต้องรักษาความสัมพันธ์เชิงลำดับระหว่างข้อมูล ไม่ใช่พิจารณาเฉพาะขนาดของตัวเลข

กำหนดกฎทดลองเบื้องต้น:

```
HI > LO  → Positive
LO > HI  → Negative
HI = LO  → Zero
```

ตัวอย่างกฎที่เคยใช้ประกอบแนวคิด:

```
8 × 3 = +24
3 × 8 = -24
5 × 5 = 0
```

นี่เป็น Custom Ordered Operation ไม่ใช่การคูณตามคณิตศาสตร์ทั่วไป

**ข้อกำหนดสำคัญ:** ลำดับของข้อมูลต้องไม่สูญหายระหว่างการแปลง เพราะคู่ข้อมูลที่สลับตำแหน่งกันต้องสามารถสร้างผลลัพธ์คนละเส้นทางได้

ยังต้องพิสูจน์ว่าการจัดกลุ่ม HI/LO และกฎการประกอบสามารถแทนรหัสต้นฉบับได้ครบทุกกรณี โดยไม่มีคู่ข้อมูลชนกัน

## **4\. Optical Geometry และ Lens Architecture**

เลนส์เป็นองค์ประกอบที่อยู่ตรงความสัมพันธ์ระหว่าง HI และ LO ไม่ใช่เพียงนำมาใช้ตกแต่งหรือแปลง Waveform หลังจากสร้างเสร็จแล้ว

แนวคิดคือให้ความสัมพันธ์ของข้อมูลกำหนดทิศทางและลักษณะของการเปลี่ยนผ่านทางเรขาคณิต

องค์ประกอบที่ต้องศึกษา:

```
Input Relation
      │
      ▼
 HI  (Lens)  LO
      │
      ▼
 Optical Geometry
      │
      ├── Circle
      ├── Ellipse
      ├── Parabola
      └── Hyperbola
```

ยังไม่กำหนดตายตัวว่า Conic ชนิดใดต้องแทน Positive หรือ Negative เพราะลำดับการจับคู่ยังเป็นสมมติฐานที่ต้องทดลอง

สิ่งที่ต้องพิสูจน์คือแต่ละความสัมพันธ์สามารถสร้างเส้นทางที่แตกต่างกัน และสามารถย้อนกลับไปหาข้อมูลต้นทางได้โดยไม่มีความกำกวม

## **5\. Geometry Structure**

ทิศทางโครงสร้างที่กำหนดไว้เป็น Hybrid Geometry ประกอบด้วย 3 กลไก

**A. Nested Rings**

ใช้วงแหวนหลายชั้นเป็นโครงสร้างหลัก แต่ละวงอาจมีจำนวนรอบการหมุนต่างกัน ไม่จำเป็นต้องหมุนครบหนึ่งรอบเท่ากันทั้งหมด

**B. Recursive Subdivision**

แบ่งพื้นที่ภายในวงหรือโครงสร้างเรขาคณิตออกเป็นส่วนย่อยแบบลำดับชั้น เพื่อสร้างตำแหน่งที่ละเอียดขึ้น

**C. Ordered Rotation**

ใช้ทิศทางและลำดับการหมุนเป็นส่วนหนึ่งของ Address โดยต้องแยกการหมุนที่มีทิศทางตรงข้ามกันออกจากกัน

ภาพรวม:

```
Geometry Root
   │
   ├── Ring Layer 0
   │      ├── Subdivision
   │      └── Rotation
   │
   ├── Ring Layer 1
   │      ├── Subdivision
   │      └── Rotation
   │
   └── Ring Layer N
          ├── Subdivision
          └── Rotation
```

เป้าหมายคือสร้าง Deterministic Integer Addressing ไม่ใช้การสุ่มหรือค่าที่ต้องอาศัยการประมาณจากการวาดภาพ

## **6\. Constructive Waveform**

Waveform ในระบบนี้ต้องเป็นผลที่ถูกสร้างขึ้นโดย Geometry โดยตรง ไม่ใช่ข้อมูลสัญญาณที่นำไปผ่าน Feature Extraction หรือระบบประมวลผลอื่นแล้วค่อยนำกลับมาใช้แทนค่า

แนวคิด:

```
HI / LO
   │
   ▼
Lens + Conic Geometry
   │
   ▼
Geometric Construction
   │
   ├── Circle Representation
   └── Waveform Representation
```

ต้องแยก 2 สิ่งออกจากกัน:

1. **Geometric Waveform:** เส้นโค้งที่นิยามโดยกฎการสร้างทางเรขาคณิต  
2. **Rendered Waveform:** ภาพที่ได้จากการวาดหรือแสดงผลเส้นโค้ง

ตัวระบบต้องอาศัยโครงสร้างที่ย้อนกลับได้ ไม่ใช่อาศัยความละเอียดของภาพที่แสดงผล

การสร้าง Waveform โดยตรงช่วยควบคุมกระบวนการได้ แต่ยังต้องพิสูจน์ว่าพารามิเตอร์ ลำดับการสร้าง และความละเอียดของข้อมูลเพียงพอที่จะรักษาเอกลักษณ์ของอินพุตทุกชุด

## **7\. Engine Architecture**

แยกระบบเป็น Modular Components เพื่อให้แต่ละส่วนทดสอบและเปลี่ยนแปลงได้โดยไม่กระทบส่วนอื่น

```
                 FP16 INPUT
                     │
                     ▼
              [01] Bit Decoder
                     │
                     ▼
              [02] Data Splitter
                     │
                     ▼
              [03] HI / LO Relation
                     │
                     ▼
              [04] Optical Lens
                     │
                     ▼
              [05] Geometry Engine
                     │
                     ▼
              [06] Wave Generator
                     │
                     ▼
              [07] Representation
                     │
                     ▼
              [08] Inverse Engine
                     │
                     ▼
                FP16 OUTPUT
                     │
                     ▼
              [09] Bit Validator
```

หน้าที่ของแต่ละ Module:

| Module | หน้าที่ |
| ----- | ----- |
| Bit Decoder | อ่าน Raw FP16 Bit Pattern |
| Data Splitter | แบ่งข้อมูลเป็น Nibble |
| HI/LO Relation | คำนวณความสัมพันธ์แบบมีลำดับ |
| Optical Lens | ควบคุมการเปลี่ยนผ่านของความสัมพันธ์ |
| Geometry Engine | สร้างวงและโครงสร้าง Conic |
| Wave Generator | สร้าง Waveform จาก Geometry |
| Representation | จัดเก็บโครงสร้างที่สร้างขึ้น |
| Inverse Engine | ย้อนกลับไปประกอบข้อมูล |
| Bit Validator | ตรวจสอบ Bit Pattern ต้นฉบับ |

## **8\. แผนการทดลอง**

### **E1 — Raw FP16 Round-Trip**

**วัตถุประสงค์:** ตรวจสอบระบบอ่านและประกอบข้อมูลพื้นฐาน

วิธีทดลอง:

1. สร้าง Raw Bit Pattern ครบ 65,536 รูปแบบ  
2. แยกเป็น 4 Nibble  
3. ประกอบกลับ  
4. เปรียบเทียบกับข้อมูลต้นฉบับแบบ Bit-by-Bit

เกณฑ์ผ่าน:

* 65,536 / 65,536 ผ่าน  
* ไม่มี Bit สูญหาย  
* ไม่มีการเปลี่ยน Signed Zero หรือ NaN payload

### **E2 — Ordered Relation Test**

**วัตถุประสงค์:** ตรวจสอบว่าระบบรักษาความแตกต่างระหว่าง HI\>LO, LO\>HI และ HI=LO ได้จริง

วิธีทดลอง:

1. สร้างคู่ข้อมูลทุกค่าที่เป็นไปได้  
2. ทดลองสลับตำแหน่ง HI/LO  
3. ตรวจสอบผลลัพธ์และ Address  
4. ตรวจสอบกรณีค่าเท่ากัน

ตัวชี้วัด:

* จำนวนคู่ที่สร้างผลลัพธ์แตกต่างได้ถูกต้อง  
* จำนวน Collision  
* ความถูกต้องของการย้อนกลับ

### **E3 — Geometry Coverage Test**

**วัตถุประสงค์:** ตรวจสอบความสามารถในการแทนข้อมูลด้วย Geometry

วิธีทดลอง:

1. ทดลอง Circle, Ellipse, Parabola และ Hyperbola  
2. ทดลองจุดตัดและทิศทางของแกน  
3. ทดลอง Nested Rings  
4. ทดลอง Recursive Subdivision  
5. ทดลอง Ordered Rotation  
6. ตรวจสอบว่าทุก Input มี Geometry Address ที่ไม่ซ้ำกันหรือไม่

ตัวชี้วัด:

* Coverage  
* Collision Rate  
* Unique Address Count  
* จำนวน Geometry ที่ต้องใช้  
* ความซับซ้อนของการสร้าง Address

### **E4 — Waveform Generation Test**

**วัตถุประสงค์:** ตรวจสอบว่า Waveform สามารถรักษาข้อมูลต้นทางได้หรือไม่

วิธีทดลอง:

1. สร้าง Waveform จาก Geometry โดยตรง  
2. เก็บ Representation ตามกฎที่กำหนด  
3. สร้าง Inverse Mapping  
4. ทดลองย้อนกลับทุก Input  
5. เปรียบเทียบ Bit Pattern ต้นฉบับ

ตัวชี้วัด:

* Waveform Coverage  
* Waveform Collision  
* Inverse Success Rate  
* ความแม่นยำระดับ Bit  
* เวลา Generate และ Reconstruct

### **E5 — Dual A/B Engine Test**

**วัตถุประสงค์:** เปรียบเทียบวิธีแทนข้อมูลสองแนวทาง

**Engine A: Wave Mapping**

ใช้ Geometry และ Waveform เป็นเส้นทางหลักในการแทนข้อมูล

**Engine B: Direct Lookup**

ใช้ตาราง Address หรือ Mapping โดยตรงเป็นตัวอ้างอิง

ทั้งสองระบบต้องรับ Input ชุดเดียวกันและผ่านการทดสอบย้อนกลับแบบเดียวกัน

เปรียบเทียบ:

* Exactness  
* Representation Size  
* Encoding Latency  
* Decoding Latency  
* Memory Usage  
* Collision Count

Direct Lookup ทำหน้าที่เป็น Baseline สำหรับวัดต้นทุนและความซับซ้อน ไม่ใช่ข้อสรุปว่าเป็นสถาปัตยกรรมปลายทาง

### **E6 — Real Data / Compression Benchmark**

**วัตถุประสงค์:** ตรวจสอบว่าระบบมีประโยชน์นอกเหนือจากการแทนรหัสได้หรือไม่

ทดสอบกับข้อมูล FP16 จริง เช่น Weight Tensor

ต้องนับขนาดทั้งหมด ได้แก่:

```
Total Storage
  = Geometry
  + Waveform Parameters
  + Seed
  + Dictionary
  + Index
  + Metadata
  + Residual
```

ห้ามนับเฉพาะ Geometry หรือ Waveform แล้วละเว้นข้อมูลที่ต้องใช้ในการย้อนกลับ

ตัวชี้วัด:

* Original Size  
* Encoded Size  
* Compression Ratio  
* Encoding Throughput  
* Decoding Throughput  
* Random Access Latency  
* Memory Overhead

## **9\. วิธีวัดผลและเกณฑ์ตัดสิน**

| Metric | วิธีวัด | เป้าหมาย |
| ----- | ----- | ----- |
| Bit Exactness | เปรียบเทียบ Raw Bits | 100% |
| Determinism | รันซ้ำด้วย Input เดิม | ผลเหมือนเดิม |
| Collision | นับ Representation ซ้ำ | 0 |
| Coverage | จำนวน Input ที่แทนได้ | 65,536 |
| Inverse Success | จำนวนที่ประกอบกลับได้ | 100% |
| Encoding Latency | จับเวลา Forward | บันทึกจริง |
| Decoding Latency | จับเวลา Inverse | บันทึกจริง |
| Storage Cost | นับทุกองค์ประกอบ | บันทึกจริง |
| Memory Usage | วัด Peak Memory | บันทึกจริง |

การทดสอบต้องแยก Correctness ออกจาก Performance เพราะระบบที่เร็วแต่คืนค่าผิดแม้เพียงหนึ่ง Bit ยังไม่ผ่านข้อกำหนดหลักของโครงการ

## **10\. ลำดับการพัฒนา**

**Phase 1 — Data Foundation**

* สร้าง Raw FP16 Decoder  
* สร้าง 4×4-bit Splitter  
* ทดสอบ Round-Trip ครบ 65,536 รูปแบบ

**Phase 2 — Ordered Mapping**

* กำหนด HI/LO Relation  
* สร้าง Mapping ที่รักษาลำดับ  
* ตรวจสอบ Collision และ Inverse

**Phase 3 — Optical Geometry**

* สร้าง Lens Relation  
* ทดลอง Conic Families  
* พัฒนา Nested Rings และ Recursive Subdivision  
* สร้าง Deterministic Integer Address

**Phase 4 — Waveform Construction**

* สร้าง Waveform จาก Geometry  
* กำหนด Representation  
* สร้าง Inverse Mapping  
* ทดสอบ Exact Reconstruction

**Phase 5 — Engine Integration**

* เชื่อมทุก Module  
* ทดสอบ Dual A/B  
* ทดสอบข้อมูลครบทั้ง 65,536 รูปแบบ

**Phase 6 — Performance & Storage**

* วัด Encoding/Decoding  
* วัด Memory และ Storage  
* ทดลองกับ FP16 Tensor จริง  
* ประเมิน Compression Ratio จากขนาดรวมทั้งหมด

## **11\. Configuration หลัก**

ค่าที่มีโอกาสต้องปรับระหว่างการทดลองควรประกาศไว้ส่วนกลาง ไม่กระจายอยู่ในโค้ด

```
typedef struct {
    uint32_t fp16_space;
    uint32_t fp16_bits;

    uint32_t nibble_count;
    uint32_t nibble_bits;

    uint32_t ring_layers;
    uint32_t subdivision_depth;

    uint32_t rotation_mode;
    uint32_t conic_mode;
    uint32_t lens_mode;

    uint32_t waveform_mode;
    uint32_t mapping_mode;

    uint32_t enable_exact_check;
    uint32_t enable_collision_check;
} WGFP16_Config;
```

ค่าที่เป็นสมมติฐานต้องเปลี่ยนผ่าน Configuration ได้ เพื่อให้เปรียบเทียบผลการทดลองแต่ละแบบได้โดยไม่ต้องแก้โครงสร้าง Engine ใหม่

## **12\. หลักการตัดสินความสำเร็จ**

โครงการจะไม่ถือว่าประสบความสำเร็จเพียงเพราะสร้างวงหรือ Waveform ได้สวยงาม หรือสามารถแทนข้อมูลบางส่วนได้

ลำดับการพิสูจน์ต้องเป็น:

1. แทนข้อมูลได้ครบ  
2. ไม่มี Collision  
3. ย้อนกลับได้ครบทุก Bit  
4. ทำงานแบบ Deterministic  
5. มีต้นทุนในการสร้างและย้อนกลับที่วัดได้  
6. มีประสิทธิภาพด้านพื้นที่หรือเวลาเหนือ Baseline ที่เหมาะสม

**ข้อสรุปของโครงการ**

Wave-Geometric FP16 Engine มีเป้าหมายสร้าง Representation ที่ใช้ความสัมพันธ์เชิงลำดับของข้อมูลเป็นตัวกำหนด Optical Geometry และให้ Geometry เป็นผู้สร้าง Circle และ Waveform โดยตรง จากนั้นใช้โครงสร้างเดียวกันย้อนกลับไปสร้าง FP16 ต้นฉบับ

หัวใจของการทดลองคือพิสูจน์ว่า Geometry ไม่ได้เป็นเพียงภาพประกอบของข้อมูล แต่สามารถทำหน้าที่เป็นโครงสร้าง Addressing และ Representation ที่มีความเป็นเอกลักษณ์และย้อนกลับได้จริง

**จุดที่ผมอยากล็อกไว้ก่อนเริ่มลงมือเขียน Engine:** มี 3 เรื่องที่ยังเป็นสมมติฐาน ไม่ควรรีบถือว่าเป็นข้อสรุป ได้แก่ การจับคู่ HI/LO กับ Conic แต่ละชนิด, วิธีให้ Nested Rings และ Rotation สร้าง Address ที่ไม่ชนกัน และรูปแบบ Waveform ที่ใช้ย้อนกลับได้แบบ exact ทั้งสามเรื่องนี้จะเป็นแกนของการทดลอง E2–E4

ผมแนะนำให้เริ่มจาก E1 และ E2 ก่อน เพราะถ้าฐานข้อมูลกับ Ordered Relation ยังไม่ผ่าน การทดลอง Geometry ต่อไปจะยังแยกไม่ได้ว่าความผิดพลาดเกิดจากการแบ่งข้อมูลหรือจากตัวเรขาคณิตเองครับ

