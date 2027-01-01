# SHORTREF WP1 — Descriptor/Registry Contract (Experimental v0.1)

Date: 2027-01-01
Status: **EXPERIMENT DRAFT** — อยู่ใน `experiments/` เท่านั้น ยังไม่ใช่ production ABI และยังไม่แตะ `core/`, `tools/`, `Makefile`, หรือ `.tesspack` format

## 1. Prior-art / wiring verdict

**Verdict: `new` (experiment layer only).**

- `grep` ใน `core/` และ `tools/` ไม่พบ `short_ref`, `box_id`, `factor_profile`, `selector_plan` หรือ registry mapping ตามความหมายของ SHORTREF
- `core/bub_hyper_request.h:32` มี `BubRequest` 16 B จริง แต่เป็น geometric bottom-up/hyper-jump request สำหรับ reconstruction ไม่ใช่ control-plane registry locator; ใช้เป็นแรงบันดาลใจเรื่องข้อความสั้นเท่านั้น
- ของเดิมที่จะ reuse ใน WP3/WP5 คือ `.tesspack` capo/header/CRC, mmap/demand-fill reader และ `tesspack_bridge` — ไม่ใช่ descriptor/registry ตัวนี้
- ไม่มี consumer production ใน WP1; consumer แรกตาม owner decision D4 คือ job dispatcher (WP9/WP5) ดังนั้นสัญญานี้จึงอยู่ใน experiment ก่อนตาม wiring gate

## 2. Proposed defaults ที่ใช้ในร่างนี้

ใช้ค่า default ที่ design doc อนุญาตให้ร่างได้ แต่**ยังไม่ freeze production contract** จนกว่า owner/tech lead จะยืนยัน WP0:

| Decision | ค่าที่ใช้ใน experiment |
|---|---|
| D1 `short_ref` | `u64` opaque handle ออกตอนลงทะเบียน ไม่ใช่ generation seed |
| D2 `box_id` | `u32` หนึ่ง capo/box ต่อหนึ่ง id |
| D3 registry | binary sidecar `*.srefreg` ใน experiment |
| D5 snapshot | snapshot เดียว ไม่มี delta/time travel |
| D6 factor | grouping-only; canonical `box_ids` เหมือนกันทุก profile |
| D7 setting/timeline | locator มี `setting_ref`/`timeline_ref`; ยังไม่มี encoder |
| D8 size gate | ยังไม่วัดใน WP1; WP6–WP8 เป็นผู้รับผิดชอบ |

## 3. Descriptor wire format (`*.srefd`)

ทุก integer เป็น little-endian และ encode/decode ผ่านฟังก์ชันใน `shortref_contract.h` เท่านั้น ห้าม cast buffer เป็น struct

| Offset | Size | Field | ความหมาย |
|---:|---:|---|---|
| 0 | 4 | `magic` | `SREF` = bytes `53 52 45 46` |
| 4 | 2 | `contract_version` | `1` |
| 6 | 2 | `header_size` | `76` |
| 8 | 4 | `total_len` | `76 + 4*box_count` |
| 12 | 4 | `registry_version` | กัน registry drift |
| 16 | 8 | `snapshot_id` | snapshot ของ registry |
| 24 | 16 | `engine_fingerprint` | engine/model/format fingerprint |
| 40 | 8 | `short_ref` | opaque reference/key |
| 48 | 4 | `box_count` | จำนวน box ids |
| 52 | 8 | `request_id` | trace id เท่านั้น |
| 60 | 8 | `expected_len` | optional diagnostic |
| 68 | 8 | `expected_checksum` | optional diagnostic |
| 76 | `4*n` | `box_ids[]` | `u32` little-endian |

**ไม่มี field payload** และ decoder ต้องการ `message_len == total_len` พอดี ดังนั้น bytes ที่ต่อท้าย descriptor จะถูกปฏิเสธด้วย `SREF_E_LENGTH` — นี่คือการบังคับ I3 (control plane only) ระดับ wire framing

Descriptor size:

```text
descriptor_bytes = 76 + 4 * box_count
```

ตัวอย่าง fixture: 1 box = 80 B, 2 boxes = 84 B, 3 boxes = 88 B

## 4. Registry wire format (`*.srefreg`)

### Header — 64 bytes

| Offset | Size | Field |
|---:|---:|---|
| 0 | 4 | magic `SREG` |
| 4 | 2 | format version = 1 |
| 6 | 2 | header size = 64 |
| 8 | 4 | total length |
| 12 | 4 | record count |
| 16 | 4 | registry version |
| 20 | 8 | snapshot id |
| 28 | 16 | engine fingerprint |
| 44 | 4 | default source id |
| 48 | 4 | box capacity |
| 52 | 4 | record bytes = `96*count` |
| 56 | 8 | reserved zero |

### Record — 96 bytes

| Offset | Size | Field |
|---:|---:|---|
| 0 | 8 | `short_ref` |
| 8 | 4 | `box_id` |
| 12 | 4 | `source_id` |
| 16 | 4 | `capo_index` |
| 20 | 2 | `encoding` (`0=raw`, `1=wavelet_setting`, `2=timeline_setting`) |
| 22 | 2 | `codec_version` |
| 24 | 4 | `view_id` |
| 28 | 4 | `flags`; bit0 = `written`; bits 1–31 reserved zero in v1 |
| 32 | 8 | `byte_offset` |
| 40 | 8 | `byte_length` |
| 48 | 8 | `setting_ref` |
| 56 | 8 | `timeline_ref` |
| 64 | 8 | `content_checksum` (CRC-64/ECMA-182 ของข้อมูลใน box store, พารามิเตอร์เดียวกับ `tess_crc64`) |
| 72 | 4 | `dtype` |
| 76 | 4 | `format` |
| 80 | 8 | reserved zero |
| 88 | 8 | reserved zero |

Trailer 8 bytes คือ CRC-64/ECMA-182 (non-reflected, init/xorout = all-ones, poly `0x42F0E1EBA9EA3693` — พารามิเตอร์เดียวกับ `tess_crc64` ใน `.tess` container) ของ header+records (ไม่รวม trailer) ค่า check มาตรฐาน: CRC-64 ของ `"123456789"` = `0x62EC59E3F1A4F00A`

กฎ semantic ของ record ใน v1:

- `encoding` ต้องอยู่ใน `{0,1,2}`
- `flags` มีได้เฉพาะ bit0 (`written`); reserved bits ต้องเป็นศูนย์
- record ที่ `written=1` ต้องมี `byte_length > 0` และ offset+length ไม่ overflow
- raw (`encoding=0`) ต้องไม่มี codec/setting/timeline refs
- encoded (`encoding=1/2`) ต้องมี `codec_version != 0` และ `setting_ref != 0`; wavelet (`encoding=1`) ต้องมี `timeline_ref == 0`; timeline (`encoding=2`) ต้องมี `timeline_ref != 0`
- record ที่ `written=0` เก็บได้เฉพาะ identity/source/capo; `codec_version`, `view_id`, offset, length, refs และ content checksum ต้องเป็นศูนย์
- reserved u64 ใน header (@56) และท้าย record (@80, @88) ต้องเป็นศูนย์; `source_id` ของทุก record ต้องตรงกับ header
- descriptor ต้องมี `box_count` อย่างน้อย 1

Registry records ถูก canonicalize ให้เรียงตาม `(short_ref, box_id)` และห้าม key ซ้ำ การ encode สองครั้งจาก insertion order ต่างกันจึงได้ bytes เหมือนกัน

## 5. Resolution rules

```text
descriptor bytes
  -> decode + exact-length/version checks
  -> registry decode + registry checksum/semantic checks
  -> compare descriptor.registry_version == registry.registry_version
  -> compare descriptor.snapshot_id == registry.snapshot_id  (ไม่ตรง -> SREF_E_SNAPSHOT)
  -> compare engine_fingerprint
  -> box_id < registry.capacity
  -> find (short_ref, box_id)
       not found                 -> SREF_E_NOT_FOUND
       box_id out of capacity    -> SREF_E_RANGE
       record written == false   -> SREF_E_EMPTY
       found + written           -> sref_locator
```

ไม่มี fallback เป็น zero bytes และไม่มี path ที่สร้าง content ขึ้นมาใหม่ใน WP1

## 6. Fixture set

สร้างโดย `test_contract.c --write-fixtures` ใน `fixtures/`:

| File | Size | Expected |
|---|---:|---|
| `box_store.bin` | 12416 | deterministic synthetic store, byte `i = (i*73+17) & 0xFF` |
| `registry.srefreg` | 456 | 4 records: raw box10, empty box11, wavelet box12, timeline box20 |
| `hit.srefd` | 80 | key `(1001, box10)` |
| `multi_hit.srefd` | 84 | boxes `[10,12]` |
| `miss_empty.srefd` | 80 | box11 ที่ `written=false` |
| `miss_unknown_ref.srefd` | 80 | `short_ref=9999` |
| `out_of_range.srefd` | 80 | box9999 เกิน capacity128 |
| `bad_contract_version.srefd` | 80 | contract version ถูกแก้เป็น99 |
| `wrong_registry_version.srefd` | 80 | descriptor registry version=99 |
| `wrong_engine.srefd` | 80 | engine fingerprint ไม่ตรง |
| `trailing_payload.srefd` | 96 | descriptor ถูกต่อ payload 16 B; ต้องถูกปฏิเสธ |
| `registry_bad_checksum.srefreg` | 456 | แก้ record byte โดยไม่แก้ CRC |
| `registry_wrong_version.srefreg` | 456 | registry version=43, CRC ถูกต้อง |

`content_checksum` ของ record ที่ written ทุกอันเป็น CRC-64/ECMA-182 ของช่วง bytes จริงใน `box_store.bin`

## 7. Receipts

คำสั่งจาก repo root:

```powershell
gcc -std=c11 -Wall -Wextra -Wpedantic -Werror `
  -Iexperiments/shortref-2027-01-01/contract `
  experiments/shortref-2027-01-01/contract/test_contract.c `
  -o build/test_shortref_contract.exe

.\build\test_shortref_contract.exe
.\build\test_shortref_contract.exe --write-fixtures `
  experiments/shortref-2027-01-01/contract/fixtures

python experiments/shortref-2027-01-01/verify/oracle_contract.py
```

ผลล่าสุด:

- C contract test (normal mode): **66 checks, 0 failures** — receipt: `receipts/test_contract.txt`
- C fixture-writer mode: **67 checks, 0 failures** (66 test checks + one fixture-write check) — receipt: `receipts/test_contract_fixture_write.txt`
- Independent Python oracle: **70 checks, 0 failures** — receipt: `../verify/receipts/oracle_contract.txt`
- Selector WP2: **26 checks, 0 failures** — receipt: `../selector/receipts/test_selector.txt`

Mutation evidence:

1. แก้ byte ใน registry record โดยไม่แก้ CRC -> C decoder คืน `SREF_E_CHECKSUM`
2. Python oracle แก้ locator offset แล้วคำนวณ registry CRC ใหม่ -> registry parse ผ่าน แต่ expected table อิสระจับความต่างและ resolution ชี้ไป offset ที่ถูกแก้ (แสดงว่า oracle ไม่ได้ใช้ resolver เป็น expected)
3. ต่อ payload หลัง descriptor -> exact-length framing ปฏิเสธ
4. key ซ้ำ / encoding ไม่รู้จัก / box เกิน capacity / version/engine mismatch ถูกปฏิเสธทั้งหมด
5. แม้ registry CRC ถูกต้อง แต่ reserved flag bit หรือ locator/checksum ที่ไม่ใช่ศูนย์บน empty record จะถูกปฏิเสธด้วย `SREF_E_REGISTRY` / Python `REGISTRY` ทั้งสองฝั่ง

## 8. ขอบเขตที่ยังไม่พิสูจน์

- นี่คือ **protocol + synthetic byte store** เท่านั้น ยังไม่ใช่ `.tesspack`/GGUF จริง และยังไม่ใช่ GPU consumer
- AC2 ผ่านกับ `box_store.bin` synthetic; ยังต้องทำ independent oracle กับ pack จริงใน WP3/WP4
- AC3 generation-call counter ยังไม่มี consumer ให้ instrument; สัญญานี้ไม่มี generation API แต่ยังไม่ใช่ end-to-end proof
- AC5 มี C writer + Python reader คนละ process/ภาษาอ่าน fixture เดียวกัน แต่ยังไม่มี cross-device/GPU
- AC8 วัดได้เฉพาะ descriptor/registry bytes; ยังไม่มี transfer bytes หรือ resolve latency
- AC9–AC13 เป็นงาน WP5/WP6/WP7/WP8
- ยังไม่มี production wiring และไม่ได้แก้ไฟล์นอก `experiments/shortref-2027-01-01/` ยกเว้น claim block ใน handoff ที่ทำผ่าน `tools/handoff.py`
