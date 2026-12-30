# MOLAB-NEXT — finetune ที่ Molab แล้ว map เข้า container (เตรียมไว้ 2026-12-30)

สถานะ: **dataset พร้อมแล้ว รออย่างเดียวคือ Molab session** (URL ของ notebook ที่เปิดอยู่)

Dataset ชุดแรก (2026-12-30): export จาก magic-context `context.db` (active memories)
→ `finetune_data_magic.jsonl` ในโฟลเดอร์นี้: **3,027 แถว, 1.25 MB**
(ตัดแถวที่มีลักษณะ secret 66 แถว + ซ้ำ 78 แถวออก; ต่อแถว {"text","source","category"})
แหล่งขยายเพิ่มภายหลัง: memcore `D:\tools\memcore\fact_store.v2.sqlite3`
(exchange 25,020 + chatlog 30,976 — ดิบกว่า ต้องกรองก่อนใช้)

## เป้าหมาย

finetune โมเดลที่ Molab (RTX PRO 6000 96GB) → เอาโมเดลที่ tune แล้ว
map seed/address เข้า container ด้วย LCC → แจกแจงแผนที่การแตะ (touch-map)
ว่า tune แตะตรงไหนบ้าง เทียบ base แบบเดียวกับที่วัดใน session `ses_d3caaa…`
(GGUF byte-diff 8.78% / bf16 element-diff ต้องตั้งเกณฑ์ magnitude)

## ของที่มีแล้ว

- base: Qwen2.5-Coder-0.5B bf16 (`models/coder_base_bf16.safetensors` ในโฟลเดอร์นี้
  ฝั่งเครื่อง local; บน Molab โหลดจาก HF `Qwen/Qwen2.5-Coder-0.5B`)
- ตัววัด: `safetensors_diff.py` (numpy path + pure-python fallback verified
  เหมือนกันทุกบรรทัด, commit `adb04f4`) และ `gguf_diff.py`
- ตัวรันที่เตรียมไว้: `molab_lora_probe.py` (LoRA r16, target q/k/v/o/gate/up/down,
  บันทึก adapter + merged safetensors + sha256 ทุกไฟล์; ขาด peft จะพิมพ์คำสั่ง pip ให้)

## ยังขาดอย่างเดียว

1. **Molab sandbox URL ปัจจุบัน** — URL เป็น per-session เก็บในเครื่องนี้ไม่ได้
   (token อ่านจาก `%TEMP%\opencode\marimo_token.txt` ห้ามพิมพ์ออกมา)
   ทางเชื่อมเอง: เปิด notebook ในแท็บ Molab ของ OpenBot browser →
   เมนู marimo → Pair an agent → เอา token ไปรัน pair execute เอง
   (ไม่ต้องส่ง URL/token ในแชท) — เงื่อนไขคือ notebook เปิดอยู่และ login ไว้
2. dataset: มีชุดแรกแล้ว (`finetune_data_magic.jsonl`) ใช้รันได้เลย
   หรือ owner จะให้ชุดเฉพาะทางเพิ่มทีหลังก็ได้ (บรรทัดละ `{"text": "..."}`)

## วิธีรัน (เมื่อครบ 2 อย่าง)

ผ่าน marimo pair execute ตาม playbook ในเครื่อง
(`uvx marimo@latest pair execute --url <sb-*.sb.molab.run> --notebook <id>`)
อัปโหลด `molab_lora_probe.py` + dataset ขึ้น sandbox แล้วรัน:

```
python molab_lora_probe.py --data finetune_data.jsonl --steps 200
python safetensors_diff.py <base.safetensors> lora_out/merged/model.safetensors
```

จากนั้นเทียบ touch-map: tensor ไหนเปลี่ยนกี่ % (per-layer/per-role)
และค่อยเอา seed/address ของ merged model map เข้า container ผ่าน LCC
(`core/tess_lettercube.h` LCKey, consumer ใน `tools/geo_cube_serve.c`
โหมด `GEO_LCC_TAG=1` วัดแล้วที่ 290 tensors)

## ผลรันจริง 2026-12-30 (Molab, self-paired notebook `mytest`, RTX PRO 6000)

เชื่อมเองสำเร็จ: เปิดแท็บ Molab ที่มีอยู่ → Pair an agent (OpenCode tab)
→ Copy token → `marimo pair execute` ไฟล์ส่งผ่าน gzip+base64 เป็นไฟล์โค้ด
 (ห้ามส่งผ่าน stdin pipe ของ PowerShell — เพี้ยน; ใช้ `--file <path>` แทน)

- env: py3.13.11, torch 2.11.0+cu130, transformers มีอยู่แล้ว, peft ติดตั้งใน sandbox (rc=0)
- self-test ผ่านก่อนเทรนจริง (adapter 35.2MB + merged 988MB เซฟสำเร็จ;
  "failed" ตอน self-test คือ SystemExit(0) ของสคริปต์ใน kernel เท่านั้น)
- เทรนจริง: dataset 3,027 แถว, steps=200, loss step20 4.19 → step200 3.78
  (batch ทีละตัวอย่าง loss ผันตามปกติ), trainable 8,798,208 (1.75%)
- ไฟล์ผล: `lora_out/adapter_model.safetensors` sha256[:16]=`eb59f7ff152864ff`,
  `lora_out/merged/model.safetensors` 988,097,824B sha256[:16]=`52065d58b8b1bb19`
  (ไฟล์อยู่บน sandbox ของ notebook — sandbox หมดอายุหลัง idle 90 นาที
  ถ้าต้องการเก็บถาวรให้ดาวน์โหลดกลับเครื่องก่อนหมดอายุ)

### Touch-map (merged vs base bf16, `safetensors_diff.py` บน Molab)

| จุดตรวจ | ผล |
|---|---|
| tensors ตรงกัน | 290/290 common, ไม่ขาดไม่เกิน |
| ธาตุที่เปลี่ยนทั้งโมเดล | 287,098,296 / 494,032,768 = **58.11%** |
| attn (q/k/v/o) | เปลี่ยน 84.15% ของธาตุ, ขนาดขยับเล็ก (max\|d\| ~0.0018) |
| ffn (gate/up/down) | เปลี่ยน 79.68% |
| other (embed/norms/biases) | **0.00% เป๊ะ** — LoRA ไม่แตะตามที่ตั้งเป้า |
| เปลี่ยนสุดราย tensor | v_proj/o_proj ชั้นต้นๆ ~89–92% |

อ่านแผนที่: ชุดที่เปลี่ยนตรงเป๊ะกับ target_modules ของ LoRA —
"แจกแจงโมเดลที่ finetune มา" ทำได้จริงด้วย diff ชุดนี้ก่อนเอาเข้า container

### เอากลับเครื่อง + ขึ้น Drive (2026-12-30, owner สั่งหยุดดึงตรง ใช้ Drive)

- ท่อ pair execute มีเพดาน stdout ~697KB → ดึงที่ก้อนละ 384KB ได้
  adapter (gzip 32.6MB) กลับครบ sha256 ตรงต้นฉบับ `eb59f7ff152864ff`
- merged (gzip 784MB) ไม่ดึงตรง: ประกอบคืนในเครื่องจาก adapter + base
  ชุด HF ตัวเดียวกัน (sha `aff8914e…` ตรง cache บน sandbox เป๊ะ)
  หมายเหตุ: base bf16 ในโฟลเดอร์นี้ไม่ใช่ชุด HF เดียวกัน (sha ต่าง) ใช้ประกอบไม่ได้
- ผลประกอบ: touch-map ตรงตัวเลขบน Molab ทุกตัว (58.11%, layer14 82.07% ฯลฯ)
  และ sha ราย tensor ตรงกับ merged บน sandbox ทุกตัวที่สุ่มตรวจ —
  ไฟล์ต่างแค่ header serialization (patch header ของ base) เนื้อ tensor ไบต์ต่อไบต์เท่าเดิม
- เก็บถาวร: `G:\My Drive\molab-lora-0.5b\` = adapter_model.safetensors (35.2MB)
  + model.safetensors merged (988MB) — Drive desktop ซิงค์ขึ้นคลาวด์ให้เอง
  (โฟลเดอร์ Drive ไม่เข้า git โดยตั้งใจ)

## Map เข้า container ผ่าน LCC (2026-12-30, ลองแล้วใช้งานได้)

แปลง safetensors เป็น GGUF bf16 ด้วย `st_to_gguf.py` ในโฟลเดอร์นี้
(เขียน GGUF v3 ตรงๆ ไม่ใช้ torch: ชื่อ HF→GGUF, dims กลับด้าน, align 32)
แล้วรัน `tools/geo_cube_serve.c` โหมด `GEO_LCC_TAG=1` เป็นเครื่องตรวจ:

```
python st_to_gguf.py <model.safetensors> <out.gguf>
GEO_LCC_TAG=1 ./build/geo_cube_serve.exe <out.gguf>
```

ผลบน base และ merged (7743 parts, 988.1MB ทั้งคู่):
- VERIFY byte-identical 0 bad parts, tensor-xor == model-xor: yes
- lcc roundtrip 7743/7743, buckets-xor == model-xor: yes, six-view lossless
- เทียบแถวราย tensor (base vs merged): **แตะ 168/290 tensors เป๊ะ**
  = 24 ชั้น × 7 target modules (attn 96 + ffn 72);
  embed/norms/biases ไม่ถูกแตะ — ตรงกับ touch-map บน Molab ทุกจุด

GGUF ที่แปลงมี metadata ขั้นต่ำ (general.*) พอสำหรับตัวอ่านของ repo;
ถ้าจะรัน llama จริงต่อด้วย ต้อง quantize (llama-quantize) + tokenizer KV
ซึ่งอยู่นอกสโคปขั้นนี้

## Q4_K_M + llama smoke จริง (2026-12-30, ต่อจากขั้นบน)

แปลงทางการด้วย `convert_hf_to_gguf.py` ของ llama.cpp b13532
(ต้องลง torch CPU + transformers + sentencepiece ใน venv แยก;
GGUF bf16 จากตัวแปลงทางการมี tokenizer/hyperparams ครบ)
แล้ว `llama-quantize` เป็น Q4_K_M ทั้ง base และ merged (379.4MB ทั้งคู่):

- `llama-cli` รันได้ทั้งคู่ (EXIT=0, prompt `def add(a, b):`, temp 0):
  base ตอบ `return a + b` แล้วเพี้ยนเป็น `ocracy` ซ้ำ;
  merged ตอบ `return a + b` แล้วเพี้ยนเป็น `iri = 10` ซ้ำ
  (dataset เป็น fact ล้วน ไม่ใช่บทสนทนาโค้ด — พฤติกรรมเพี้ยนหลังบรรทัดแรก
  เป็นเรื่องปกติของเทรนสั้น 200 steps ไม่ใช่ไฟล์เสีย; ความเร็ว gen ~390–446 t/s)
- container LCC บน Q4_K_M ทั้งคู่: VERIFY lossless, roundtrip 3181/3181,
  เทียบแถวราย tensor: แตะ **168/290** = 24 ชั้น × 7 targets เป๊ะเหมือน bf16

เก็บถาวร: `model_Q4_K_M.gguf` (merged) อยู่ใน `G:\My Drive\molab-lora-0.5b\`
คู่กับ safetensors; base Q4_K_M ที่แปลงจาก HF ชุดเดียวกันไม่ได้เก็บถาวร
(สร้างใหม่จากขั้นตอนข้างต้นได้)

## ประมาณการ

0.5B LoRA บน PRO 6000: ข้อมูลหลักหมื่นตัวอย่าง เสร็จในหลักนาที–ครึ่งชั่วโมง
(งานหนักจริงคือเตรียมข้อมูลให้สะอาด ไม่ใช่ตัวเทรน)
