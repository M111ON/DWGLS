# SHORTREF WORK PACKAGES — แผ่นแจกงานให้ทีม

> **Status:** DRAFT v0.3 — 2027-01-01 · ใช้คู่กับ [SHORTREF-DESIGN-2027-01-01.md](SHORTREF-DESIGN-2027-01-01.md)
>
> **v0.3:** บันทึก D4 = job dispatcher (CPU/GPU/RAM-disk) จึงเพิ่ม WP9 Team Dispatch; D7 = setting/timeline เป็น artifact ใหม่ของ carving engine; D8 = size ≤1.20× raw, standalone decode, Engine2 เล็กลงแต่ error/miss สูงกว่า; เพิ่ม WP10 research shape-agnostic carving
>
> **ชื่อทีมเป็นบทบาท ไม่ใช่ชื่อบุคคล:** Project Owner, Tech Lead, Team Contract, Team Control, Team GPU, Team Verify, Team Integration, Team Epicycle, Team Timeline, Team Codec Verify — owner/tech lead เติมชื่อจริงและ task board id ตอน dispatch
>
> **กฎเหล็ก:** งานรอบนี้คือ retrieve/decode representation ของข้อมูลเดิมด้วย `(short_ref, box_id)`/`setting+timeline` เท่านั้น — ไม่มี generative model/sampler/การสร้าง content ใหม่

---

## 1. วิธีใช้เอกสารนี้

1. Tech lead ตรวจ environment และสถานะ taskboard ล่าสุดก่อน dispatch
2. Owner/Tech Lead ทำงาน WP0 ให้จบก่อน หรือมอบหมาย proposed default ให้ทีมเริ่มได้
3. แต่ละทีมรับ **one WP** และสร้างงานบน taskboard (ถ้าบอร์ดกลับมา); ถ้าบอร์ดยังไม่พร้อมใช้ offline fallback/claim ตาม `.agents/rules.md`
4. ทุกทีมอ่านเอกสารดีไซน์ + การ์ดของตัวเอง + ขอบเขตไฟล์ของตัวเอง
5. ห้ามแก้ไฟล์นอก write scope; ไฟล์ production ร่วมกันเป็นของ WP5 เท่านั้นหลัง Gate G2
6. รายงานผลด้วย evidence: ไฟล์, คำสั่งรัน, output, failure/mutation test, ข้อจำกัด

**สถานะบอร์ด ณ 2027-01-01:** `127.0.0.1:8390` ไม่ตอบรับ — tech lead ต้องเช็กอีกครั้งก่อนสร้าง task จริง

---

## 2. Work package summary

| WP | ทีม | ขนาด | พึ่งพา | Write scope หลัก | Deliverable |
|---|---|---|---|---|---|
| **WP0** | Project Owner + Tech Lead | S | — | `docs/SHORTREF-DECISIONS-2027-01-01.md` (new) | decision record + first-slice definition |
| **WP1** | Team Contract | M | WP0 (D1–D3) | `experiments/shortref-2027-01-01/contract/` | descriptor/registry contract + fixture |
| **WP2** | Team Control | S/M | WP1 contract v0.1 | `experiments/shortref-2027-01-01/selector/` | CPU selector/factor grouping + tests |
| **WP3** | Team GPU | L | WP1, WP0 D4 | `experiments/shortref-2027-01-01/resolver/` | GPU consumer/resolver + memory view + test |
| **WP4** | Team Verify | M | WP1 (contract), WP2/WP3 (final run) | `experiments/shortref-2027-01-01/verify/` | independent oracle + verification report |
| **WP5** | Team Integration | M | WP2, WP3, WP4, WP6, WP7, WP8, WP9, owner approval | `experiments/shortref-2027-01-01/e2e/`; production files named by D4 หลัง Gate G2/G3 | end-to-end slice + production wire + evidence |
| **WP6** | Team Epicycle | L | WP0 D7, WP1 schema | `experiments/shortref-2027-01-01/engine1/` | Engine 1 two-pass setting encoder + wavelet flags/attenuation + decoder + test |
| **WP7** | Team Timeline | L | WP6 representation, WP0 D8 | `experiments/shortref-2027-01-01/engine2/` | Engine 2 gear-coordinate timeline + renderer + size test |
| **WP8** | Team Codec Verify | M | WP6, WP7 (final run) | `experiments/shortref-2027-01-01/verify_codec/` | independent codec oracle + size gate report |
| **WP9** | Team Dispatch | L | WP1, WP2, WP3, WP4 | `experiments/shortref-2027-01-01/dispatch/` | job dispatcher ไป CPU/GPU/RAM-disk + latency/accuracy policy + tests |
| **WP10** | Research (shape) | M | WP6 baseline | `experiments/shortref-2027-01-01/research-shapes/` | shape-agnostic carving research + comparison report |

> ทุก WP ใหม่เริ่มที่ `status: not started`
> `write scope` เป็น advisory boundary ใน repo; ห้ามแก้ไฟล์ของ WP อื่นและห้ามแก้ `docs/HANDOFF-CURRENT.md` (tech lead เท่านั้น)

---

## 3. Critical path และ lane ที่เริ่มพร้อมกันได้

```text
WP0 (decisions / first slice / D7-D8)
  ├──► WP1 (contract + registry) ─► WP2 / WP3 / WP4 ─► G2 ───────────────┐
  │                         │ setting/timeline schema (D7)               │
  │                         ▼                                            ▼
  └──► WP6 (Engine 1) ─► WP7 (Engine 2) ─► WP8 (codec verify) ─► E3 ─► WP5
                                                                     (integration)
                                                                         ▲
                                     WP9 (job dispatcher: CPU/GPU/RAM-disk) ┘

WP10 (shape-agnostic research) ───────────────────────► report/decision (หลัง WP6 baseline)

เริ่มได้ทันทีหลังอ่าน docs:
- WP0: ยืนยัน D1–D3; D4/D7/D8 owner บันทึกแล้ว; เลือก first artifact และ dispatcher policy scope
- WP1: ร่าง contract ตาม proposed default
- WP4: เตรียม independent oracle อ่าน pack โดยตรง (ยังไม่ต้องรอ resolver)
- WP3: สำรวจ memory view/GPU backend ที่มีจริงและทำ feasibility note
- WP6: ร่าง formula/spec ของ coarse ring-count + dual-line peak attenuation และทำ fixture
- WP8: เตรียม codec oracle/size ledger (ไม่ต้องรอ encoder)
- WP9: สำรวจงานจริง/ข้อจำกัด CPU/GPU/RAM-disk และออกแบบ policy ตั้งแต่ต้น
- WP10: ตั้ง research framework เทียบ circle vs shape อื่น (เริ่มหลังมี WP6 baseline)
```

**Gate ที่ห้ามข้าม:**

- **G0:** WP0 decision record ครบ รวม D7/D8 (ก่อน freeze production contract)
- **G1:** WP1+WP4 พิสูจน์ single-box control path สำเร็จ
- **G2:** WP3 GPU proof + WP4 ผ่าน independent oracle
- **E0:** codec formula/spec + fixture + size metric ครบ
- **E1:** WP6 Engine 1 S1 ≤1.20× raw + standalone + decode ตาม error policy
- **E2:** WP7 Engine 2 S2 ≤1.20× raw + เล็กลงกว่า Engine1 + วัด error/miss + standalone
- **E3:** WP8 codec verification ผ่าน AC10–AC13
- **G3:** WP5 production integration กับ job dispatcher (WP9) ผ่าน AC1–AC13 + latency/accuracy evidence + ไม่ regression + รอทั้ง G2 และ E3

---

## 4. Work package cards

### WP0 — Decisions / first-slice freeze (Project Owner + Tech Lead)

**Goal:** ล็อกความหมายของ `short_ref`, `box_id`, registry location, consumer แรก และ setting/timeline binding ให้ทีมทำงานต่อได้โดยไม่เดา

**Inputs**
- [SHORTREF-DESIGN-2027-01-01.md](SHORTREF-DESIGN-2027-01-01.md) sections 1, 4, 6
- สถานะ repo/บอร์ดล่าสุด

**Deliverables**
- `docs/SHORTREF-DECISIONS-2027-01-01.md` บันทึก D1–D8: ตัวเลือกที่เลือก, เหตุผล, ผลกระทบต่อ WP (D4/D7/D8 owner ตอบแล้วใน v0.3)
- ระบุ **first-slice artifact:** pack/artifact ใด, capo/box ใด, engine fingerprint อะไร
- ระบุ **first consumer:** job dispatcher (CPU/GPU/RAM-disk) ตาม D4 และขอบเขต policy/latency/accuracy ที่ต้องพิสูจน์
- ระบุ **codec fixture:** 1 tensor/weight vector หรือ wavelet fixture พร้อม raw bytes สำหรับ oracle และตัววัดขนาด

**Acceptance**
- [ ] D1–D3 มีคำตอบชัด; D4/D7/D8 owner บันทึกแล้ว; D5–D6 ใช้ proposed default หรือระบุทางเลือกใหม่
- [ ] first consumer = job dispatcher มี scope ชัด (งานใด, policy ใด, ตัวชี้วัดความเร็ว/ความแม่น)
- [ ] ทุก WP รู้ว่าตัวเองถูก block หรือเริ่มได้
- [ ] ไม่มี production code change ใน WP นี้

**Out of scope:** implement resolver/GPU/selector; แก้ `.tesspack` format

**Write scope:** `docs/SHORTREF-DECISIONS-2027-01-01.md`

---

### WP1 — Contract & registry (Team Contract)

**Goal:** นิยาม “ข้อความควบคุม” และ “ทะเบียนชี้ทาง” ที่ทุกฝ่ายใช้ร่วมกัน โดยไม่ให้มี payload เจือปน

**Inputs**
- design หลัก §3–§5, §4.8 (invariants, descriptor, registry, Track E)
- WP0 decisions D1–D3, D7 (ระหว่างรอใช้ proposed default ได้)
- existing `.tesspack` header/capo metadata

**Deliverables**
- semantic contract ของ descriptor: field, type, required/optional, version, rejection rules
- mapping contract `(contract_version, engine_fingerprint, registry_version, short_ref, box_id) → BoxLocator`
- setting/timeline binding schema: `setting_ref`, `timeline_ref`, `codec_version`, `encoding`, decode/render contract (coordinate กับ WP0 D7/WP6)
- registry table/algorithm + builder/loader ใน experiment (ตาม D3)
- fixture: อย่างน้อย 1 hit, 1 miss (unwritten/empty), 1 invalid version, 1 out-of-range
- test สำหรับ canonicalization/validation (ไม่ใช่ e2e GPU test)

**Acceptance**
- [ ] descriptor ไม่มี payload field
- [ ] mapping deterministic และมี version
- [ ] setting/timeline refs ถูก resolve ผ่าน registry/store; descriptor ไม่ต้องแบก setting เต็ม
- [ ] hit/miss/bad-key/out-of-range มีผลชัดตาม contract
- [ ] fixture ใช้ได้กับ WP2/WP3/WP4
- [ ] เอกสาร contract ระบุสิ่งที่ยังเป็น decision อย่างตรงไปตรงมา

**Out of scope:** GPU/kernel, production bridge/Makefile, selector policy เต็มรูปแบบ

**Write scope:** `experiments/shortref-2027-01-01/contract/`

**Suggested files:** `contract.md`, `shortref_contract.h`, `registry_fixture.*`, `README.md`

---

### WP2 — CPU selector / factor grouping (Team Control)

**Goal:** รับคำขอที่ระบุ artifact/box แล้วสร้างรายการ `box_id[]` สำหรับ batch ตาม factor profile โดยไม่อ่านหรือส่ง payload

**Inputs**
- WP1 contract v0.1
- design §4.7 และ D6: factor profile เป็น grouping-only ใน MVP
- pack header/capacity metadata

**Deliverables**
- selector/fixture generator สำหรับ one-box และ multi-box
- rule การจัดกลุ่มตาม 2:3 และ 4:3 (grouping/scheduling เท่านั้น)
- checks: count/out-of-range/empty request/duplicate IDs
- tests ที่ยืนยันว่าคำขอเดียวกันให้ชุด `box_id` เดียวกันทั้งสอง factor profile

**Acceptance**
- [ ] selector ไม่แตะข้อมูล bytes/payload และไม่เรียก generator
- [ ] `box_ids` อยู่ภายใน capacity/header
- [ ] factor 2:3 และ 4:3 ให้ชุด canonical `box_id`/ผลลัพธ์ตรงกันสำหรับ fixture เดียวกัน
- [ ] มี trace/log ว่าไม่มีการอ่านข้อมูลจริงในขั้นเลือก

**Out of scope:** registry/resolver, GPU, production integration

**Write scope:** `experiments/shortref-2027-01-01/selector/`

**Suggested files:** `selector.*`, `selector_tests.*`, `README.md`

---

### WP3 — GPU resolver & memory view (Team GPU)

**Goal:** ให้ consumer รับ descriptor เท่านั้น แล้ว resolve/อ่านข้อมูลเดิมจากกล่องผ่าน memory view ที่กำหนด โดยไม่ generate

**Inputs**
- WP1 contract/registry + WP0 D4 (consumer/memory path)
- WP6/WP7 setting/timeline representation contract + renderer interface (สำหรับ encoded boxes)
- existing `.tesspack`, mmap/demand-fill, host-mapped/GPU buft paths
- WP4 oracle/fixture (เพื่อทดสอบ)

**Deliverables**
- resolver implementation: validate descriptor → registry lookup → bounds/version checks → read existing box
- decode/render handoff: ถ้า locator เป็น encoded representation ให้เรียก renderer ด้วย `setting + timeline` ที่ resolve ได้; ห้ามให้ consumer เดา setting เอง
- memory-view policy: GPU อ่านจากอะไร (host-mapped / staging / device-resident) และข้อจำกัด
- consumer adapter สำหรับ job dispatcher (CPU/GPU/RAM-disk) ตาม D4 — พิสูจน์ว่า dispatcher เรียก resolver/renderer ได้รวดเร็วและแม่นยำ
- hit/miss instrumentation ที่แยก `generation` ออกจาก `resolve` ชัดเจน
- benchmark: resolve latency และ bytes ที่เคลื่อนผ่านแต่ละเส้นทาง

**Acceptance**
- [ ] hit คืน bytes เดิมตรง oracle ทุกตำแหน่ง
- [ ] hit path ไม่เรียก generator/reconstructor
- [ ] encoded box decode path ใช้ setting/timeline จาก registry/renderer เดิม ไม่สร้าง setting ใหม่
- [ ] miss/empty/invalid/version mismatch ถูกปฏิเสธชัดเจน
- [ ] ระบุได้ว่า GPU อ่านข้อมูลจาก memory view ใด; มีตัวเลข transfer/resolve latency
- [ ] มี `G2` evidence ที่แยกจาก CPU stand-in

**Out of scope:** production bridge modification, changing pack format, full scheduler

**Write scope:** `experiments/shortref-2027-01-01/resolver/`

**Suggested files:** `resolver.*`, `memview.*`, `gpu_consumer.*`, `README.md`, `receipts/`

**ข้อควรระวัง:** อย่าใช้คำว่า “zero-copy” ถ้ายังมี copy/staging อยู่; ให้วัดและรายงานตามจริง

---

### WP4 — Independent verification (Team Verify)

**Goal:** พิสูจน์ว่า descriptor-only path คืนข้อมูลเดิมจริง ไม่สร้างใหม่ และจับ bug ได้เมื่อ implementation ผิด

**Inputs**
- WP1 contract/fixture
- existing pack reader/verifier หรือ independent parser
- WP2/WP3 implementation (สำหรับ final e2e; ห้ามใช้ implementation เป็น oracle)
- WP8 codec verification/oracle (สำหรับ final e2e ที่มี encoded representation)

**Deliverables**
- independent oracle อ่าน pack/artifact โดยตรง (ไม่ใช้ resolver implementation)
- verification script/report ครอบ AC1–AC8:
  - control bytes ไม่มี payload
  - hit byte-exact
  - generation_calls = 0
  - miss/empty/invalid/version mismatch
  - cross-process/device resolution
  - factor 2:3/4:3 equivalence
  - mutation check (แก้ mapping/resolver 1 จุด → test ต้องแดง)
  - metrics: descriptor bytes, payload bytes, transfer bytes, latency
- failure report ถ้า implementation ไม่ผ่าน (ระบุคำสั่ง/หลักฐาน)

**Acceptance**
- [ ] expected values มาจาก pack/oracle ไม่ใช่ resolver
- [ ] test สามารถ fail ได้จริง (demonstrated mutation)
- [ ] AC1–AC8 มีผล PASS/FAIL และ evidence
- [ ] ไม่แก้ implementation ของ WP1–WP3

**Out of scope:** implement production consumer/resolver

**Write scope:** `experiments/shortref-2027-01-01/verify/`

**Suggested files:** `oracle.*`, `verify_e2e.*`, `REPORT.md`, `receipts/`

---

### WP5 — Integration / production wire (Team Integration)

**Goal:** ต่อเส้นทางที่พิสูจน์แล้วเข้ากับ consumer จริงหนึ่งเส้นทาง โดยไม่มี island ใหม่และไม่ให้ CPU-side payload path หลงเหลือใน hit slice

**Inputs**
- WP2 selector, WP3 resolver, WP4 verification PASS, WP6/WP7/WP8 codec verification PASS (E3)
- WP0 D4 (consumer แรก) และ owner approval
- [WIRING-CHECKLIST-2026-12-07.md](WIRING-CHECKLIST-2026-12-07.md), `tesspack_bridge.c`/candidate consumer

**Deliverables**
- two-process e2e slice ใน `experiments/shortref-2027-01-01/e2e/` ก่อน (ถ้ายังไม่ทำ)
- production consumer ที่ระบุใน D4: **job dispatcher → CPU/GPU/RAM-disk** รับ descriptor-only path และเรียก resolver/renderer
- renderer/decoder handoff: encoded box ต้อง decode จาก setting+timeline ผ่าน renderer และคืน weights เดิม
- build/test target ใน `Makefile` และ test ที่เข้า group ตาม rules
- wiring checklist/handoff/evidence อัปเดตตามเจ้าของเอกสาร
- รายงานผล integration: old-path regression, AC9, bytes-transfer/latency

**Acceptance**
- [ ] consumer จริงเรียก resolver จาก descriptor; ไม่มี CPU-side payload copy ใน hit slice
- [ ] hit ไม่มี generative sampling; decode representation exact; AC1–AC13 ผ่าน
- [ ] relevant regression tests ผ่าน
- [ ] ไม่มี header/tool ใหม่เป็น island; มี consumer ชัด
- [ ] เอกสารและ taskboard/handoff ตรงกับของที่ทำจริง

**Out of scope:** full model speedup, replacing llama.cpp, pack format change, all-device scheduler

**Write scope (conditional — freeze หลัง D4):**
- ช่วง experiment: `experiments/shortref-2027-01-01/e2e/`
- production: consumer ที่ D4 ระบุ + `Makefile` + tests ที่เกี่ยวข้อง
- **ห้ามแตะ** `docs/HANDOFF-CURRENT.md` (Tech Lead เท่านั้น) และห้ามแก้ไฟล์ของ WP อื่น

---

### WP6 — Engine 1: LCC registration + epicycle two-pass setting (Team Epicycle)

**Goal:** เปลี่ยน weights ที่มีอยู่แล้วให้เป็น representation ที่มี `setting` ระบุจำนวนวง/flags/attenuation และ decode กลับได้ exact; ห้ามสร้าง content ใหม่

**Inputs**
- design §4.8, invariants I10–I13, decisions D7–D8
- `core/tess_lettercube.h` (index-based `LCKey`/bijection), `core/geo_epicycle_chain.h` (baseline)
- WP0 codec fixture + independent oracle (WP8 เตรียมได้)

**Deliverables**
- spec/formula ที่ implement ได้ของ:
  - LCC registration (index-based key, 0 collision)
  - coarse pass: ประเมินจำนวน recursive circles
  - actual pass: dual-line (normal + peak-taming) พร้อม peak flags/attenuation rate
  - coordinate collapse: multi-dim → หนึ่งชุดข้อมูล + inverse
  - wavelet encode/decode + deterministic renderer
- setting record schema stable พอให้ WP1 binding/WP3 consumer ใช้:
  `codec_version`, `ring_count`, `peak_flags`, `attenuation_rate`, `coord_projection`, `timeline_ref?`, `source_fingerprint?`
- implementation + unit tests + fixture tests (exact, collision, invalid, non-fixture)
- size ledger `S1` เทียบ raw weight bytes (รวม setting/flags/metadata ทั้งหมด); acceptance `S1 ≤ 1.20× raw`
- decode error/miss policy และ standalone decode result (ไม่พึ่งต้นฉบับ)
- failure report ถ้า `S1 > 1.20× raw` — ตาม D8 ตกเกณฑ์; ห้ามอ้างว่าประหยัด

**Acceptance**
- [ ] LCC key sweep ครบและ 0 collision; ไม่ใช้ `lc_weight_to_slot` เป็น unique address
- [ ] `decode(setting, wavelet)` คืน weights เดิมทุกตำแหน่ง (byte/dtype exact)
- [ ] two-pass ทำตาม spec: coarse กำหนด ring count, actual มีสองเส้นและบันทึก peak flags/attenuation
- [ ] `S1 ≤ 1.20× raw` รวม overhead ทั้งหมด; decode ได้โดยไม่ต้องมีต้นฉบับ; รายงาน error/miss
- [ ] ไม่มี generative sampling/training; decoder เป็น deterministic decode
- [ ] mutation test: แก้ mapping/setting 1 จุด → test ต้องแดง

**Out of scope:** GPU kernel, production bridge/Makefile, Engine 2 timeline, full model performance

**Write scope:** `experiments/shortref-2027-01-01/engine1/`

**Suggested files:** `SETTING-SPEC.md`, `engine1_encoder.*`, `engine1_decoder.*`, `setting_record.*`, `SIZE-LEDGER.md`, `receipts/`

---

### WP7 — Engine 2: gear-coordinate timeline + renderer (Team Timeline)

**Goal:** เมื่อ Engine 1 ยังไม่เล็กลง/ใหญ่เกินไป ให้บันทึกพิกัดทุกเฟืองลง timeline คล้าย video recording และ render `setting + timeline` กลับเป็น weights เดิม

**Inputs**
- WP6 representation + setting record + renderer interface
- WP0 D8 size gate
- existing timeline concepts (KIS/TIDX) เพื่อ reuse แนวคิด โดยไม่ปนความหมาย — timeline นี้เป็น **codec timeline** แยกจาก TIDX/time_t

**Deliverables**
- spec/format ของ gear timeline (frames/ticks, gear coordinates, compression of coordinates ถ้ามี)
- timeline builder จาก epicycle gear coordinates
- renderer: `setting + timeline` → wavelet lines → weights เดิม (deterministic)
- size ledger `S2` = S1 + timeline + metadata เทียบ raw; acceptance `S2 ≤ 1.20× raw` และเล็กลงกว่า Engine1
- error/miss ledger ของ Engine2 (owner: เล็กลงแต่ error/miss สูงกว่า) + integrity/error detection
- tests: roundtrip exact, timeline determinism, missing/corrupt timeline → explicit error
- decode cost benchmark

**Acceptance**
- [ ] `decode(setting, timeline)` คืน weights เดิมทุกตำแหน่ง
- [ ] timeline deterministic และ resolution ตรงกับ WP6 interface
- [ ] Engine2 เล็กลงกว่า Engine1 และ `S2 ≤ 1.20× raw` รวม overhead ทั้งหมด; decode standalone
- [ ] error/miss ถูกวัดและรายงาน; มี integrity/error handling ชัดเจน
- [ ] ไม่เรียก generative sampler
- [ ] ระบุชัดว่า timeline นี้ไม่ใช่ TIDX/time_t

**Out of scope:** modify pack format/TIDX, production serve, all-model speedup, multi-device transport

**Write scope:** `experiments/shortref-2027-01-01/engine2/`

**Suggested files:** `TIMELINE-SPEC.md`, `gear_timeline.*`, `renderer.*`, `SIZE-LEDGER.md`, `receipts/`

---

### WP8 — Independent codec verification (Team Codec Verify)

**Goal:** ตรวจ representation/decoder ของ WP6–WP7 ด้วย oracle แยก, size accounting ≤1.20× และ standalone decode, error/miss ledger และ mutation test; ไม่ใช้ implementation เป็น oracle

**Inputs**
- WP6/WP7 representation, setting schema, fixtures
- original raw weights/artifact (independent oracle)
- D8 size gate rule

**Deliverables**
- independent codec oracle: decode/verify กับ raw weights โดยตรง
- verification matrix ครอบ AC10–AC13:
  - setting provenance/record completeness
  - exact roundtrip (raw/tensor, multi-dim, edge values)
  - size ledger S1/S2 ≤1.20× raw รวม metadata
  - standalone decode without raw source (raw ใช้เฉพาะ oracle)
  - Engine2 error/miss metric + integrity/error detection
  - LCC key bijection/no-collision
  - mutation check (encoder/decoder/setting/mapping)
  - negative tests: corrupt/missing timeline/setting, wrong version
- failure report/receipts

**Acceptance**
- [ ] expected values มาจาก raw/oracle ไม่ใช่ encoder/decoder
- [ ] AC10–AC13 PASS/FAIL มี evidence
- [ ] mutation demonstrated (แก้ 1 จุด → test แดง)
- [ ] ไม่แก้ implementation ของ WP6/WP7

**Out of scope:** implement encoder/decoder/timeline production

**Write scope:** `experiments/shortref-2027-01-01/verify_codec/`

**Suggested files:** `oracle_codec.*`, `verify_codec.*`, `SIZE-REPORT.md`, `receipts/`

---

### WP9 — Job dispatcher (Team Dispatch)

**Goal:** ออกแบบ/พิสูจน์ **ตัวจ่ายงาน** ที่ตัดสินใจอย่างรวดเร็วและแม่นยำว่าจะส่งงาน/กล่องใดไปให้ CPU, GPU หรือ RAM-disk (first consumer ตาม D4)

**Inputs**
- design §4.2/§4.7, D4, D6
- WP1 contract/registry, WP2 selector, WP3 resolver/memview
- benchmark harness/results ของ CPU/GPU/RAM-disk

**Deliverables**
- dispatcher policy spec: input features (box_count, bytes, device state, cache, priority), decision rule, fallback/error path
- implementation/probe ของ dispatcher ที่เลือกงานไป CPU/GPU/RAM-disk
- decision latency benchmark + accuracy/recall benchmark เทียบ reference policy/oracle
- tests: deterministic decision, no payload in control message, miss/backpressure handling, batch/factor cases
- routing receipts: decision → chosen device → resolver/renderer → output verify

**Acceptance**
- [ ] dispatcher เลือก CPU/GPU/RAM-disk ได้ตาม policy และ deterministic
- [ ] decision latency ผ่าน target ที่ตกลง (ต้องวัดเป็น ms/ไมโครวินาที และรายงาน)
- [ ] accuracy เทียบ oracle/reference policy ≥ target ที่ owner/TL กำหนด
- [ ] ไม่ส่ง payload ไปมากับ descriptor; ไม่เรียก generative sampling
- [ ] เหตุผลการตัดสินใจ inspectable (decision trace) และ test ได้

**Out of scope:** production bridge modification, policy สำหรับทุก workload, แทนที่ llama.cpp

**Write scope:** `experiments/shortref-2027-01-01/dispatch/`

**Suggested files:** `DISPATCH-POLICY.md`, `dispatcher.*`, `dispatch_tests.*`, `receipts/`

---

### WP10 — Shape-agnostic carving research (Research)

**Goal:** ตอบคำถาม owner: ถ้าไม่ใช้ circle/phasor ring เป็นหน่วยแกะสลัก ใช้รูปทรงอื่นอิสระได้แค่ไหน และเทียบกับ circle baseline อย่างไร

**Inputs**
- WP6 circle baseline (Engine1) + fixture
- D8 size/error policy

**Deliverables**
- candidate shape framework (polygon/Lissajous/spline/recursive tree/arbitrary basis) + parametrization
- prototyped encode/decode สำหรับอย่างน้อย 2 shape families เทียบกับ circle
- comparison report: S1/S2, error/miss, latency, determinism, complexity
- recommendation: shape ใดควรทำต่อ/ไม่คุ้ม

**Acceptance**
- [ ] เทียบกับ circle baseline ด้วย fixture เดียวกันและตัววัดเดียวกัน
- [ ] decode deterministic; error/lossy policy ชัด
- [ ] ไม่ promote เป็น production ก่อนผ่านผลทดสอบ/owner approval
- [ ] รายงานข้อจำกัดตรงไปตรงมา

**Out of scope:** production Engine1/2, pack format, GPU kernel

**Write scope:** `experiments/shortref-2027-01-01/research-shapes/`

**Suggested files:** `RESEARCH.md`, `shape_probe.*`, `COMPARISON.md`, `receipts/`

---

## 5. Shared-file ownership

| ไฟล์/พื้นที่ | เจ้าของ | กติกา |
|---|---|---|
| `experiments/shortref-2027-01-01/contract/` | WP1 | ทีมอื่นอ่านได้ ห้ามเขียน |
| `experiments/shortref-2027-01-01/selector/` | WP2 | WP1/WP3/WP4 อ่านได้ |
| `experiments/shortref-2027-01-01/resolver/` | WP3 | WP4 ใช้ทดสอบได้ |
| `experiments/shortref-2027-01-01/verify/` | WP4 | WP1–WP3 ห้ามแก้ |
| `experiments/shortref-2027-01-01/engine1/` | WP6 | WP7/WP8 อ่านได้ ห้ามเขียน |
| `experiments/shortref-2027-01-01/engine2/` | WP7 | WP8 ใช้ทดสอบได้ |
| `experiments/shortref-2027-01-01/verify_codec/` | WP8 | WP6/WP7 ห้ามแก้ |
| `experiments/shortref-2027-01-01/dispatch/` | WP9 | WP2/WP3/WP5 ใช้ผลได้ |
| `experiments/shortref-2027-01-01/research-shapes/` | WP10 | WP6 baseline อ่านได้ |
| `experiments/shortref-2027-01-01/e2e/` | WP5 | เริ่มหลัง G2/E3 และ owner approval |
| `Makefile` | WP5 | เฉพาะ WP5 หลัง D4 freeze |
| consumer production (D4) | WP5 | เฉพาะ WP5; ทีมอื่นห้ามแก้ |
| `docs/HANDOFF-CURRENT.md` | Tech Lead | อัปเดตตอนปิด session เท่านั้น |
| `docs/SHORTREF-*.md` | Project Owner/Tech Lead | ทีมส่งข้อเสนอผ่าน report; ไม่แก้เองโดยไม่ตกลง |
| taskboard 8390 | Tech Lead | ทีม claim card ของตัวเองหลังบอร์ดพร้อม |

---

## 6. Definition of Ready / Done

### Definition of Ready — ทีมเริ่มงานได้เมื่อ

- อ่าน design doc + WP card แล้ว
- รู้ write scope และไฟล์ที่ห้ามแตะ
- มี decision หรือ proposed default ที่จำเป็น
- มี artifact/fixture/consumer เบื้องต้น (สำหรับ WP3–WP10)
- รู้วิธีรายงาน evidence และ gate ที่เกี่ยวข้อง

### Definition of Done — WP หนึ่งงานเสร็จเมื่อ

- [ ] deliverable อยู่ใน write scope เท่านั้น
- [ ] มีคำสั่งรัน + output/ไฟล์อ้างอิง
- [ ] acceptance ของ WP ผ่านครบ
- [ ] failure/negative/mutation test ตามที่กำหนด
- [ ] ข้อจำกัด/สิ่งที่ยังไม่พิสูจน์ถูกเขียนชัด
- [ ] ไม่มีไฟล์ของทีมอื่นถูกแก้
- [ ] ส่ง handoff report ให้ tech lead

---

## 7. Status report format (ใช้ใน taskboard/แชท/PR)

```text
WP:
Team / Owner:
Status: not started | in progress | blocked | ready for review | done

Goal:
Done:
Evidence:
  - file:
  - command:
  - output/receipt:
Not done / limits:
Blockers or decisions needed:
Next:
```

---

## 8. Dispatch checklist สำหรับ Tech Lead

- [ ] ตรวจ `git status` และสถานะบอร์ดล่าสุด; อย่าแตะไฟล์ dirty ของ workstream อื่น
- [ ] สร้าง task board cards จาก WP0–WP10 เมื่อบอร์ดพร้อม; ใส่ write scope ใน card
- [ ] ระบุ owner/team ชื่อจริงสำหรับแต่ละ WP และ blocker ที่เกี่ยวข้อง
- [ ] ส่งลิงก์ design doc + work packages + WP card ให้ทีม
- [ ] เปิด WP0 decisions ก่อน; ถ้าจำเป็นให้ทีมใช้ proposed default และระบุว่า “ยังไม่ freeze”
- [ ] ตรวจว่า WP2–WP4, WP6–WP8, WP9–WP10 ไม่มีใครแก้ production/shared files
- [ ] ตั้ง gate review: G0 → G1 → G2 → E0 → E1 → E2 → E3 → G3
- [ ] หลัง WP5 ผ่าน ให้ Tech Lead อัปเดต `HANDOFF-CURRENT.md` และ wiring checklist
- [ ] ห้าม merge/commit ไฟล์นอก scope หรือเอกสารที่ยังไม่ review โดยไม่ได้รับอนุญาต

---

## 9. สรุปงานแรกที่ควรเริ่มทันทีหลัง owner อนุมัติ

1. **Owner + Tech Lead:** เขียน decision record (WP0) โดยยืนยัน D1–D3; D4/D7/D8 owner บันทึกแล้ว; เลือก first artifact
2. **Team Contract:** เริ่ม contract/registry fixture (WP1)
3. **Team Verify:** เริ่ม independent oracle และ test matrix (WP4) — ไม่ต้องรอ resolver
4. **Team Control:** ร่าง selector/factor grouping ตาม proposed default (WP2)
5. **Team GPU:** สำรวจ memory view/GPU consumer path และทำ feasibility note (WP3)
6. **Team Epicycle:** ร่าง formula/spec ของ coarse ring count + dual-line peak attenuation + LCC registration (WP6)
7. **Team Timeline:** ออกแบบ gear-coordinate timeline + renderer design (WP7) — เริ่มหลัง WP6 representation
8. **Team Codec Verify:** เตรียม codec oracle/size ledger (WP8) — ไม่ต้องรอ encoder
9. **Team Integration:** รอ G2 และ E3; เตรียมแผนต่อ consumer จริงไว้ก่อน (WP5)
10. **Team Dispatch:** เริ่มออกแบบ job dispatcher/decision policy + latency/accuracy targets (WP9)
11. **Research (shape):** เริ่มหลัง WP6 circle baseline พร้อม; เตรียม comparison framework (WP10)

> เป้าของรอบนี้ไม่ใช่ทำให้ทุกอย่างสมบูรณ์แบบ แต่คือพิสูจน์ slice เดียวที่เล็กที่สุดว่า **“ส่งเฉพาะ descriptor → ปลายทางไปหยิบข้อมูลเดิมได้จริง ไม่มีการสร้างใหม่”**
