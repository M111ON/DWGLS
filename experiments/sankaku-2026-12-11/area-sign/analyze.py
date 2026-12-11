#!/usr/bin/env python3
"""
Run full analysis for Sankaku-area sign vs Futoshiki sign.
Produces console output and can be redirected to a file.
"""
import sys
import time
from collections import Counter
from run_sankaku_area import (
    latin_squares, is_latin,
    futoshiki_stats,
    sankaku_positional_catalog, sankaku_positional_effect_on_latin,
    value_triple_area_signature, doubled_area_pos,
    adj_pairs
)
import itertools

def main():
    t0 = time.time()
    print("=" * 72)
    print("Sankaku (triangle-area) sign vs Futoshiki (<,>) sign — analysis")
    print("=" * 72)
    print()
    
    # 1) Enumerate Latin squares
    print("## 1) Enumerate Latin squares (verify counts)")
    print("-" * 72)
    all_squares = {}
    for n in [2, 3, 4]:
        t1 = time.time()
        sqs = latin_squares(n)
        dt = time.time() - t1
        all_squares[n] = sqs
        # verify
        ok = all(is_latin(T) for T in sqs)
        print(f"n={n}: found {len(sqs)} Latin squares. all valid={ok}. time={dt:.3f}s")
        if n == 2:
            print(f"  (expected 2 for order 2) -> {'OK' if len(sqs)==2 else 'MISMATCH'}")
        if n == 3:
            print(f"  (expected 12 for order 3) -> {'OK' if len(sqs)==12 else 'MISMATCH'}")
        if n == 4:
            print(f"  (expected 576 for order 4, the reduced/normalized count in some forms? Or total?)")
            print(f"   NOTE: total Latin squares of order 4 are 576? No: total is n!*(n-1)!*R_n. For n=4, 4!*3!*4 = 24*6*4=576. Yes, total Latin squares = 576.")
            print(f"  -> {'OK' if len(sqs)==576 else 'MISMATCH'}")
    print()
    
    # 2) Define sign types (printed)
    print("## 2) Sign types (definitions)")
    print("-" * 72)
    print("Futoshiki sign: for adjacent (4-neighbor) cells p=(r,c), q in {(r,c+1),(r+1,c)}, require L[p] < L[q] (value inequality).")
    print("Sankaku sign (positional, per task text): for any 3 distinct cell POSITIONS p1,p2,p3 in the n×n grid,")
    print("  doubled area A = |(p2-p1)×(p3-p1)| (integer), A>=1 means non-collinear triangle. The sign fixes A (a clue).")
    print("  From task notes: n=3 -> C(9,3)=84 triples, 8 collinear, A∈{1..4}; n=4 -> C(16,3)=560, 44 collinear, A∈{1..9}.")
    eff = sankaku_positional_effect_on_latin()
    print(f"  Effect on Latin square L: {eff['effect']} because {eff['reason']}")
    print()
    
    # 3) Sankaku positional catalog
    print("## 3) Sankaku positional catalog (all triples of cell positions)")
    print("-" * 72)
    sankaku_info = {}
    for n in [2, 3, 4]:
        info = sankaku_positional_catalog(n)
        sankaku_info[n] = info
        print(f"n={n}: cells={info['num_cells']}, triples_total=C({info['num_cells']},3)={info['num_triples_total']}, "
              f"collinear={info['num_collinear']}, noncollinear={info['num_noncollinear']}")
        print(f"  A>0 area distribution (doubled area -> count of triples): {info['area_distribution_nonzero']}")
        print(f"  A range (nonzero): {info['area_min']}..{info['area_max']}")
    print()
    
    # 4) Futoshiki stats
    print("## 4) Futoshiki (<,>) sign analysis (value constraints)")
    print("-" * 72)
    fstats = {}
    for n in [2, 3, 4]:
        st = time.time()
        fs = futoshiki_stats(n, all_squares[n])
        fstats[n] = fs
        dt = time.time() - st
        print(f"n={n}: squares={fs['num_squares']}, adj_pairs={fs['num_adj_pairs']}, "
              f"min signs: best={fs['min_hints_best']}, worst={fs['min_hints_worst']}, avg={fs['min_hints_avg']:.3f}, "
              f"cannot_separate={fs['cannot_separate_by_futoshiki']} ({fs['explain_bad']})  [computed in {dt:.3f}s]")
    print()
    
    # 5) Sankaku positional: filtering power on L
    print("## 5) Sankaku positional filtering power on Latin squares L")
    print("-" * 72)
    for n in [2, 3, 4]:
        info = sankaku_info[n]
        num_candidates = info['num_noncollinear']  # noncollinear triples give A>=1 clues
        print(f"n={n}: positional Sankaku candidate clues = {num_candidates} (one per noncollinear triple, each gives some A∈{set(info['area_distribution_nonzero'].keys())})")
        print(f"  But A is determined by positions only => adding ANY of these as a 'clue' does NOT restrict which Latin square L is valid.")
        print(f"  => min Sankaku-only signs needed to uniquely pin any L: N/A (impossible by positional area alone).")
        print(f"  => number of L solutions that cannot be separated at all by positional Sankaku: {len(all_squares[n])} out of {len(all_squares[n])} (no separation).")
    print()
    
    # 6) Mixed? (positional Sankaku gives nothing) + summary table
    print("## 6) Summary table")
    print("-" * 72)
    print(f"{'n':>2} | {'#L':>5} | {'Futo adj pairs':>13} | {'Futo min(best/worst/avg)':>26} | {'Futo cannot sep':>15} | {'Sankaku pos candidates (A>=1)':>30} | {'Sankaku pos sep power':>20}")
    print("-"*130)
    for n in [2,3,4]:
        fs = fstats[n]
        si = sankaku_info[n]
        print(f"{n:>2} | {fs['num_squares']:>5} | {fs['num_adj_pairs']:>13} | {str((fs['min_hints_best'],fs['min_hints_worst'],round(fs['min_hints_avg'],2))):>26} | {fs['cannot_separate_by_futoshiki']:>15} | {si['num_noncollinear']:>30} | {'none (positional)':>20}")
    print()
    
    # 7) Which area values most informative? (by count of triples = how many different positional clues of that A exist)
    print("## 7) Most informative area values (by number of available positional triples per A)")
    print("-" * 72)
    for n in [2,3,4]:
        si = sankaku_info[n]
        dist = si['area_distribution_nonzero']
        # sort by count desc
        items = sorted(dist.items(), key=lambda x: (-x[1], x[0]))
        print(f"n={n} (A -> #triples, higher means more candidate clues of that area): {items}")
    print("Note: 'informativeness' here means availability/count of positional triple clues of that A.")
    print("It does NOT mean these clues constrain Latin square values (positional areas don't). This is reported honestly.")
    print()
    
    # 8) Does answer change between order 2/3/4?
    print("## 8) Does the answer change between order 2/3/4?")
    print("-" * 72)
    print("- Futoshiki (value constraints, adjacent <): yes, changes with n.")
    for n in [2,3,4]:
        fs = fstats[n]
        print(f"  n={n}: best/min hints = {fs['min_hints_best']}, worst = {fs['min_hints_worst']}, avg = {fs['min_hints_avg']:.3f}, cannot_separate = {fs['cannot_separate_by_futoshiki']}/{fs['num_squares']}")
    print("- Sankaku positional (triangle area of cell positions): candidate clue count grows quickly (n=2: few cells; n=3 gives 76 noncollinear; n=4 gives 516).")
    print("  But in ALL cases (n>=2 here) positional area gives ZERO constraint on Latin square values L => separation power on L is always 0%. So the key conclusion does not change: positional Sankaku signs do not pin L.")
    print()
    
    print(f"Total runtime: {time.time()-t0:.2f}s")
    print("=" * 72)

if __name__ == '__main__':
    main()
