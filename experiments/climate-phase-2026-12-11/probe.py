#!/usr/bin/env python3
"""
Climate-slide (144-ring) phase-shift probe — 2026-12-11

Hypothesis: circular "slide" (modeled as circular shift) by s on a 144-ring record
gives |DFT| invariant and phase recovers s (DFT circular-shift theorem).
"""
import numpy as np
import json
from pathlib import Path

N = 144  # CLIM_W_MAX / SBR_RING

def make_synthetic_records():
    records = {}
    t = np.arange(N, dtype=np.float64)
    x1 = (50.0 * np.sin(2*np.pi*3*t/N)
          + 30.0 * np.cos(2*np.pi*7*t/N + 0.3)
          + 10.0 * np.sin(2*np.pi*11*t/N + 1.1)
          + (t % 5).astype(np.float64) * 2.0)
    records["structured_mix"] = x1
    rng = np.random.default_rng(20261211)
    x2 = rng.standard_normal(N).astype(np.float64) * 100.0
    records["random_seed20261211"] = x2
    x3 = np.zeros(N, dtype=np.float64)
    x3[0] = 1000.0
    x3[17] = -500.0
    x3[72] = 250.0
    x3[143] = 125.0
    records["sparse_impulses"] = x3
    return records

def circ_shift(x, s):
    return np.roll(x, s)

def analyze_record(name, x):
    assert len(x) == N
    slides = list(range(N))
    mags = []
    phases = []
    for s in slides:
        xs = circ_shift(x, s)
        Xs = np.fft.rfft(xs)
        mags.append(np.abs(Xs))
        phases.append(Xs)
    mags = np.array(mags)
    mag0 = mags[0]
    max_mag_diff = 0.0
    for s in slides:
        d = float(np.max(np.abs(mags[s] - mag0)))
        if d > max_mag_diff:
            max_mag_diff = d
    X0 = phases[0]
    phase_recovery_ok = 0
    phase_recovery_fail = 0
    phase_recovery_details = []
    for s in slides:
        if s == 0:
            phase_recovery_ok += 1
            continue
        Xs = phases[s]
        xc = np.fft.irfft(np.conj(X0) * Xs, n=N)
        s_rec = int(np.argmax(xc))
        if s_rec == s:
            phase_recovery_ok += 1
        else:
            phase_recovery_fail += 1
            if len(phase_recovery_details) < 10:
                phase_recovery_details.append((s, s_rec))
    phase_recovery_rate = phase_recovery_ok / len(slides)
    tol = 1e-8
    unique_count = 0
    unique_mags = []
    for s in slides:
        is_new = True
        for um in unique_mags:
            if np.max(np.abs(mags[s] - um)) <= tol:
                is_new = False
                break
        if is_new:
            unique_count += 1
            unique_mags.append(mags[s].copy())
    collisions = N - unique_count
    return {
        "name": name,
        "N": N,
        "num_slides_tested": len(slides),
        "slides_tested_range": [0, N-1],
        "max_abs_mag_diff_vs_slide0": max_mag_diff,
        "phase_recovery_ok": phase_recovery_ok,
        "phase_recovery_fail": phase_recovery_fail,
        "phase_recovery_rate": phase_recovery_rate,
        "phase_recovery_sample_failures": phase_recovery_details,
        "magnitude_unique_keys": unique_count,
        "collisions_under_mag_only": collisions,
        "all_slides_same_mag_signature": (unique_count == 1),
    }

def main():
    print("Climate-slide (144-ring) phase-shift probe")
    print("=" * 60)
    print(f"Constants (from repo headers/docs context): CLIM_W_MAX=144, SBR_RING=144 (144-ring). N={N}")
    print("Data source: SYNTHETIC deterministic records (no CLIM-bearing 144-length payload found in build/ or tess_out/; build/test_clim.bin is a 40B ClimRec metadata file).")
    print("Slide model: circular shift by s in {0..N-1}: r_s[i]=r[(i-s)%N] (np.roll by s).")
    print()
    records = make_synthetic_records()
    results = []
    for name, x in records.items():
        res = analyze_record(name, x)
        results.append(res)
        print(f"Record: {name}")
        print(f"  slides tested: {res['num_slides_tested']} (0..{res['slides_tested_range'][1]})")
        print(f"  max |mag_s - mag_0| over all slides: {res['max_abs_mag_diff_vs_slide0']:.3e}")
        print(f"  phase recovery (cross-corr argmax == s): {res['phase_recovery_ok']}/{res['num_slides_tested']} "
              f"({res['phase_recovery_rate']*100:.2f}%), failures={res['phase_recovery_fail']}")
        if res['phase_recovery_sample_failures']:
            print(f"    sample failures: {res['phase_recovery_sample_failures']}")
        print(f"  magnitude unique keys across all slides (tol=1e-8): {res['magnitude_unique_keys']} "
              f"(=> {res['collisions_under_mag_only']} slides collided into same mag signature)")
        print(f"  all slides share identical mag signature? {res['all_slides_same_mag_signature']}")
        print()
    all_mag_invariant = all(r['max_abs_mag_diff_vs_slide0'] < 1e-6 for r in results)
    all_phase_ok = all(r['phase_recovery_rate'] == 1.0 for r in results)
    all_collapsed = all(r['all_slides_same_mag_signature'] for r in results)
    print("=" * 60)
    print("SUMMARY (receipts):")
    for r in results:
        print(f"- {r['name']}: max|Δmag|={r['max_abs_mag_diff_vs_slide0']:.3e}, "
              f"phase_recovery={r['phase_recovery_ok']}/{r['num_slides_tested']}, "
              f"mag_unique_keys={r['magnitude_unique_keys']}, collisions={r['collisions_under_mag_only']}")
    print()
    if all_mag_invariant and all_phase_ok:
        verdict = "SUPPORTED (under circular-shift model of 'slide' on a 144-ring record: |DFT| invariant within 1e-6 over all 144 slides; phase (via cross-correlation) recovers slide offset exactly for all tested slides; magnitude is identical across all slides of the same record => all slides collide to 1 magnitude signature)."
    else:
        verdict = "NOT FULLY SUPPORTED (see receipts above)."
    print(f"Verdict: {verdict}")
    out = {
        "N": N,
        "constants": {"CLIM_W_MAX": 144, "SBR_RING": 144},
        "slide_model": "circular_shift_r_s_i = r_{(i-s)%N} (np.roll by s)",
        "data_source": "synthetic_deterministic (no CLIM-bearing 144-length array found in build/ or tess_out/; build/test_clim.bin is a 40B ClimRec metadata file)",
        "tolerance_mag_equal": 1e-8,
        "results": results,
        "verdict": verdict,
    }
    Path(__file__).parent.joinpath("probe_results.json").write_text(json.dumps(out, indent=2))
    print(f"Wrote {Path(__file__).parent.joinpath('probe_results.json')}")

if __name__ == "__main__":
    main()
