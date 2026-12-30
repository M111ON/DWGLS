# totem-thai-2026-12-21 — MIRACL Thai baseline + totem

**สรุป:** nomic ไม่พลาดภาษาไทยตั้งแต่ต้น (recall@10 .994, MRR .964 บน 300 คำถาม)
แต่ชุดทดสอบง่ายเกินไปและมีคู่ "similar" จริงแค่ 13 คู่ ผล totem จึงยังบอกไม่ได้ว่า
totem ช่วยงานไทยได้จริงหรือไม่

## ชุดข้อมูล
- MIRACL Thai (`miracl/miracl` topics+qrels dev+train, `miracl-corpus` th)
- 300 query, คลัง 10,000 เอกสาร (517 เฉลย + 9,483 สุ่ม) จากทั้งหมด 542,166 passage
- 74/10,000 เอกสารเกิน 512 token (ตัดที่ 500 ids เพราะ cap ของ sidecar นับ prefix ด้วย)
- 13 กลุ่ม/26 query ที่ใช้เอกสารเฉลยร่วมกัน = 13 คู่ similar จริง

## Baseline (nomic v2-moe, 300 q × 10k docs)
| dim | recall@10 | MRR@10 |
|---|---|---|
| 768 | .9942 | .9642 |
| 512 | .9908 | .9621 |
| 256 | .9914 | .9562 |
| 128 | .9691 | .9382 |
| 256→768 (B=100) | .9942 | .9642 |

ไม่ติดเงื่อนไข "ต่ำกว่า 0.3 ให้หยุด" แต่เกือบเพดาน จึงมีที่ให้ totem ช่วยน้อยมาก

## Path (K=512 anchor ฝึกใหม่จากเอกสารไทย, best-first)
| ตัวชี้วัด | ค่า |
|---|---|
| prefix ตรง L1 / L2 / L3 | .462 / .231 / .154 |
| back-off L3→L2 | .231 |
| ปลายทางอยู่ใน L2 prefix | .615 |
| เป้าหมาย ≥ 95% | ไม่ผ่าน |

## Totem (3 รอบ, click .8, ผิด 30%, 5 seeds, cap 1/16)
| arm | set | Δ top1 | Δ recall@10 | alpha |
|---|---|---|---|---|
| flat cos p99 | repeat | -.001±.003 | 0 | .0433 |
| flat cos p99 | similar (n=5.2) | 0 | 0 | .0446 |
| flat cos p99 | new | 0 | 0 | .0207 |
| prefix L3+back-off | repeat | +.017±.011 | 0 | .0514 |
| prefix L3+back-off | similar (n=5.2) | 0 | 0 | .0399 |
| prefix L3+back-off | new | +.001±.003 | 0 | .0223 |

alpha สูงสุด .06031 (flat) / .05882 (prefix) ไม่เกินเพดาน .0625

## ยังไม่ได้วัด
คลังเต็ม/hard negatives, query ไทยจากงานจริง, cross-encoder acceptance,
การ chunk เอกสารยาว, ความมั่นใจทางสถิติ (13 คู่, 5 seeds)

## ไฟล์
`build_thai.py` (data+embed), `baseline.py`, `path_prefix_thai.py`, `totem_thai.py`,
`build/` (docs.f32, queries.f32, meta.json, similar_groups.json),
`anchors_thai_k512.npy`, `stats.txt`, `results.txt`, `baseline_results.txt`,
`path_prefix_results.txt`, `totem_results.txt`
