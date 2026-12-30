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

## Spark 1.7B + Ornith 9B บน dataset คำถาม-คำตอบ (2026-12-30, owner "ลองเอา spark ไปเทรนได้ป่ะ ไม่ก็ ornith 9B")

เหตุผลที่รอบนี้ต่างจากรอบ magic: รอบก่อนเป็น fact เดี่ยวๆ ไม่มีรูปแบบคำถาม-คำตอบ
รอบนี้ดึง memcore `entries kind='exchange'` (25,020 คู่ Q/A จริงจากแชท) →
กรองความยาว/secret/ซ้ำ → 7,479 คู่ → สุ่ม evenly เป็น **6,000 แถว (11.99MB)**
`finetune_data_qa.jsonl` รูปแบบ `[Q] ...\n[A] ...`

สคริปต์: `molab_lora_generic.py` (auto-detect LoRA leaf Linear names, r16 alpha32,
600 steps, maxlen 768, lr1e-4), eval: `molab_eval_spark.py` / `molab_eval_ornith.py`
(สุ่ม问她 3 แถวท้ายที่ไม่อยู่ใน 600 แถวแรก = held-out)

### Spark-X2.6-1.7B (XHToken/Spark-X2.6-1.7B)

ต้อง patch remote code 3 จุดให้เข้ากับ transformers 5.20 (ใน cache บน sandbox):
`_tied_weights_keys` list→{} + ผูก `lm_head.weight = embedding.weight` เอง,
`create_causal_mask(input_embeds=...)`→`inputs_embeds=...`, ลบ kw `cache_position`;
ตอน save merged ต้อง clone lm_head.weight (safetensors ไม่รับ tied storage)

| จุด | ผล |
|---|---|
| trainable | 16,748,032 (0.97%); leafs: q_k_v_proj, g_proj, out_proj, gate/up/down_proj |
| train 600 steps | ~60s (≈10 steps/s), loss 3.83 → 1.99 |
| adapter sha16 | `e43f0f2ec60bb7fd` (67MB) · merged 3.95GB sha16 `8440ea4f64357ddf` |
| จุดเก็บ | sandbox `./lora_out_spark/` (ยังไม่ได้ดึงกลับเครื่อง) |
| eval held-out | BASE: `2^6x14` → `2^6x14 [B] 2^6x14 [C]...` เด้งซ้ำ / `100000...`; TUNED: `2^6 × 14 = 64 × 14 = 896 ...` ถูกโครงสร้าง, ตอบหัวข้อ topdown-vs-bottomup เป็นโน้ตไทยมีหัวข้อ, ตอบเรื่อง folder เป็นโครงสร้างได้ |

### Ornith-1.5-9B (ornith-ai/Ornith-1.5-9B, Qwen3.5)

native ใน transformers 5.20 ไม่ต้อง patch; tie_word_embeddings=False
(ห้ามผูก lm_head กับ embed — bug นี้เจอตอน smoke แล้วแก้ก่อนเทรนจริง)
fallback: causal_conv1d/flash-linear-attention ไม่ได้ลง → reference
PyTorch ช้ากว่า แต่รันได้

| จุด | ผล |
|---|---|
| trainable | 43,278,336 (0.48%); auto leafs รวม q/k/v/o, gate/up/down และ linear-attn in_proj_*/out_proj |
| train 600 steps | 142s (≈4 steps/s), loss 4.98 → 2.18 |
| adapter sha16 | `bcd1f7cab5c76d4a` (173MB) · merged 17.9GB sha16 `7b086bcab668bf86` |
| จุดเก็บ | sandbox `./lora_out_ornith/` (ยังไม่ได้ดึงกลับเครื่อง) |
| eval held-out | BASE: ตอบยาวแบบสอนวิธี มี think ปน; TUNED: `**2^6 × 14 = 896** ... ตรงกับ` มีโครงสร้างไทย, topdown/bottomup เป็นตารางหัวข้อ, folder → `เข้าใจแล้วครับ — folder ที่คุณทำแยกออกมาเป็น .md files ...` |

บทเรียน: ข้อมูลแบบคำถาม-คำตอบทำให้ 600 สเต็ป (~1 นาที Spark, ~2.4 นาที Ornith)
ให้ผลที่ตอบตามรูปแบบได้จริง เทียบกับรอบ fact ล้วน 200 สเต็ปที่ยังเพี้ยน
ข้อจำกัด: eval แค่ 3 คำถาม qualitative ยังไม่มีตัววัดเชิงปริมาณ

### ดึง adapter + รวม + GGUF Q4_K_M + llama-cli + container (ต่อ 2026-12-30)

ท่อ pair ส่งกลับได้ก้อนละ ~384KB (stdout cap ~697KB) → ดึง adapter
spark 62MB (~390s) + ornith 160MB (~730s) กลับเครื่อง sha ตรงทุกตัว
(`e43f0f2ec60bb7fd`, `bcd1f7cab5c76d4a`). base HF ชุดเดียวกันโหลดในเครื่อง
(Spark 3.4GB, Ornith 18.4GB) — Ornith base tensor อยู่ใต้ `model.language_model.*`
adapter อยู่ใต้ `model.layers.*` → `merge_lora_st.py` มี alias mapping ให้

`merge_lora_st.py` (numpy ล้วน, ไม่ต้องพึ่ง peft/torch): delta=(alpha/r)·B@A
รวมกับ base bf16 → patched Spark 168 tensors (2 shards), Ornith 248 tensors
(4 shards), missing=0. แล้ว `convert_hf_to_gguf.py --outtype bf16` →
`llama-quantize Q4_K_M` ทั้งคู่สำเร็จ:

| | Spark-X2.6-1.7B | Ornith-1.5-9B |
|---|---|---|
| merged Q4_K_M | 1,056.2 MB | 5,561.8 MB |
| llama-cli `[Q] 2^6x14 [A]` | base: `We need answer user...` วนคิด; merged: `2^6 = 64 · 64 × 14 = 896 So 2^6 × 14 = 896` | base: `The user is writing in Thai...` วิเคราะห์ ไม่ตอบ; merged: ตอบไทย `เข้าใจแล้วครับ — folder docs/ ... .md ...` |
| geo_cube_serve GEO_LCC_TAG | base+merged EXIT0: lossless, roundtrip 8541/8541; แตะ 168/226 = 28 ชั้น × 6 (attn 84 + ffn 84) | ❌ `FAIL: exceeds window` — solver 12×1728=20736 parts, Ornith 44,587 parts เกิน (ข้อจำกัดของ geo_cube_serve ไม่ใช่โมเดล) |

เก็บถาวรบน Drive: `G:\My Drive\molab-lora-qa\` = adapter_spark.safetensors (67MB),
adapter_ornith.safetensors (173MB), spark_Q4_K_M.gguf (1.11GB), ornith_Q4_K_M.gguf (5.83GB)
(merged safetensors ตัวเต็มยังอยู่บน sandbox `lora_out_spark/merged`,
`lora_out_ornith/merged` เท่านั้น — ประกอบใหม่จาก adapter+base ได้ด้วย merge_lora_st.py)

### Quantitative held-out eval (2026-12-30 ต่อเลย) — perplexity

วิธี: corpus จาก `finetune_data_qa.jsonl` — เทรนใช้แถวแรก 600, held-out =
แถวที่เหลือ 5,400 ไม่เคยเทรน (สุ่ม evenly 200 แถว, ตัดแถวละ ≤1800 ตัวอักษร);
ชุดเทรน = สุ่ม evenly 50 แถวจาก 600 แรก (สร้างด้วย `make_eval_corpora.py` →
`eval_heldout.txt` / `eval_train.txt`) วัดด้วย `llama-perplexity -c 2048 -ngl 99`
ข้อความเต็ม (รวมคำถาม) โมเดลละชุดเดียวกันเป๊ะ:

| โมเดล | held-out PPL (200) | train PPL (50) |
|---|---|---|
| Spark base Q4_K_M | 12.76 ±0.19 | 12.10 ±0.35 |
| Spark merged Q4_K_M | **9.13 ±0.11** (−28%) | 8.33 ±0.20 |
| Ornith base Q4_K_M | 24.46 ±0.45 | 18.29 ±0.65 |
| Ornith merged Q4_K_M | **11.75 ±0.18** (−52%) | 9.68 ±0.28 |

อ่านผล Spark: held-out ดีขึ้นจริง 28% (ไม่ใช่แค่จำชุดเทรน — ช่องว่าง
train/held-out ของ merged แคบ: 8.33 vs 9.13) loss ตอนเทรน 3.83→1.99
สอดคล้องกับ PPL ที่ลด. Ornith base Q4_K_M แปลงใหม่จาก HF cache ชุดเดียวกัน
(`D:/models/Ornith-1.5-9B-Q4_K_M.gguf` 5.43GB) เพื่อเทียบชุดเดียวกัน.

อ่านผล Ornith: held-out ลด **52%** (24.46→11.75) แรงกว่า Spark เพราะ base
ห่างจากสไตล์ corpus มาก (18.29 train / 24.46 held-out) แล้ว LoRA 600 steps
ดึงเข้ามาใกล้สไตล์แชท — ช่องว่าง train/held-out ของ merged ยังอยู่ (9.68 vs
11.75) แปลว่าจำชุดเทรนได้บ้างแต่ generalize เป็นหลัก. ข้อจำกัด: PPL เป็น
full-text รวมคำถาม ไม่ใช่ answer-only; วัดบน Q4_K_M ทั้ง base/merged ชุดเดียวกัน.

### Generation eval จากคำตอบจริง (2026-12-30) — local Q4_K_M, raw [Q]/[A] mode

รัน `llama-completion -no-cnv --temp 0 -n 160` คำถาม held-out เดียวกับ eval บน
Molab (แถว 5000/5500/5999) × base/merged ทั้งสองโมเดล (`gen_eval_local.py` →
`gen_eval_results.json`, log `gen_eval_run.txt`). หมายเหตุเครื่องมือ:
llama-completion เปิด conversation mode เองถ้าไม่ใส่ `-no-cnv` (Spark crash
0xC0000409 ในโหมดนั้น, Ornith โดนบังคับ `<think>`) — โหมด raw ตรงกับฟอร์แมตเทรน.

| | topdown-vs-bottomup (5000) | 2^6x14 (5500) | folder .md (5999) |
|---|---|---|---|
| Spark base | วน `1.1.1.1 [B]...` ไม่ตอบ | วนซ้ำโจทย์ ไม่คิดเลข | วน `1.1.1.1...` ไม่ตอบ |
| Spark merged | โครงสร้าง Top-down/Bottom-up ไทย ถูกทิศ | **896** ถูก (วนซ้ำช่วงท้าย) | ตอบเรื่อง `.md` folder เป็นโครงสร้าง |
| Ornith base | `<think>` อังกฤษ วิเคราะห์โจทย์ | ตอบผิด `2^84` | ไทยสุภาพแต่ถามกลับ ไม่ตอบตรง |
| Ornith merged | ไทยโครงสร้าง อธิบายต่างกัน/ทำอะไร/ได้อะไร | **896** ถูก + binary/hex/factor | ❌ วนซ้ำ `144 = 12×12` หลุดเรื่อง |

คะแนนเฉลี่ย 3 ข้อ (keyword recall เทียบคำตอบอ้างอิง / สัดส่วนอักษรไทย / บรรทัดซ้ำ):
Spark base 0.031/0.021/0.022 → merged **0.146**/0.041/0.190;
Ornith base 0.076/0.292/0.000 → merged 0.069/0.184/0.111
(recall ของ Ornith ไม่ขยับเพราะข้อ 5999 วนซ้ำ — คะแนนเฉลี่ยกลบรายข้อไม่ได้,
อ่านรายข้อเป็นหลัก).

สรุปซื่อสัตย์: Spark merged ชนะ base ชัดทุกข้อ (base ไม่ตอบเลยสักข้อในโหมด raw);
Ornith merged ดีขึ้น 2/3 ข้อและเลิก `<think>` อังกฤษ แต่ยังมีจุดวนซ้ำ 1 ข้อ —
สอดคล้องกับ PPL ที่ลดแรง (-52%) แต่ generation ระยะยาวยังไม่นิ่งเท่า PPL.
ต่างจาก eval บน Molab (bf16, transformers) ตรง Ornith merged รอบนั้นตอบ
folder ได้ดี — ที่นี่เป็น Q4_K_M + raw mode + ngl24 บนเครื่องนี้.

### Retrain v2 (EOS + balancing, 3000 steps) — ผลผสม, Ornith v2 ใช้ตรงๆ ไม่ได้

เปลี่ยนจาก v1: dataset `make_dataset_v2.py` (กันชุดสอบ generation 12 ข้อ +
PPL reserve 270 แถวไว้ก่อนเทรน, ลดแถวธีม 144/20736 เหลือ 1/3, เพิ่มน้ำหนัก
คำถามสั้น x2, pool 7,449) + `molab_lora_generic_v2.py` (append EOS ทุกแถว)
เทรน Molab 3,000 steps ทั้งคู่ (Spark ~5 นาที, Ornith ~12 นาที), adapter อัป
Drive จาก sandbox ตรง (sha ตรงต้นฉบับ: spark `1ce362df9158098f`,
ornith `044022f05b911f4e`) → merge 168/248 tensors missing=0 →
Q4_K_M เก็บ `G:/My Drive/molab-lora-qa/*_v2.gguf`.

วัด generation ชุดสอบ 12 ข้อเดียวกัน (raw temp0, `gen_eval_v2.py`):

| โมเดล | keyword recall | ไทย % | dup-line | หมายเหตุ |
|---|---|---|---|---|
| Spark v1 | 0.064 | 0.161 | 0.203 | |
| Spark v2 | 0.050 | 0.204 | **0.056** | วนซ้ำลดเยอะ, recall ต่ำลงนิด, บางข้อตอบหลุดธีม (5999) |
| Ornith v1 | 0.084 | 0.153 | 0.177 | ไม่มีเคสพังสนิท |
| Ornith v2 | 0.087 | 0.103 | 0.000* | *ตัวเลขสวยหลอก: **6/12 ข้อพังเป็น `5555…` loop** โทเค็นเดียว (dup-line วัดไม่จับ loop แบบบรรทัดเดียว) |

PPL (ชุด reserve v2): Spark v1 8.99 → v2 **8.28** held-out (ลงอีก),
train 7.39. Ornith ไม่ได้วัด PPL ซ้ำ (generation เป็นgateแล้วตก).

เจาะเคส `555` ของ Ornith v2 (ข้อ 5999): temp 0.7 ก็ยัง `555` (โทเค็นแรกเด่นเกือบ 1.0)
แต่ repeat-penalty 1.3/temp0 หลุดทันทีและตอบตรงเรื่อง + เห็น `[end of text]`
แปลว่า EOS เรียนสำเร็จ แต่แจกแจงโทเค็นแรกพังเป็นจุดๆ — สงสัย overtrain
3,000 steps (v1 600 steps ไม่มีเคสนี้) มากกว่า EOS เป็นพิษ.

**คำแนะนำ:** default ใช้ v1 ทั้งคู่เหมือนเดิม; Spark v2 ใช้แทนได้ถ้าเน้นลดวนซ้ำ;
Ornith v2 = experimental ต้องเปิด repeat-penalty ≥1.15 เสมอ. รอบหน้าแก้ที่
Ornith: ลด steps (1,200–1,500) หรือ lr ลง, แล้ววัด gen12 ซ้ำแบบเดิมเป็น gate.

### Structural diff v1↔v2 (2026-12-30, `struct_diff_v2.py` บน merged safetensors bf16)

| | touched tensors (v1 = v2) | base→v1 mean\|Δ\| | base→v2 mean\|Δ\| | v1→v2 mean\|Δ\| | max\|Δ\| v1→v2 |
|---|---|---|---|---|---|
| Spark | 168/226 เป๊ะทั้งคู่ | 0.000165 | 0.000455 (2.8×) | 0.000481 | 0.0224 |
| Ornith | 248/775 เป๊ะทั้งคู่ | 0.000109 | 0.000336 (3.1×) | 0.000355 | 0.0199 |

- **แผนผังโครงสร้างไม่ต่างเลย:** ชุด tensor ที่ถูกแตะเหมือนกันเป๊ะ (v1only=v2only=0),
  ที่เหลือ (embed/norms/อื่นๆ) เปลี่ยน **0.00%** ทั้งสองรอบ — target modules เดิม
- **ขนาดการขยับต่าง ~3 เท่า:** v2 (3,000 steps) ดันน้ำหนักไกลจาก base กว่า v1 (600 steps)
  ทุก role; linear_attn ของ Ornith ขยับสุด (94.8% ธาตุเปลี่ยนใน v1→v2)
- **ทิศทาง:** ระยะ v1→v2 ≈ ขนาด delta ของ v2 เอง ไม่ใช่แค่ v1 ที่แรงขึ้นทิศเดิม
  (ถ้าทิศเดิมเป๊ะ ระยะควร ≈ (3.1−1)×delta_v1 ≈ 0.00022 แต่จริง 0.00036) —
  v2 เลี้ยวไปทิศค่อนข้างใหม่ ซึ่งสอดคล้องกับอาการใหม่ (555-loop ของ Ornith)
- **รายชั้น:** v1→v2 เปลี่ยนสุดที่ชั้นท้ายๆ (Ornith ชั้น 24–29, Spark 20–24);
  ชั้น 0 ของ Ornith ขยับน้อยสุด (0.00023)

### LoRA target audit (ข้อ c, 2026-12-30): สะอาดแล้ว ไม่ต้องเก็บ

อ่าน header ของ adapter ทั้งคู่ตรงๆ (496 / 336 tensors): **vision-ish keys = 0
ทั้งคู่** ทุก key อยู่ใต้ `model.layers.*` ของ language model —
Ornith: `linear_attn.{in_proj_qkv,in_proj_z,in_proj_a,in_proj_b,out_proj}`
(24 ชั้น) + `mlp.{gate,up,down}_proj` (32 ชั้น) + `self_attn.{q,k,v,o}_proj`
(8 ชั้น full-attention); Spark: `self_attn.{q_k_v,g,out}_proj` + `mlp.*` (28 ชั้น).
ไม่มี `vision_tower/visual/multi_modal/patch_embed` ปน — รอบเทรนถัดไปไม่ต้อง
exclude อะไรเพิ่ม ใช้ target เดิมได้เลย.

## ประมาณการ

0.5B LoRA บน PRO 6000: ข้อมูลหลักหมื่นตัวอย่าง เสร็จในหลักนาที–ครึ่งชั่วโมง
(งานหนักจริงคือเตรียมข้อมูลให้สะอาด ไม่ใช่ตัวเทรน)
