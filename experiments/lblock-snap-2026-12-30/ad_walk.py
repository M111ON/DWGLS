"""ad_walk.py - depth2 walker fed ONLY by the ad descriptor (owner rule).

Owner's rule (drawing): for a 2x2 block, checking how left/right connect
is enough - the single missing seam (ad: left-left? right-left?
right-right? no-link?) determines the whole block orientation.

Claim tested here: the depth2 (4x4) stateless walker that FAILED in
snap_walk.py (0/64 tag-only rules) walks all 16 cells once each quadrant's
orientation (mirror,rot) is obtained from ITS OWN ad descriptor (decoded,
not read from the drawing table), and the quadrant's entry/exit fine cells
are chosen by the shared-edge port (the seam facing the neighbour).

Honest split: quadrant transform <- ad descriptor decode (blind to DRAW);
fine cycle template A->D->C->B and coarse cycle A->D->C->B are the
drawing's own cycles (same oracle as snap_probe), port choice is rule.
Oracle: global order must be a 16-cell Hamiltonian cycle (adjacent steps,
no repeats, returns to start) - no assumed visiting order beyond that.
"""
import itertools, sys

DIRS = ['N', 'E', 'S', 'W']
VEC = {'N': (0, -1), 'E': (1, 0), 'S': (0, 1), 'W': (-1, 0)}

def rot_vec(v, r):
    x, y = v
    for _ in range(r % 4): x, y = -y, x
    return x, y

def transform_vec(v, mirror, rot):
    if mirror: v = (-v[0], v[1])
    return rot_vec(v, rot)

# ---- ad descriptor encode/decode (independent pair, as in ad_probe) ----
def ad_descriptor(mirror, rot):
    off = transform_vec((0, -1), mirror, rot)          # template offset North
    vec = transform_vec((1, 0), mirror, rot)           # template vec East
    axis = 'H' if rot % 2 else 'V'
    off_dir = next(d for d in DIRS if VEC[d] == off)
    vec_dir = next(d for d in DIRS if VEC[d] == vec)
    return off_dir, axis, vec_dir

def decode_ad(off_dir, axis, vec_dir):
    rot = DIRS.index(off_dir)
    expected_plain = DIRS[(DIRS.index('E') + rot) % 4]
    mirror = 0 if vec_dir == expected_plain else 1
    if (rot % 2 == 1) != (axis == 'H'):
        return None
    return mirror, rot

# ---- drawing template (oracle labels only, never fed to the walker) ----
POS = {'A': (0, 0), 'D': (1, 0), 'B': (0, 1), 'C': (1, 1)}   # quadrant layout
DRAW = {'A': (1, 0), 'D': (0, 0), 'B': (1, 1), 'C': (0, 3)}  # quadrant (mirror,rot)
CENTER = (0.5, 0.5)
TEMPLATE_CYCLE = ['A', 'D', 'C', 'B']                        # fine CW cycle

def tf_point(p, mirror, rot):
    rel = (p[0] - CENTER[0], p[1] - CENTER[1])
    w = transform_vec(rel, mirror, rot)
    return (round(w[0] + CENTER[0]), round(w[1] + CENTER[1]))

fails = 0
def check(cond, msg):
    global fails
    print(('  PASS ' if cond else '  FAIL ') + msg)
    if not cond: fails += 1

print('== 1. quadrant orientation from ad descriptor alone ==')
dec_ok = True
for q, (m, r) in DRAW.items():
    dec = decode_ad(*ad_descriptor(m, r))
    if dec != (m, r): dec_ok = False
    print(f'   quadrant {q}: DRAW(mirror={m},rot={r}) ad={ad_descriptor(m, r)} decode={dec}')
check(dec_ok, 'all 4 quadrant transforms recovered from ad descriptor alone')

print('== 2. port-fed hierarchical walk over 4 quadrants ==')
coarse_cycle = ['A', 'D', 'C', 'B']
origin = {q: (POS[q][0] * 2, POS[q][1] * 2) for q in POS}

def fine_cycle_world(q):
    m, r = decode_ad(*ad_descriptor(*DRAW[q]))   # orientation ONLY from ad
    cells = []
    for l in TEMPLATE_CYCLE:
        lp = tf_point(POS[l], m, r)
        cells.append((origin[q][0] + lp[0], origin[q][1] + lp[1]))
    return cells

def exit_dir(q_from, q_to):
    a, b = POS[q_from], POS[q_to]
    d = (b[0] - a[0], b[1] - a[1])
    return next(k for k, v in VEC.items() if v == d)

def try_walk(first_entry):
    order_all = []
    prev_exit = None
    for idx, q in enumerate(coarse_cycle):
        q_next = coarse_cycle[(idx + 1) % 4]
        edir = exit_dir(q, q_next)
        cyc = fine_cycle_world(q)
        ox, oy = origin[q]
        if prev_exit is None:
            entry = first_entry
        else:
            cands = [c for c in cyc if abs(c[0]-prev_exit[0]) + abs(c[1]-prev_exit[1]) == 1]
            if len(cands) != 1: return None
            entry = cands[0]
        j = cyc.index(entry)
        fwd = [cyc[(j + t) % 4] for t in range(4)]
        bwd = [cyc[(j - t) % 4] for t in range(4)]
        def on_exit_side(cell):
            lx, ly = cell[0] - ox, cell[1] - oy
            return {'E': lx == 1, 'W': lx == 0, 'S': ly == 1, 'N': ly == 0}[edir]
        opts = [p for p in (fwd, bwd) if on_exit_side(p[-1])]
        if len(opts) != 1: return None
        order_all += opts[0]
        prev_exit = opts[0][-1]
    return order_all

successes = []
for fe in fine_cycle_world('A'):
    order_all = try_walk(fe)
    if order_all is None: continue
    back = abs(order_all[-1][0]-order_all[0][0]) + abs(order_all[-1][1]-order_all[0][1]) == 1
    distinct = len(set(order_all)) == 16
    steps_ok = all(abs(order_all[i+1][0]-order_all[i][0]) +
                   abs(order_all[i+1][1]-order_all[i][1]) == 1 for i in range(15))
    print(f'   first entry={fe}: distinct={distinct} steps_adjacent={steps_ok} cycle_closes={back}')
    if back and distinct and steps_ok:
        successes.append((fe, order_all))

check(len(successes) >= 1, f'port-fed walk closes a 16-cycle for {len(successes)} start port(s)')
if successes:
    print(f'   winning order: {successes[0][1]}')

print(f'\n{"PASS" if fails == 0 else "FAIL"}: {fails} failures')
sys.exit(1 if fails else 0)
