# SHORTREF — แผนออกแบบและพัฒนาชั้นอ้างอิงข้อมูลเดิมด้วย reference สั้น + box_id

> **Status:** DRAFT v0.3 — 2027-01-01 · รอ owner review/approval · ยังไม่ใช่คำสั่ง implement
>
> **การเปลี่ยนแปลง v0.3:** บันทึก owner decisions — D4 = job dispatcher (CPU/GPU/RAM-disk), D7 = setting/timeline เป็น artifact ใหม่ของ carving engine, D8 = ขนาด representation ต้องไม่เกิน 1.20× ต้นฉบับและ decode ได้โดยไม่ต้องมีต้นฉบับ; เพิ่มหัวข้อวิจัยรูปทรงอิสระแทนวงกลม
>
> **เอกสารคู่กัน:** [SHORTREF-WORK-PACKAGES-2027-01-01.md](SHORTREF-WORK-PACKAGES-2027-01-01.md)
>
> **ชื่อทำงาน:** `short_ref`, `box_id`, `descriptor`, `registry`, `resolver` เป็นชื่อสำหรับคุยกันในเอกสารนี้ ยังไม่ใช่ชื่อ API/type ที่ freeze — ให้ WP0/WP1 เปลี่ยนได้ผ่าน ADR

---

## 0. สรุปหนึ่งหน้า

**เป้าหมาย:** ข้อมูลจริงถูกสร้างและเก็บไว้แล้ว (artifact / tensor / weight / image) ระบบนี้ทำหน้าที่ **ติดพิกัด/ทำดัชนีให้ข้อมูลที่มีอยู่ แล้วให้ผู้เรียกใช้ได้ข้อมูลนั้นคืนมาด้วย reference ที่สั้นกว่า** โดยไม่มีการสร้างข้อมูลใหม่

**สองชั้นที่ต้องแยกใน v0.2:**

- **Track R — Reference / handoff:** CPU ส่ง `(short_ref, box_id[])`; GPU resolve แล้วไปหยิบข้อมูลเดิม โดยไม่มี payload bytes อยู่ในข้อความควบคุม
- **Track E — Engine setting / codec:** engine วิเคราะห์ weights ที่มีอยู่แล้วด้วย LCC registration + epicycle two-pass carving ออกมาเป็น `setting` (จำนวน recursive ring, peak flags, attenuation rate) และถ้าจำเป็นก็มี `timeline` ของพิกัดเฟือง; จากนั้นใช้ `setting + timeline` **decode/redraw** representation เดิมกลับเป็น weights

> `setting` ในเอกสารนี้คือ **ผลลัพธ์จากการวิเคราะห์ของ engine/codec** ไม่ใช่ prompt หรือ generation setting ทั่วไป และการ redraw wavelet คืนคือ **deterministic decode ของ representation ที่ถูก encode ไว้แล้ว** ไม่ใช่การสร้าง content ใหม่

**เส้นทางเป้าหมาย:**

```text
CPU: เลือก/แปลงคำขอเป็น (short_ref, box_id[]) → ส่ง descriptor
                     │
                     ▼
GPU: รับ descriptor → resolve ผ่าน registry → อ่านข้อมูลเดิมจากกล่อง → คืนข้อมูลเดิม
```

**สิ่งนี้ไม่ใช่:** generator, model trainer, compression scheme, semantic embedding, หรือระบบที่สร้าง weight/image ใหม่จาก seed

> หมายเหตุ: Track E อาจลดขนาด representation ได้หรือไม่ต้องวัดจริง; “compression scheme” ในที่นี้หมายถึงการอ้างว่าระบบบีบอัดอัตโนมัติหรือสร้าง content ใหม่ ไม่ได้ห้ามการทดลอง encode/decode representation ตามที่ owner ออกแบบ

**ช่องว่างหลักที่แผนนี้แก้:**

- ยังไม่มี contract กลางของ `(short_ref, box_id)` และ descriptor
- ยังไม่มี registry/table ที่ทั้ง CPU และ GPU resolve ตรงกัน
- ยังไม่มี GPU-side consumer ที่รับเพียง descriptor แล้วไปหยิบข้อมูลเดิมเอง
- ยังไม่มีการพิสูจน์แบบ descriptor-only ว่า hit แล้วไม่มีการ generate/copy payload จาก CPU
- ยังไม่มี implementation ของ Engine 1 two-pass (coarse ring-count estimation + dual-line peak attenuation), wavelet flags/attenuation, และ Engine 2 gear timeline ตามที่ owner อธิบาย
- ยังไม่มีหลักฐานว่า representation ของ `setting + timeline` เล็กกว่า raw weight bytes จริง

**First slice ที่เสนอ:** พิสูจน์กับ **หนึ่ง artifact/หนึ่ง box ที่มีอยู่แล้ว** และ codec fixture หนึ่งชุดก่อน แล้วค่อยขยายเป็นหลายกล่อง/batch/timeline และต่อกับ consumer จริง

---

## 1. Owner intent และคำศัพท์

### 1.1 เจตนาของเจ้าของระบบ (สรุปจากบทสนทนา)

- ข้อมูลทุกอย่างถูกสร้างไว้ก่อนแล้ว; ระบบนี้ไม่ได้สร้างอะไรใหม่
- ระบบเป็นเพียงคนกลาง/ตัวชี้ทาง: บอกว่าถ้าต้องการข้อมูลนี้ต้องไปที่ไหน
- CPU เลือกเส้นทาง/ชุดกล่อง และส่ง **reference สั้น ๆ + หมายเลขกล่อง** ให้ GPU
- GPU มี engine/software ที่ตกลงกันไว้ และสามารถไปเอาข้อมูลเดิมตาม reference นั้นได้ทันที
- `12 → 144 → 1728 → 20736` และตัวประกอบอย่าง `2:3`/`4:3` ใช้เพื่อจัดกลุ่ม/แบ่งขอบเขตงานให้เข้ากับ device แต่ละชนิด โดยไม่เปลี่ยนความหมายของข้อมูล
- “seed สั้นกว่า vector weight” ในบริบทนี้หมายถึง **ตัวชี้/กุญแจสำหรับเรียกข้อมูลที่มีอยู่** ไม่ใช่ seed ที่ใช้ generate content ใหม่
- **Engine 1 (epicycle carving):** weight ถูก project ลงกล่องที่ติด LCC label เพื่อลงทะเบียน; วิ่งรอบหยาบหนึ่งรอบเพื่อประเมินจำนวน recursive circle ที่ต้องใช้; จากนั้นวิ่งจริงรอบที่สองด้วยสองเส้นพร้อมกัน — เส้นหนึ่งวิ่งปกติ อีกเส้นหนึ่งลดทอนยอดสูง (peak-taming) เพื่อทำให้ช่วง lowest:highest แคบลง/เข้าใกล้จุดกลางมากที่สุด
- ผลลัพธ์เป็น **wavelet form ที่มี peak flags + attenuation rate + setting**: พิกัดของ vector ไม่ว่าจะมีกี่มิติจะถูกแปลงเป็นหนึ่งชุดข้อมูลก่อนสลัก; ต้องตรวจว่าขนาดโดยรวมเล็กลงหรือไม่
- **Engine 2 (gear timeline):** ถ้ายังใหญ่เกินไป ให้เพิ่มขั้นตอนที่สองโดยบันทึกพิกัดของทุกเฟืองใน epicycle ลง timeline คล้าย video recording แล้วใช้ `setting ของ engine + timeline` วาดเส้น wavelet กลับมาเป็น weights
- การ “วาดกลับ” นี้เป็นการ **decode representation ที่มีอยู่** และต้องให้ผลตรงกับ weights เดิมทุกตำแหน่งเมื่ออ้าง lossless

### 1.2 Glossary

| คำ | ความหมายในเอกสารนี้ | สิ่งที่ไม่ควรสับสน |
|---|---|---|
| **box / capo** | หน่วยเก็บข้อมูลขนาดเท่ากันใน field/container | ไม่ใช่ engine ที่สร้างข้อมูลใหม่ |
| **field / container** | พื้นที่รวมของกล่องและ header/metadata ที่บอกจำนวน/ตำแหน่ง | ไม่ใช่ content โดยตัวมันเอง |
| **ข้อมูลเดิม / materialized content** | bytes/artifact/weight/image ที่ถูกเขียนและเก็บไว้จริงแล้ว | ไม่ใช่สิ่งที่เกิดจาก `resolve()` |
| **short_ref** | ชื่อทำงานของ reference/คีย์สั้น ๆ ที่ระบบติดให้หรือใช้ชี้ไปยังข้อมูลเดิม | ไม่ใช่ generation RNG seed |
| **box_id** | หมายเลข/identity ของกล่องเป้าหมายหนึ่งกล่องหรือชุดกล่อง | ไม่ใช่ tensor name ใน llama โดยอัตโนมัติ |
| **descriptor** | ข้อความควบคุมที่ส่งข้าม: `short_ref`, `box_id[]`, version/metadata ที่จำเป็น | ต้องไม่มี payload bytes |
| **registry / map** | ตารางหรือฟังก์ชันที่แปลง `(short_ref, box_id, version)` → ตำแหน่งข้อมูลจริง | ไม่ใช่ storage ของ bytes |
| **resolver / consumer** | ตัวรับ descriptor แล้วเรียก registry และอ่านข้อมูลเดิม | ไม่ใช่ generator |
| **material / view** | ชนิด/รูปแบบการตีความข้อมูลเดิม (dtype/format/view) | ไม่ใช่การสร้างวัสดุใหม่ |
| **hit** | พบข้อมูลเดิมตาม key และอ่านได้ | ไม่ได้แปลว่ามีการ generate |
| **miss** | ไม่พบข้อมูล/กล่องว่าง/key ผิด/version ไม่ตรง | ต้อง error ชัดเจน ห้ามคืนศูนย์เงียบ ๆ |
| **Delta** | ส่วนต่าง/ข้อมูลที่ยังอยู่ใน RAM หรือยังไม่ persist | ต้องกำหนด snapshot/version ให้ชัดในอนาคต |
| **setting (codec)** | ผลจากการวิเคราะห์/encode ของ engine: จำนวน recursive rings, peak flags, attenuation rate, codec version และ references ที่ต้องใช้ redraw | ไม่ใช่ prompt/seed ภายนอกโดยอัตโนมัติ |
| **Engine 1** | epicycle setting encoder: รอบหยาบประเมินจำนวนวง → รอบจริงสองเส้น (ปกติ + peak-taming) → wavelet form/flags/attenuation | ไม่ใช่ generative sampler |
| **Engine 2 / timeline (codec)** | ตัวบันทึกพิกัดทุกเฟืองลง timeline คล้าย video recording และใช้ timeline+setting redraw wavelet | ไม่ใช่ TIDX/time_t โดยอัตโนมัติ |
| **LCC label** | ป้าย LCC บนกล่อง/weight coordinate เพื่อลงทะเบียน; ต้องใช้ index-based `LCKey` ที่เป็น bijection | ไม่ใช่ value-bucket `lc_weight_to_slot` ที่มีหลาย preimage |
| **reconstruct / decode** | การวาด/ถอด representation ที่ materialize ไว้แล้วกลับเป็น weights เดิมแบบ deterministic | ไม่ใช่การสร้าง content ใหม่ |

> **ข้อตกลงด้านภาษา:** ในโค้ดและเอกสารใหม่ ให้ใช้ `short_ref` สำหรับ locator/key และใช้คำเต็ม `generation seed` เมื่อหมายถึง RNG seed เพื่อไม่ให้เกิดการปนสองความหมาย

> **ข้อตกลงด้าน timeline:** คำว่า `timeline` ในเอกสารนี้อ้างถึง **codec timeline ของ Engine 2** (พิกัดเฟืองตามลำดับ) เว้นแต่ระบุชัดว่าเป็น TIDX/time_t ของ container

---

## 2. Scope

### 2.1 In scope — งานรอบแรก

- กำหนด semantic contract ของ descriptor และ registry mapping
- พิสูจน์เส้นทางกับหนึ่ง artifact/หนึ่ง box ที่ materialize ไว้แล้ว
- ให้ CPU ส่ง descriptor ที่มีเพียง control metadata
- ให้ GPU-side/consumer resolve descriptor ไปยังข้อมูลเดิมและอ่านได้ถูกต้อง
- ตรวจ hit/miss/version mismatch ด้วย independent oracle
- วัดขนาด descriptor เทียบขนาดข้อมูล, เวลา resolve, และเส้นทางการเคลื่อนย้ายข้อมูลจริง
- ต่อเส้นทางที่พิสูจน์แล้วเข้ากับ consumer จริงหนึ่งเส้นทาง
- ออกแบบ/พิสูจน์ **LCC registration** ด้วย index-based key ที่ทุก weight coordinate ได้ identity ชัดเจน
- ออกแบบ/พิสูจน์ **Engine 1**: coarse pass ประเมินจำนวน recursive rings, second pass สองเส้น (ปกติ + peak-taming), แปลง multi-dim coordinates เป็นหนึ่ง dataset, สร้าง wavelet form + peak flags + attenuation rate
- ออกแบบ/พิสูจน์ **Engine 2**: gear-coordinate timeline + decode/redraw wavelet จาก `setting + timeline`
- ตรวจ **lossless roundtrip** และ **size gate** โดยรวม overhead ทั้งหมด; ตัดสินว่า Engine 2 จำเป็นเมื่อใด

### 2.2 Out of scope — ยังไม่ทำในรอบนี้

- สร้าง/เทรน/sampling content ใหม่ (generative model, weight fabrication จากอากาศ); ส่วน deterministic decode ของ representation ที่มีอยู่เป็น in scope
- งานบีบอัดทั่วไปของ container/field ที่ไม่เกี่ยวกับ representation นี้
- เพิ่ม geometry/header/pack format ใหม่ก่อนมี consumer
- scheduler สำหรับทุกอุปกรณ์หรือทุก workload
- distributed storage, replication, consistency protocol เต็มรูปแบบ
- sub-box slicing/partial tensor view (ขึ้นกับ decision D2)
- time travel/TIDX/Delta coherence เต็มรูปแบบ (ใช้ snapshot เดียวในรอบแรก)
- แทนที่ llama.cpp, เปลี่ยน backend หรือปรับ performance ของ inference ทั้งหมด

### 2.3 Non-goals / กับดักที่ต้องหลีกเลี่ยง

- **ห้ามตีความ `short_ref` ว่าเป็น generator seed**
- **ห้ามเรียก `setting` ว่า prompt/config ภายนอก** — มันคือผลจาก engine analysis/encode
- **ห้ามอ้างว่าประหยัดขนาดได้ก่อนผ่าน size gate ที่รวม overhead**
- **ห้ามใช้ `lc_weight_to_slot` (value bucket) เป็น unique address** — ใช้ index-based `LCKey` ที่พิสูจน์ bijection แล้ว
- **ห้ามถือว่าพิกัดใกล้กัน = เนื้อหาคล้ายกัน** — semantic ต้องมาจากการจัดวาง/วัสดุที่ถูกสร้างไว้ ไม่ใช่เลขที่อยู่
- **ห้ามนับ descriptor-only ว่าเป็นการลดข้อมูลทั้งหมด** — ข้อมูลจริงยังต้องเดินทางจาก storage ไปยัง GPU ตาม memory view ที่เลือก
- **ห้ามสร้าง island ใหม่** ใน `core/` ก่อนมี consumer จริงตาม wiring gate

---

## 3. Invariants — ข้อที่ทุกทีมต้องรักษา

| ID | Invariant | เหตุผล/ผลตรวจ |
|---|---|---|
| **I1 — No new content generation** | เมื่อ hit ต้องไม่เรียก generative/training/model sampler ใด ๆ; อนุญาตเฉพาะ deterministic decode/render จาก setting/timeline ที่ materialize ไว้แล้วและต้อง byte-exact | งานนี้คือ retrieval/decode ของ representation เดิม ไม่ใช่การสร้างเนื้อหาใหม่ |
| **I2 — Existence precondition** | ข้อมูลต้องถูก materialize ไว้ก่อน; ไม่มี entry/กล่องว่าง/key ผิด = miss | “ค้นเจอ” แปลว่าเคยถูกเขียนไว้จริง |
| **I3 — No payload in descriptor** | descriptor มีเพียง control metadata; ห้ามมี weight/tensor/image bytes | แยก control plane ออกจาก data plane |
| **I4 — Canonical resolution** | key เดียวกันต้อง resolve ไปข้อมูลเดิมเดียวกันบนทุกอุปกรณ์ที่ใช้ registry/version เดียวกัน | ต้องมี `contract_version`, engine/model fingerprint, registry version |
| **I5 — Address ≠ semantic** | `box_id` ที่ติดกันไม่รับประกันความคล้าย; semantic mapping ต้องถูกmaterialize/จัดวางไว้ | ป้องกันสมมติฐานผิดเรื่อง adjacency |
| **I6 — Empty is explicit** | กล่องที่ยังไม่ถูกเขียนต้องเป็น no-op ตอนเขียน และเป็น miss ตอนอ่าน | ห้ามคืน zero bytes แทนความว่างแบบเงียบ ๆ |
| **I7 — Integer/deterministic** | การเลือก/แปลงตำแหน่งเป็น deterministic และไม่ใช้ float เป็น key | ตรงกับ core contract ของ repo |
| **I8 — Independent oracle** | ค่าคาดหวังของ test ต้องมาจาก pack/artifact โดยตรงหรือ reference reader ที่ไม่ใช่ function ภายใต้ test | กัน tautology และ freeze บั๊ก |
| **I9 — Wiring > new** | ใช้ `.tesspack`/capo/mmap/registry เดิมก่อน; ชื่อ consumer ก่อนเพิ่ม `core/` header | ตาม wiring gate ของ repo |
| **I10 — Setting ถูกผลิตและลงทะเบียน** | setting/timeline ต้องมาจาก engine encoder และมี setting record/registry; receiver ห้ามเดา setting เอง | ป้องกันการตีความ `setting` เป็น metadata ลอย ๆ |
| **I11 — Decode exact หรือประกาศ lossy ชัดเจน** | `decode(setting, timeline)` ต้องคืน weight bytes เดิมทุกตำแหน่งเมื่ออ้าง lossless; โหมด lossy ต้องมี error metric และไม่ถูกเรียกว่า lossless | Engine2 อาจมี error/miss มากกว่า — ต้องวัดและรายงานตามจริง |
| **I12 — Size gate ≤ 1.20× และ standalone** | ขนาด representation รวม setting, peak flags, timeline, headers/metadata ต้อง ≤ 1.20× raw weight bytes และ decode ได้โดยไม่ต้องมีต้นฉบับ; ต้นฉบับใช้เฉพาะเป็น test oracle | Owner tolerance +20%; ห้าม overclaim ว่าต้องเล็กลงก่อนวัด |
| **I13 — LCC key เป็น bijection** | ทะเบียน LCC ใช้ `LCKey{box,pair,inner}`/index-based mapping ที่พิสูจน์แล้วเท่านั้น | value-bucket เดิมให้เพียง 864/20736 slots และมี preimage ซ้ำ |

---

## 4. Target architecture

### 4.1 Component responsibilities

| Component | หน้าที่ | ไม่ทำ |
|---|---|---|
| **CPU Selector** | รับคำขอ/นโยบาย แล้วสร้างรายการ `box_id[]` ตาม factor/batch profile | ไม่อ่าน/ส่ง payload; ไม่ generate |
| **Job Dispatcher (first consumer)** | ตัดสินใจเร็ว/แม่นยำว่าจะส่งงาน/กล่องไป CPU, GPU หรือ RAM-disk; ส่ง descriptor-only ไปยัง consumer ปลายทาง | ไม่ขน payload ไปกับ descriptor; ไม่ generate |
| **Descriptor ABI** | นิยามข้อมูลควบคุมและ version ของมัน | ไม่เก็บ bytes ของ artifact |
| **Registry** | เก็บ/คำนวณ mapping `(short_ref, box_id, version) → locator` | ไม่ใช่ content store |
| **Resolver** | ตรวจ descriptor, resolve key, ตรวจ bounds/version, อ่านข้อมูลเดิม/คืน locator-to-encoded-representation | ไม่สร้าง content ใหม่ |
| **GPU Consumer** | รับ descriptor, เรียก resolver; ถ้า box เป็น encoded representation ก็เรียก renderer/decoder แล้วส่ง weights เดิมให้ engine/caller | ไม่ถือ payload จาก CPU ในข้อความควบคุม |
| **Box View / Storage** | ให้มุมมองข้อมูลจริงบน pack/mmap/RAM-disk/GPU-visible memory | ไม่เปลี่ยนความหมาย/เนื้อหา |
| **LCC Registrar** | ติด/แปลง weight coordinate เป็น index-based `LCKey` และลงทะเบียนกับ box/registry | ไม่ใช้ value-bucket ที่ไม่ unique |
| **Engine 1 — Epicycle Encoder** | coarse pass ประเมินจำนวน recursive rings → second pass สองเส้น → wavelet form + peak flags + attenuation + setting | ไม่ใช่ generative sampler |
| **Engine 2 — Timeline Encoder** | บันทึกพิกัดทุกเฟืองลง timeline คล้าย video recording เมื่อ size gate เรียกใช้ | ไม่ใช่ TIDX/time_t โดยอัตโนมัติ |
| **Wavelet Renderer / Decoder** | ใช้ `setting + timeline` วาด/ถอด representation กลับเป็น weights เดิมแบบ deterministic | ไม่สร้าง content ใหม่ |
| **Verifier** | ตรวจผลกับ oracle, miss/error, no-generation, version, descriptor bytes | ใช้ implementation ของ resolver เป็น oracle ไม่ได้ |

### 4.2 Data flow — hit

```text
requester
   │  (ความต้องการ: artifact/ref/ช่วงกล่อง)
   ▼
CPU Selector ──── descriptor {contract_version, engine_fingerprint,
   │                          registry_version, short_ref, box_ids[], ...}
   │
   │  control plane only (ไม่มี weight/payload)
   ▼
GPU Consumer ──► Resolver ──► Registry ──► BoxLocator
                                      │
                                      ▼
                             Box View (SSD/RAM/GPU-visible)
                                      │
                        encoded? ──► Renderer(setting, timeline)
                                       │
                                      ▼
                              ข้อมูลเดิม (bytes เดิม)
                                      │
                                      └─► ส่งต่อให้ consumer / engine
```

> ถ้า box เก็บ representation แบบ encoded, `BoxLocator` ต้องชี้/go ไปยัง setting/timeline ที่เกี่ยวข้อง; consumer ไม่ได้ “เดา setting” จาก descriptor และไม่ได้ generate weights ใหม่ แต่เรียก deterministic renderer ตาม representation นั้น

### 4.3 Data flow — miss

```text
descriptor → resolver → Key ไม่อยู่ใน registry / กล่องว่าง / out-of-range /
                         version mismatch / engine mismatch
           → explicit error (เช่น MISS_NO_REGISTRY, MISS_EMPTY_BOX, ...)
           → ห้าม fallback ไป generate เองในรอบนี้
```

### 4.4 Descriptor — semantic fields

> รูปแบบ binary (magic, endianness, packing, checksum trailer) ให้ WP1 ตัดสินและ freeze ในPhase 1

| Field | บังคับ | ใช้ทำอะไร |
|---|---:|---|
| `contract_version` | yes | ตีความ descriptor ให้ตรงกัน |
| `engine_fingerprint` | yes | ระบุ engine/model/format/layout ที่ key นี้ผูกอยู่ |
| `registry_version` / `snapshot_id` | yes | กัน mapping drift และแยกชุดข้อมูลคนละเวอร์ชัน |
| `short_ref` | yes | reference สั้นที่ระบบติดให้/ตกลงกัน |
| `box_count` | yes | จำนวน `box_id` ในคำขอ; ต้องไม่เกิน capacity ของ pack/header |
| `box_ids[box_count]` | yes | กล่องเป้าหมายที่ CPU เลือก |
| `codec_version` | required เมื่อ box เป็น encoded representation | ระบุ decode/render contract ที่ต้องใช้ |
| `view_id` / `material_id` | optional (MVP ใช้ default) | ระบุการตีความ/types ของ bytes เดิม; ไม่ใช่ payload |
| `expected_len` / `expected_checksum` | optional | ใช้ตรวจ diagnostic/integrity |
| `request_id` | optional | trace/log เท่านั้น |

**ห้ามมี field ต่อไปนี้ใน descriptor:** weight bytes, tensor payload, image bytes, serialized model, secret content, หรือข้อมูลที่ทำให้เกิดการสร้าง content ใหม่

`setting_ref`/`timeline_ref` ให้ resolve ผ่าน registry/store (ไม่จำเป็นต้องฝังใน descriptor) — descriptor ยังคงเป็น control message สั้น ๆ ตาม invariants I3/I4

### 4.5 Registry mapping — semantic contract

```text
ResolveKey = (contract_version, engine_fingerprint,
              registry_version, short_ref, box_id)

ResolveKey → BoxLocator {
    source_id / pack_id,
    capo_index / box_index,
    byte_offset,
    byte_length,
    format / dtype / view,
    encoding = raw | wavelet_setting | timeline_setting,
    setting_ref?, timeline_ref?,
    written = true | false,
    checksum
}

ไม่มี entry หรือ written = false → MISS
```

- mapping อาจเป็น **ตาราง** หรือ **ฟังก์ชัน deterministic** ตาม decision D3
- ต้องมี version ของ registry เพื่อไม่ให้ CPU/GPU ใช้ตารางคนละชุด
- ต้องตรวจ bounds ก่อนอ่าน
- `box_id` ต้องมีนิยามเดียวกับ `capo/box` ของ storage; ห้ามมี implicit mapping ซ่อนอยู่คนละที่
- ถ้า `encoding` ไม่ใช่ `raw`, locator ต้องให้ `codec_version` และ references ไปยัง setting/timeline ที่ materialize ไว้แล้ว; consumer ใช้ renderer/decoder เพื่อคืน weights เดิม

### 4.6 Header, count และ capacity

- **Pack/field header** = ข้อมูลจริงของ container: จำนวนกล่องและ metadata ทางกายภาพ
- **Descriptor `box_count`** = จำนวนกล่องที่ CPU ร้องขอใน batch นี้
- ต้องตรวจว่า `box_ids[]` ทั้งหมดอยู่ในขอบเขตที่ header อนุญาต
- “กล่องว่าง = no-op” ต้องสะท้อนใน registry/locator ว่า `written=false` และ resolver ต้องคืน miss

### 4.7 บทบาทของ 12, 144, 1728, 20736 และ 2:3 / 4:3

- `12^k` ทำหน้าที่เป็นกรอบ granularity ร่วมสำหรับ Describe/จัดกลุ่มตำแหน่ง
- `2:3` และ `4:3` ในรอบแรกเป็น **grouping/scheduling policy** ของ CPU selector เท่านั้น
- **MVP rule:** factor profile เปลี่ยนวิธีจัดกลุ่ม/ลำดับ batch แต่ไม่เปลี่ยนความหมายของ `box_id`; สำหรับคำขอเดียวกัน ชุด `box_id` ต้องเหมือนกันทั้ง 2:3 และ 4:3
- ห้ามให้ factor profile ไปเปลี่ยน bytes หรือ mapping ใน resolver โดยไม่มีการพิสูจน์เทียบ oracle

### 4.8 Track E — การได้มา `setting` และการ decode กลับ (owner stated)

> **สถานะ:** เป็นแนวคิดที่ owner ชี้แจงในรอบนี้ ยังไม่พบ implementation ของ two-pass/peak-taming/wavelet flags/gear timeline ใน indexed files — WP6–WP8 ต้องพิสูจน์ อย่าถือว่าทำงานแล้ว

**ลำดับของ Engine 1:**

1. **LCC registration:** project weight vector ลงกล่องที่ติด LCC label; ใช้ `LCKey{box,pair,inner}`/index-based mapping ที่เป็น bijection เพื่อให้ทุก weight coordinate มีที่อยู่ที่ค้นได้
2. **Coarse pass (รอบหยาบ):** วิ่งหนึ่งรอบเพื่อประเมิน **จำนวน recursive circles** ที่จะต้องใช้
3. **Actual pass (รอบจริง):** วิ่งด้วย **สองเส้นพร้อมกัน**
   - เส้น A: วิ่งแบบปกติ
   - เส้น B: peak-taming — ลดทอนยอดสูงเพื่อทำให้ช่วง `lowest : highest` แคบลง/เข้าใกล้จุดกลางมากที่สุด
   - บันทึก peak flags, attenuation rate และค่าที่ต้องใช้ใน setting
4. **Coordinate collapse:** พิกัดของ vector ไม่ว่ามีกี่มิติจะถูกแปลงเป็น **หนึ่งชุดข้อมูล** ตาม mapping ที่กำหนด (ต้อง deterministic และ reversible)
5. **Wavelet carving:** ข้อมูลถูกสลักเป็น wavelet form ที่มี peak flags + attenuation rate; ตรวจ `setting`/representation ว่าใช้ decode กลับได้ exact
6. **Size gate:** เทียบขนาด **representation ทั้งหมด** (setting, flags, attenuation, wavelet, metadata) กับ raw weight bytes
7. **Engine 2 (conditional):** ถ้ายังไม่เล็กลง/ยังใหญ่มาก ให้บันทึกพิกัดของทุกเฟืองใน epicycle ลง **timeline** คล้าย video recording; แล้วใช้ `setting + timeline` วาดเส้น wavelet กลับเป็น weights

**Setting record — semantic fields ที่ WP6 ต้อง freeze:**

| Field | ทำไมต้องมี |
|---|---|
| `codec_version` / `engine_id` | decode ให้ตรงกันระหว่างเครื่อง |
| `ring_count` (recursive circles) | ผลจาก coarse pass; กำหนดจำนวนวงที่ต้องใช้ |
| `peak_flags` / peak positions | ระบุว่ายอดใดถูกจัดการด้วย attenuation |
| `attenuation_rate` (ต่อ peak/level) | บอกวิธีชดเชย/ลดทอนยอด |
| `coord_projection` | วิธีแปลง multi-dim vector เป็นหนึ่งชุดข้อมูล |
| `timeline_ref` (Engine 2) | reference ไปยัง timeline ของพิกัดเฟือง |
| `source_fingerprint` / checksum | ตรวจว่า representation ตรงกับ weights ต้นทาง |

**Size gate (owner decision 2027-01-01):**

```text
S1 = bytes(setting_record) + bytes(wavelet + flags + attenuation) + headers
S2 = S1 + bytes(timeline) + timeline metadata

acceptable: S <= 1.20 × raw_weight_bytes
decode: representation ต้องถอดได้โดยไม่ต้องมี raw ต้นฉบับ
Engine2: คาดว่าเล็กลงกว่า Engine1/raw แต่ error/miss สูงกว่า — ต้องวัดแยก
```

ถ้า S1 ≤ 1.20× raw: ใช้ Engine1 ได้ (ยังต้องผ่าน decode + error requirements)
ถ้า S1 > 1.20× raw แต่ S2 ≤ 1.20× raw: ลอง Engine2; ถ้า S2 > 1.20× raw ถือว่าตกเกณฑ์
Engine2 ต้องเล็กลงจริงและ standalone; ต้องรายงาน error/miss rate และมี integrity/error detection ชัดเจนก่อนใช้

**Decode path:** `setting + timeline` → renderer/decoder วาด wavelet lines กลับ → weights; ตรวจทุกตำแหน่งด้วย independent oracle; decode ต้องไม่พึ่ง raw ต้นฉบับ และต้องไม่มี generative sampling

**ข้อจำกัดจากหลักฐานเดิม:**

- LCC value-bucket API เดิม (`lc_weight_to_slot`) ครอบคลุมเพียง 864/20736 slots และมี preimage ซ้ำ; API แบบ index-based (`lc_flat_to_key`/`LCKey`) จึงเป็นฐานที่ใช้ได้ ([lcc-wire README:12-29](../experiments/lcc-wire-2026-12-30/README.md#L12-L29), [L100-107](../experiments/lcc-wire-2026-12-30/README.md#L100-L107))
- `core/geo_epicycle_chain.h` มี encode/decode แบบ ring chain อยู่แล้ว แต่ยังไม่ใช่ two-pass peak attenuation/timeline ของ Engine นี้
- ring mode เดิมเป็น representation ที่ใหญ่กว่า raw 16–32× และมี decode cost; ยังไม่พิสูจน์ว่า wavelet/timeline ใหม่จะเล็กกว่า ([epicycle RESULTS:61-110](../experiments/epicycle-seed-chain-probe/RESULTS.md#L61-L110))
- งาน wavelet/S-transform เดิมให้ผลขึ้นกับข้อมูล (ข้อมูลโปร่งได้เปรียบ ข้อมูลสุ่มแย่กว่า raw) และ wavelet shortcut บน raw weights เดิมไม่คุ้ม ([HANDOFF_wgfp16_bub.md:46](<../experiments/Wave-Geometric FP16 Engine/HANDOFF_wgfp16_bub.md#L46>), [HANDOFF-2026-12-31.md:166-174](../HANDOFF-2026-12-31.md#L166-L174))

### 4.9 Open research — shape-agnostic carving (owner question, 2027-01-01)

คำถามวิจัย: ถ้าไม่ใช้ **circle/phasor ring** เป็นหน่วยแกะสลัก จะใช้รูปทรงอื่นได้อิสระแค่ไหน และได้อะไรเพิ่ม/เสียอะไร?

- Candidate families: polygon, Lissajous, piecewise spline/bezier, recursive tree, arbitrary integer lookup basis หรือ shape ที่ derive จากข้อมูล
- แต่ละ shape ต้องมี parametrization, coordinate projection, ring/iteration count estimation, inverse/decoder และ setting record ที่ deterministic
- ห้ามถือว่ารูปทรงอิสระจะลดขนาดได้ก่อนวัด; ต้องเทียบกับ circle baseline ด้วย fixture เดียวกันและตัววัด S1/S2/error/miss/latency
- เกณฑ์ผ่านเบื้องต้น: decode ได้ตาม error policy, S ≤ 1.20× raw (ตาม D8), ไม่มี generative sampling, deterministic, และไม่แพงกว่าอย่างมีนัย
- งานนี้เป็นการวิจัย (experiment) ก่อน; จะ promote เข้า Engine1/2 ได้เมื่อมีหลักฐานและผ่าน E3/AC

---

## 5. สิ่งที่มีอยู่แล้ว vs สิ่งที่ขาด (อ้างอิงโค้ด/เอกสาร)

| ของที่มี | สถานะปัจจุบัน | ใช้ในแผนนี้อย่างไร |
|---|---|---|
| `.tesspack` capo/header/index/CRC | มีแล้ว | เป็น physical boxes/data store และ capacity authority |
| mmap/demand-fill/zero-copy reader | มีแล้ว | เป็น box view เริ่มต้น; ยังต้องกำหนด GPU accessibility |
| `tesspack_bridge` GearShift routing | มีแล้วแบบ opt-in | ใช้เป็นตัวอย่าง/จุดต่อของ consumer; **ยังไม่ใช่** descriptor resolver |
| prefetch `TESS_PF_WORKERS` | มีแล้ว | ใช้เป็นรูปแบบการจัดลำดับ/ทำงานขนาน; ไม่ใช่ handoff protocol |
| `geo_gpu_pipeline` | มี index/tick/verify | ใช้เป็นฐานของ lookup/index ได้; ยังไม่ใช่ dispatcher |
| factor ladder `12×6×8×6×6` | concept/probe เก่า ยังไม่ wired | ใช้ออกแบบ selection policy ใน WP2; ห้ามถือว่าเป็น scheduler ที่ใช้งานได้แล้ว |
| `BubRequest` 16 bytes | มี probe | ใช้เป็นแรงบันดาลใจเรื่อง compact descriptor; คนละ semantics |
| `seed16` / ANN seed line | มี | เป็น identity ของ ANN; **ไม่ใช่** locator ทั่วไปสำหรับงานนี้ |
| LCC index API (`core/tess_lettercube.h`) | มี; `LCKey{box,pair,inner}` เป็น bijection | ใช้ใน Track E registration; ห้ามสับสนกับ value-bucket เดิม |
| epicycle chain (`core/geo_epicycle_chain.h`) | มี fixed ring encode/decode | เป็น baseline; ยังไม่มี two-pass peak attenuation/timeline |
| wavelet/S-transform experiments | มี; ผลขึ้นกับข้อมูล | prior art; ยังไม่ใช่ wavelet flags/attenuation ของ owner |
| Engine 1 two-pass setting encoder | **ไม่พบ implementation** | WP6 ต้องทำ + พิสูจน์ |
| Engine 2 gear timeline + renderer | **ไม่พบ implementation** | WP7 ต้องทำ + พิสูจน์ |
| setting record / codec linkage | **ยังไม่มี schema** | WP1/WP6 ต้อง freeze |
| descriptor `(short_ref, box_id)` | **ไม่พบ** ใน indexed files ณ 2027-01-01 | ต้องสร้าง contract ใหม่ใน experiment ก่อน |
| GPU-side resolver | **ไม่พบ consumer ของ descriptor path** | ต้องทำ WP3 และพิสูจน์กับ GPU |
| handoff path จาก CPU ไป GPU | **ไม่พบ handoff path นี้** | ต้องทำ WP5 หลัง WP1–WP4 ผ่าน |

### 5.1 หลักฐานจากโค้ด

- bridge ปัจจุบัน route tensor ตาม **ชื่อ tensor** และใช้ `gs_dest_memcpy` เพื่อ copy เข้า destination — ยังไม่ใช่การส่ง `box_id` ให้ GPU ไปหยิบเอง: [tesspack_bridge.c:186-191](../tools/tesspack_bridge.c#L186-L191), [tesspack_bridge.c:282-322](../tools/tesspack_bridge.c#L282-L322)
- prefetch mode จัดลำดับตาม loader need order และมี copy เพิ่มหนึ่งครั้งต่อ tensor: [tesspack_bridge.c:1037-1044](../tools/tesspack_bridge.c#L1037-L1044)
- `TESS_PIPELINE` ทำงานหลังส่ง tensor เข้า llama ครบแล้ว เป็น post-load index/verify: [tesspack_bridge.c:1197-1220](../tools/tesspack_bridge.c#L1197-L1220)
- ขอบเขตของ GPU pipeline ถูกบันทึกว่าเป็น post-load indexer/verifier: [HANDOFF-2026-12-31.md:57-67](../HANDOFF-2026-12-31.md#L57-L67)
- capo boxes/mmap demand-fill มีอยู่แล้ว: [HANDOFF-CURRENT.md:205-210](HANDOFF-CURRENT.md#L205-L210)
- `BubRequest` เป็นตัวอย่าง compact path request: [CONTAINER-WIRING-AUDIT-2026-12-31.md:75-86](CONTAINER-WIRING-AUDIT-2026-12-31.md#L75-L86)
- LCC index-based key เป็น bijection 20736/20736 แต่ value-bucket API เดิมมีเพียง 864 slots: [lcc-wire README:12-29](../experiments/lcc-wire-2026-12-30/README.md#L12-L29), [L100-107](../experiments/lcc-wire-2026-12-30/README.md#L100-L107)
- epicycle chain แบบ fixed rings ทำ roundtrip exact ได้ แต่ representation ใหญ่กว่า raw 16–32×: [epicycle RESULTS:61-110](../experiments/epicycle-seed-chain-probe/RESULTS.md#L61-L110)
- wavelet/S-transform เดิมเป็น exact บนข้อมูลบางชนิด แต่ข้อมูลสุ่มแย่กว่า raw: [HANDOFF_wgfp16_bub.md:46](<../experiments/Wave-Geometric FP16 Engine/HANDOFF_wgfp16_bub.md#L46>)
- `trail grep` ณ 2027-01-01 ไม่พบ `attenuat|peak_amp|peak_flag|two_pass|coarse_pass|gear_timeline|engine_setting` ใน indexed files — ต้องให้ WP6–WP8 สร้างและพิสูจน์

### 5.2 Prior art ที่ต้องไม่ทำซ้ำ

- **Block-level silk-screen (rotation/reversal map) ถูกปิดไปแล้ว** เพราะ `blocks/map = 1.0` และ ratio ไม่ชนะ raw — อย่าฟื้นมาเป็นกลไกบีบอัดในแผนนี้ ([HANDOFF-2026-08-17-entropy-bound-fibo-checkpoint.md:12-22](HANDOFF-2026-08-17-entropy-bound-fibo-checkpoint.md#L12-L22))
- per-code ring carve/un-carve ผ่าน exact แต่ representation ใหญ่กว่า raw 16–32× และเป็นเรื่อง encode/decode ของ bytes ไม่ใช่ resolver ([epicycle RESULTS:61-110](../experiments/epicycle-seed-chain-probe/RESULTS.md#L61-L110))
- wavelet/S-transform ของเดิมพิสูจน์แล้วว่า exact บนข้อมูลบางชุดแต่ **ไม่ได้ชนะ raw ทุกชนิด** (ข้อมูลสุ่ม >1.0) — ห้ามสรุปว่า wavelet form ใหม่จะเล็กลงก่อนวัด ([HANDOFF_wgfp16_bub.md:46](<../experiments/Wave-Geometric FP16 Engine/HANDOFF_wgfp16_bub.md#L46>))
- LCC value-bucket (`lc_weight_to_slot`) ไม่ใช่ unique address; ต้องใช้ index-based `LCKey` เท่านั้น ([lcc-wire README:12-29](../experiments/lcc-wire-2026-12-30/README.md#L12-L29))
- numeric order ไม่ใช่ similarity — semantic ต้องถูกจัดวาง/สร้างไว้ ([HANDOFF-CURRENT.md:196-198](HANDOFF-CURRENT.md#L196-L198))
- field เป็น value-blind; คุณภาพต้องคุมที่ ingest ([HANDOFF-CURRENT.md:298-299](HANDOFF-CURRENT.md#L298-L299))

---

## 6. Decisions ที่ต้องล็อกก่อนหรือระหว่าง Phase 1

> ทีมไม่ต้องหยุดทุกอย่างหาก decision ยังไม่ final: Phase 1 ใช้ **proposed default** ด้านล่างได้ แต่ห้าม freeze production contract ก่อน owner/lead อนุมัติ

| ID | Decision | ตัวเลือก | Proposed default | ต้องชัดก่อน |
|---|---|---|---|---|
| **D1** | `short_ref` มาจากไหน | (A) opaque handle ที่ออกตอน materialize · (B) ค่าที่คำนวณจาก canonical config/hash · (C) compound generation descriptor | **A** — handle/address ที่ออกตอน materialize; recipe/seed เดิมเป็น metadata ใน registry ได้ | WP1, WP2 |
| **D2** | กล่องหนึ่งกล่องสำหรับ plan นี้คืออะไร | (A) 1 capo · (B) subrange ใน capo · (C) กลุ่ม tensor/artifact | **A** — 1 capo ต่อ 1 box_id | WP1, WP3 |
| **D3** | Registry อยู่ที่ไหน | (A) sidecar/table · (B) section ใน pack · (C) pure function | **A** ใน experiment ก่อน; ค่อยพิจารณา promote เป็น pack section | WP1, WP3, WP5 |
| **D4** | Consumer/เส้นทางแรก | (A) job dispatcher ที่เลือกงานไป CPU/GPU/RAM-disk · (B) two-process probe เท่านั้น · (C) bridge/server เดิม | **OWNER DECISION: A** — first consumer ต้องเป็นตัวจ่ายงาน (CPU/GPU/RAM-disk) ที่ตัดสินใจเร็วและแม่น; ต้องมี latency/accuracy evidence; WP9 | WP3, WP5, WP9 |
| **D5** | Time/Delta | snapshot เดียว · TIDX/time-aware · delta overlay | **fixed snapshot** ใน MVP; ห้าม delta ปนจนกว่าจะมี contract แยก | WP1, WP3 |
| **D6** | Factor profile | grouping-only · เปลี่ยน box set · scheduler เต็ม | **grouping-only** — ชุด box_id ของคำขอเดียวกันต้องเหมือนกันทั้ง 2:3/4:3 | WP2, WP4 |
| **D7** | `setting`/`timeline` คืออะไรและ bind อย่างไร | (A) เป็น artifact ใหม่ที่ carving engine สร้าง + registry/`short_ref` ชี้ไป · (B) ฝังใน descriptor · (C) ใช้ TIDX/time_t เดิม | **OWNER DECISION:** setting และ timeline เป็นของใหม่ที่ทำสำหรับ engine แกะสลัก (ไม่ใช่ TIDX/time_t เดิม); proposed binding = registry ชี้ไป setting record + optional timeline, descriptor ยังสั้น; WP6 freeze schema | WP1, WP3, WP6, WP7 |
| **D8** | Size gate/fallback | (A) ≤1.20× raw และ standalone · (B) ต้องเล็กลงกว่า raw · (C) ไม่มีเกณฑ์ | **OWNER DECISION: A** — ขนาด representation ต้องไม่ใหญ่เกินต้นฉบับเกิน 20% และใช้งานได้โดยไม่ต้องมีต้นฉบับ; Engine2 คาดว่าเล็กลงกว่า แต่ error/miss สูงกว่า — ต้องวัด error/miss และมี integrity/error detection | WP6–WP8, WP5 |

**Owner decisions ที่บันทึกแล้ว (2027-01-01):** D4 = job dispatcher (CPU/GPU/RAM-disk); D7 = setting/timeline เป็น artifact ใหม่ของ carving engine; D8 = size ≤ 1.20× raw, standalone decode, Engine2 เล็กลงแต่ยอม error/miss สูงกว่าและต้องวัด

**ยังค้างให้ owner ยืนยัน:** D1, D2, D3; D5–D6 ใช้ proposed default ไปก่อนได้

---

## 7. Phases และ gates

### Phase 0 — Align & freeze first slice

- **Owner:** Project Owner + Tech Lead (WP0)
- **งาน:** ตอบ D1–D4, D7, D8, เลือก artifact/capo ตัวอย่าง, ระบุ engine fingerprint และ consumer แรก
- **Gate G0:** decision record ครบ + first slice มีชื่อชัด + ทุกทีมรู้ขอบเขต

### Phase 1 — Contract & single-box probe (device-neutral)

- **Owner:** WP1 (contract/registry), WP4 (oracle/verify), WP2 (selector stub)
- **งาน:** descriptor/registry contract, fixture, two-process/one-process control-only resolve, miss cases, independent oracle
- **Gate G1:** hit ได้ bytes ตรงทุกตำแหน่ง; miss ชัด; ไม่มี generative sampling; mutation test ต้องแดง; ยังไม่นับว่า GPU proof
- **หมายเหตุ:** two-process/CPU stand-in เป็นเพียงการพิสูจน์ **protocol/lookup** ไม่ใช่หลักฐานว่า GPU path ทำงานแล้ว

### Phase 2 — GPU consumer & box view

- **Owner:** WP3 (GPU/data path) + WP1/WP4
- **งาน:** consumer จริงรับ descriptor, resolve ผ่าน registry, อ่านข้อมูลเดิมผ่าน memory view ที่ตกลง, miss/error handling, benchmark เบื้องต้น
- **Gate G2:** real GPU consumer อ่านข้อมูลเดิมได้ตรงกับ independent oracle ทุกไบต์; ระบุ CPU→GPU/ storage→GPU data path ชัด; ไม่มี generative sampling
- **ข้อจำกัด:** ถ้า GPU อ่าน host mmap โดยตรงไม่ได้ ให้ใช้ staging/host-mapped ตามที่ตกลง และรายงานการเคลื่อนย้ายข้อมูลจริงอย่างตรงไปตรงมา

### Phase 3 — Wire one real path (first consumer: job dispatcher per D4)

- **Owner:** WP5 (integration) + WP9 (dispatcher policy)
- **งาน:** ต่อ descriptor-only path เข้ากับ consumer จริงหนึ่งเส้นทาง: ตัวจ่ายงาน CPU/GPU/RAM-disk; เลิก CPU-side payload copy สำหรับ slice ที่พิสูจน์; เพิ่ม build/test target; อัปเดต wiring checklist/evidence
- **Gate G3:** job dispatcher จริงเรียก resolver + renderer (ถ้า encoded); มี latency/accuracy evidence; old paths ไม่ regression; ไม่มี island ใหม่; design/wiring/handoff docs ตรง; E3 ผ่าน

### Phase 4 — Expand (หลัง MVP)

- batch หลายกล่อง, factor scheduler เต็ม, version/time/delta, performance, multi-device/transport
- ต้องมี decision/contract แยกก่อน

### Track E — Engine setting / codec (ทำขนานได้กับ Track R)

#### E0 — Lock codec contract

- **Owner:** WP6 (epicycle/setting) + WP7 (timeline/renderer) + WP0 (D7/D8)
- **งาน:** เขียน formula/spec ของ coarse ring-count estimate, dual-line peak attenuation, wavelet flags/rate, multi-dim coordinate projection; กำหนด setting record + ตัววัดขนาดรวม overhead; เลือก fixture (one tensor/vector)
- **Gate E0:** spec ชัดพอ implement ได้ + fixture มี independent oracle + metric ขนาดถูกกำหนด

#### E1 — Engine 1 probe

- **Owner:** WP6 + WP8
- **งาน:** implement two-pass encoder/decoder; วัด `S1` เทียบ raw และ decode error/miss; ตรวจ standalone decode
- **Gate E1:** `S1 ≤ 1.20× raw`; decode exact ตาม lossless contract หรือมี declared lossy error metric; standalone; timeout/error handling ชัด

#### E2 — Engine 2 timeline/renderer

- **Owner:** WP7 + WP8
- **งาน:** บันทึกพิกัดเฟืองลง timeline; render `setting + timeline` กลับเป็น wavelet/weights; วัด `S2`, error/miss, decode-only cost
- **Gate E2:** Engine2 เล็กลงกว่า Engine1/raw; `S2 ≤ 1.20× raw`; standalone; deterministic; error/miss ถูกวัดและมี integrity/error handling; ไม่มี generative sampling

#### E3 — Codec verification

- **Owner:** WP8 (independent)
- **งาน:** ตรวจ E1/E2 ด้วย oracle แยก, mutation test, size accounting, cross-run consistency, lossless/lossy boundary
- **Gate E3:** AC10–AC13 ผ่าน; WP5 integration ต้องรอทั้ง G2 และ E3

---

## 8. Acceptance criteria (MVP)

ทุกข้อต้องมีหลักฐานเป็นไฟล์/คำสั่ง/log ไม่ใช่คำกล่าวลอย ๆ

| ID | Acceptance | วิธีตรวจ |
|---|---|---|
| **AC1** | Control message มีเพียง descriptor ไม่มี payload | บันทึก bytes/fields ของ message; ตรวจว่าไม่มี weight/image bytes; instrument/ถอดรหัส message |
| **AC2** | Hit คืนข้อมูลเดิมตรงทุกตำแหน่ง | independent oracle อ่าน pack/artifact โดยตรง; `memcmp`/byte compare ทุกตำแหน่ง |
| **AC3** | Hit ไม่มี generative sampling/training; decode representation ผ่าน renderer deterministic เท่านั้น | instrument counter/abort hook; ตรวจ call path; log `generation_calls = 0` |
| **AC4** | Miss/error ชัดเจน | ทดสอบ unwritten box, empty box, bad ref, out-of-range, wrong engine/version → รหัส error ตาม contract; ไม่คืน zeros เงียบ ๆ |
| **AC5** | Key เดียวกัน resolve ตรงกันข้าม process/device | รันสอง process หรือสอง device ด้วย fixture เดียวกัน; เปรียบ bytes และ hash |
| **AC6** | Factor 2:3 กับ 4:3 ไม่เปลี่ยนผล | รัน fixture เดียวกันทั้งสอง profile; ชุด box_id/bytes ต้องตรงตาม invariant D6 |
| **AC7** | Test มีอิสระและจับ mutation ได้ | เปลี่ยน resolver mapping 1 รายการ → test ต้องแดง; expected มาจาก oracle ไม่ใช่ resolver |
| **AC8** | วัดต้นทุนจริง | รายงาน descriptor bytes, payload/box bytes, CPU→GPU/storage transfer bytes, resolve latency/time แยกกัน |
| **AC9** | Integration ไม่ทำ island/regression | consumer จริงเรียกใช้; relevant tests ผ่าน; wiring checklist/handoff อัปเดต |
| **AC10** | `setting` มาจาก engine encoder ไม่ใช่สร้าง/เดาโดย consumer | ตรวจ setting record ว่าเกิดจาก WP6/WP7 analysis และ resolve ผ่าน registry |
| **AC11** | `setting + timeline` decode กลับ weights ได้ตาม error policy (lossless exact หรือ declared lossy) และไม่ต้องมีต้นฉบับตอน decode | independent codec oracle; byte/dtype compare; error/miss metric; standalone test แยกจาก raw; mutation test |
| **AC12** | Size gate ≤ 1.20× raw รวม overhead และรายงาน error/miss ของ Engine2 | รายงาน S1/S2/raw; standalone decode; Engine2 เล็กลงแต่ error/miss ต้องวัด; ถ้าเกิน 1.20× หรือ decode ต้องพึ่ง raw ถือว่าตกเกณฑ์ |
| **AC13** | LCC registration ใช้ index-based key และ unique | sweep/fixture ครบทุก coordinate/box; 0 collision; ไม่ใช้ value-bucket เป็น address |

---

## 9. Risks & mitigations

| ความเสี่ยง | ผลกระทบ | Mitigation |
|---|---|---|
| สับสน `short_ref` กับ generation RNG seed | ทีมสร้างคนละ semantics | glossary + naming rule + review ผ่าน D1 |
| Registry version drift ระหว่าง CPU/GPU | resolve ผิดชุด/ผิดข้อมูล | version/snapshot in key; mismatch = error |
| Bridge ยังมี CPU copy (`load_pack_tensor`/`gs_dest_memcpy`) | ไม่บรรลุ “ไม่ย้าย payload ผ่าน CPU” | instrument; แยก hit path; Code review checklist |
| GPU อ่าน host mmap โดยตรงไม่ได้ | ต้องมี staging/transport | กำหนด memory view policy; วัด transfer จริง; ห้าม overclaim |
| กล่องว่างคืน zeros | ปลายทางเข้าใจผิดว่ามีข้อมูล | written=false → explicit miss; negative tests |
| นำ silk-screen block-level เก่ากลับมา | ทำงานซ้ำที่ถูกปิดแล้ว | prior-art section + scope guard |
| Shared files ชนกัน (`Makefile`, bridge) | merge conflict/ผิดเส้นทาง | WP5 เป็นผู้เดียวแตะ production หลัง freeze |
| Taskboard/เอกสารสถานะ drift | ทีมเข้าใจ situation ไม่ตรงกัน | ใช้ docs + board snapshot; lead update handoff only at session end |
| นับ two-process/CPU probe ว่าเป็น GPU proof | หลักฐานหลอก | Gate G2 แยก GPU proof ชัด |
| two-pass peak attenuation/wavelet ใหม่อาจไม่ทำให้เล็กลงกว่า raw | ลงทุนแล้วไม่ได้ผล / overclaim | size gate ≤1.20× และ Engine2 expected smaller; วัดก่อนอ้าง |
| attenuation/quantization ทำให้ lossy | สร้าง weights ไม่ตรงต้นฉบับ | flags/rate ต้องเก็บพอสำหรับ exact; lossy แยกและต้องขออนุมัติ |
| Engine2 เล็กลงแต่ error/miss สูงกว่า | คุณภาพข้อมูลลดลง / decode พลาด | วัด error/miss; integrity/error detection; ระบุ lossless/lossy mode; fallback/error policy |
| ใช้ LCC value-bucket เป็น address | หลาย weight ชน slot เดียว | ใช้ `LCKey` index-based + collision test |
| `setting`/`timeline` ถูกตีความเป็น prompt/TIDX | ทีมสื่อสารคนละความหมาย | glossary + D7 + ใช้ชื่อ `codec setting`/`codec timeline` |

---

## 10. โมเดลการทำงานของทีม

- แจกงานตาม [SHORTREF-WORK-PACKAGES-2027-01-01.md](SHORTREF-WORK-PACKAGES-2027-01-01.md)
- ช่วงแรก: ทุกทีมทำงานใน `experiments/shortref-2027-01-01/` แยกโฟลเดอร์
- **ห้ามทีมแตะไฟล์ production ร่วมกัน**; WP5 เป็นผู้เดียวที่แตะ consumer/`Makefile` หลัง Gate G2 และ owner อนุมัติ
- ห้าม promote เป็น `core/` จนกว่าจะมี consumer จริงและผ่าน wiring gate
- ทุก WP ส่งหลักฐาน: ไฟล์, คำสั่งรัน, ผลลัพธ์, failure/mutation test
- บอร์ดงาน `127.0.0.1:8390` ณ 2027-01-01 ยังไม่ตอบ; ให้ tech lead ตรวจสถานะอีกครั้งก่อน dispatch และใช้ offline fallback/claims ตาม `.agents/rules.md`
- เอกสาร `HANDOFF-CURRENT.md` ให้ tech lead อัปเดตตอนปิด session เท่านั้น เพื่อลด conflict

---

## 11. Definition of Done — ระดับโครงการ

จะเรียกว่า “ถึงจุดที่ต้องการ” ได้เมื่อ:

1. มี contract/registry/version ที่ freeze และทั้งสองฝั่งใช้ร่วมกัน
2. มี real consumer (GPU-side) ที่รับ descriptor-only แล้ว resolve ข้อมูลเดิมได้
3. AC1–AC13 ผ่านทั้งหมด พร้อม independent oracle และ mutation check
4. Hit path ไม่มี generative/training/model sampling; การ decode representation ที่มีอยู่ต้อง deterministic byte-exact และไม่มี payload bytes ถูกส่งมากับ descriptor
5. ข้อมูลที่ต้องใช้มีอยู่และเข้าถึงได้จริง; miss ถูกจัดการอย่างชัดเจน
6. integration อยู่ในเส้นทางจริง ไม่ใช่ island; wiring checklist และ handoff อัปเดตแล้ว
7. รายงาน metrics แยก control bytes vs data movement อย่างตรงไปตรงมา
8. Track E: setting/timeline ถูกสร้างจาก engine encoder, decode ได้ตาม error policy ตาม AC11, ไม่ต้องมีต้นฉบับตอน decode, ผ่าน size gate ≤1.20×/AC12/AC13 และรายงาน error/miss ของ Engine2

---

## Appendix A — ประโยคสั้นสำหรับสื่อสารกับทีม

> “ระบบนี้ไม่ได้สร้างข้อมูล มันแค่ช่วยบอกว่า reference สั้น ๆ นี้ชี้ไปข้อมูลเดิมที่ไหนในกล่องไหน แล้วให้อีกฝั่งไปหยิบข้อมูลนั้นมาโดยไม่ต้อง generate ใหม่”

> “`setting` เกิดจาก engine วิเคราะห์ weights ที่มีอยู่แล้ว (LCC registration + epicycle two-pass + wavelet flags/attenuation + timeline); receiver ใช้ setting+timeline decode representation เดิมกลับมา ไม่ใช่สร้าง weights ใหม่”

ถ้าทีมใดกำลังจะเพิ่มโค้ดที่ทำให้เกิด content ใหม่ ให้หยุดและถามก่อนว่าเป็นงานสร้างข้อมูล (นอก scope) หรือเป็นเพียงการอ่าน/resolve ข้อมูลเดิม (ใน scope)
