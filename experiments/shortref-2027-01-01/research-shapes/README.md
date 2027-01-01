# WP10 — Shape-agnostic carving research (probe)

Write scope: `experiments/shortref-2027-01-01/research-shapes/`. No production code changed.

Question: if the carving unit is not a circle/phasor ring, how far can arbitrary shapes go, and how do they compare to the circle baseline?

## Files
- `shape_framework.py` — shapes, encode/decode, fixtures, metrics
- `run_research.py` — runs research, writes `receipts/` and `COMPARISON.md`
- `RESEARCH.md` — method, hypotheses, limitations
- `COMPARISON.md` — generated report

## Run
```powershell
cd D:\DWGLS-native-fs\experiments\shortref-2027-01-01\research-shapes
python run_research.py
```

## Status
Probe implementation. Depends on WP6 circle baseline conceptually; this probe provides its own circle baseline (reimplemented) because WP6 is not implemented yet. Results are proxy metrics only; do not promote to production without owner approval.