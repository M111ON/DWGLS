# SHORTREF 2027-01-01 — experiment workspace

งานรอบแรกของ SHORTREF อยู่ที่นี่ทั้งหมดตาม work-package write scope; ยังไม่มีการแก้ `core/`, `tools/`, `Makefile` หรือ production consumer

เอกสารกลาง:

- [`../../docs/SHORTREF-DESIGN-2027-01-01.md`](../../docs/SHORTREF-DESIGN-2027-01-01.md)
- [`../../docs/SHORTREF-WORK-PACKAGES-2027-01-01.md`](../../docs/SHORTREF-WORK-PACKAGES-2027-01-01.md)

## สถานะที่ทำจริงในโฟลเดอร์นี้

| WP | สถานะ | ผลลัพธ์ |
|---|---|---|
| WP1 contract/registry | **done for experimental slice** | C header + 54 test checks (+1 fixture-write check) + 12 fixtures + synthetic store |
| WP2 selector/factor grouping | **done for experimental slice** | C selector + 26 checks; descriptor bytes เหมือนกันทุก profile |
| WP4 contract oracle | **partial done** | Python independent parser + 70 checks; ยังไม่ตรวจ pack/GGUF จริง |
| WP3 CPU file-backed resolver | **done for experimental slice** | `resolver/` 12 checks; real `tiny_diff.tesspack` 22 capos CRC ok, control 0.227%, resolve ~1 µs/box; GPU/memory-view path ยังไม่ทำ |
| WP5 integration | blocked | รอ G2 + E3 และ owner approval |
| WP6 Engine1 | not started | ต้องทำ two-pass epicycle/wavelet + size ledger |
| WP7 Engine2 | not started | รอ WP6 representation |
| WP8 codec verify | not started | รอ WP6/WP7 |
| WP9 dispatcher | not started | ต้องใช้ selector + resolver + benchmark จริง |
| WP10 shape research | **probe done (WP10)** | Python framework + 7 shapes + noise stress; see research-shapes/COMPARISON.md; รอ WP6 baseline สำหรับ promotion |

## แผนผังไฟล์

```text
shortref-2027-01-01/
├── README.md
├── contract/
│   ├── contract.md              # สเปก wire format + กฎ resolution
│   ├── README.md
│   ├── shortref_contract.h      # C11 encode/decode/registry (header-only)
│   ├── test_contract.c          # 66 checks + fixture writer mode (67)
│   ├── fixtures/                # descriptor/registry/store ตัวอย่าง
│   └── receipts/test_contract.txt
├── selector/
│   ├── selector.h               # canonical box ids + factor group spans
│   ├── test_selector.c          # 26 checks
│   └── receipts/test_selector.txt
└── verify/
    ├── REPORT.md                # ขอบเขตและผล WP4-contract
    ├── oracle_contract.py       # Python parser อิสระ
    └── receipts/oracle_contract.txt
```

## รันตรวจทั้งหมดจาก repo root

```powershell
# WP1
gcc -std=c11 -Wall -Wextra -Wpedantic -Werror `
  -Iexperiments/shortref-2027-01-01/contract `
  experiments/shortref-2027-01-01/contract/test_contract.c `
  -o build/test_shortref_contract.exe

.\build\test_shortref_contract.exe
.\build\test_shortref_contract.exe --write-fixtures `
  experiments/shortref-2027-01-01/contract/fixtures

# WP2
gcc -std=c11 -Wall -Wextra -Wpedantic -Werror `
  -Iexperiments/shortref-2027-01-01/contract `
  -Iexperiments/shortref-2027-01-01/selector `
  experiments/shortref-2027-01-01/selector/test_selector.c `
  -o build/test_shortref_selector.exe

.\build\test_shortref_selector.exe

# WP4-contract oracle
python experiments/shortref-2027-01-01/verify/oracle_contract.py
```

ผลล่าสุด:

```text
WP1 C contract normal: 66 checks, 0 failures
WP1 fixture writer:    67 checks, 0 failures (66 + fixture write)
WP2 selector:          26 checks, 0 failures
WP4 Python:            70 checks, 0 failures
```

## สิ่งที่พิสูจน์แล้ว

- descriptor เป็น control message ล้วน: ความยาวตรงกับ header+box ids และ bytes ต่อท้ายถูกปฏิเสธ
- registry version/engine fingerprint เป็นส่วนหนึ่งของ key; drift ถูกปฏิเสธ
- กล่องว่าง (`written=false`) คืน `EMPTY` ไม่คืน zeros เงียบ ๆ
- key ซ้ำ, box เกิน capacity, magic/version ผิด, registry checksum เสีย ถูกปฏิเสธ
- registry canonical order ทำให้ insertion order ต่างกันได้ bytes เดียวกัน
- factor `2:3` และ `4:3` เปลี่ยน group spans แต่ไม่เปลี่ยน canonical `box_ids` หรือ descriptor bytes
- locator ชี้ไปยัง synthetic `box_store.bin` และ Python oracle ตรวจ bytes/checksum ได้ตรงทุกช่วง

## สิ่งที่ยังไม่ได้พิสูจน์ (ห้าม overclaim)

- ยังไม่ได้อ่าน `.tesspack`/GGUF จริง; ตอนนี้เป็น synthetic store
- ยังไม่มี GPU consumer หรือ CPU→GPU transfer measurement
- ยังไม่มี generation-call counter แบบ end-to-end
- ยังไม่มี Engine1/Engine2, wavelet/epicycle, timeline หรือ size gate `S <= 1.20× raw`
- ยังไม่มี production consumer และยังไม่ได้ wire เข้า `tesspack_bridge`/server
- D1–D3 ยังเป็น proposed defaults; ต้องรอ WP0/owner decision ก่อน freeze production ABI

## ทางถัดไปที่เล็กที่สุด

1. เลือก `.tesspack` ขนาดเล็กหรือ pack fixture ที่มีอยู่ แล้วให้ WP4 เขียน independent pack oracle
2. WP3 ทำ CPU file-backed resolver ก่อน GPU: descriptor -> registry -> อ่านช่วง bytes จาก pack/store -> compare กับ pack reader
3. วัด descriptor/registry/control bytes เทียบ payload bytes และ resolve latency (AC8)
4. หลัง CPU path เขียว ค่อยทำ GPU/memory-view path และ WP9 dispatcher
5. WP6 เริ่มจาก codec fixture แยก โดยไม่ผูกกับ resolver จนกว่า setting schema จะนิ่ง
