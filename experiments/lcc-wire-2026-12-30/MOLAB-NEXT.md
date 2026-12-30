# MOLAB-NEXT — finetune ที่ Molab แล้ว map เข้า container (เตรียมไว้ 2026-12-30)

สถานะ: **เตรียมพร้อม รอ owner 2 อย่าง** — (1) dataset jsonl (2) Molab session URL ปัจจุบัน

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

## ยังขาด (owner ให้อย่างเดียว)

1. **dataset jsonl** — บรรทัดละ `{"text": "..."}` (หรือ `{"messages":[...]}` ก็ได้)
2. **Molab sandbox URL ปัจจุบัน** — URL เป็น per-session เก็บในเครื่องนี้ไม่ได้
   (token อ่านจาก `%TEMP%\opencode\marimo_token.txt` ห้ามพิมพ์ออกมา)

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

## ประมาณการ

0.5B LoRA บน PRO 6000: ข้อมูลหลักหมื่นตัวอย่าง เสร็จในหลักนาที–ครึ่งชั่วโมง
(งานหนักจริงคือเตรียมข้อมูลให้สะอาด ไม่ใช่ตัวเทรน)
