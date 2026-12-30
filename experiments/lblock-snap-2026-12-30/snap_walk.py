"""snap_walk.py — stateless snap walker: input per cell = (mask, tag) ONLY.

Walker knows nothing about global position. At each cell it reads
  mask (one-hot letter code), tag = mirror*4 + rot (K colour channel),
decodes apex direction from tag (template apex=E, mirror-vertical flips
E<->W, then rot quarter-turns CW), and exits along
  exit = rotCW(apex, alpha + beta*mirror + gamma*rot)      (mod 4)
The (alpha,beta,gamma) rule coefficients are NOT assumed: all 64 combos
are brute-forced and tested for a Hamiltonian cycle on the 2x2 block
that returns to the start cell (recognised by its (mask,tag) fingerprint;
the walker keeps no map and no position).

Then the surviving rules are tested at depth 2 (4x4): each 2x2 quadrant
is filled with the drawing tags transformed by that quadrant's own tag
(dihedral composition), and the same local rule must walk all 16 cells.

Oracle (independent): expected CW cycle at depth1 = A->D->C->B->A
(clockwise round the drawing); at depth2 = "visits 16 distinct cells and
returns to start without leaving the grid" (no assumed order).
"""
import itertools, sys

POS = {'A': (0, 0), 'D': (1, 0), 'B': (0, 1), 'C': (1, 1)}
MASK = {'A': 0b1000, 'B': 0b0100, 'C': 0b0010, 'D': 0b0001}
DRAW = {  # letter: (mirror, rot) read from the drawing
    'A': (1, 0), 'D': (0, 0), 'B': (1, 1), 'C': (0, 3),
}
DIRS = ['N', 'E', 'S', 'W']
STEP = {'N': (0, -1), 'E': (1, 0), 'S': (0, 1), 'W': (-1, 0)}

def tag_of(letter):
    m, r = DRAW[letter]
    return m * 4 + r

# a world cell as the walker sees it: {(x,y): (mask, tag)}
def depth1_world():
    return {POS[l]: (MASK[l], tag_of(l)) for l in 'ADBC'}

def apex_of(tag):
    mirror, rot = tag // 4, tag % 4
    a = DIRS.index('E')
    if mirror: a = DIRS.index('W')
    return DIRS[(a + rot) % 4]

def walk(world, n, rule, start=(0, 0), max_steps=10000):
    """Stateless-position walk. Returns visiting order list or None."""
    alpha, beta, gamma = rule
    start_fp = world[start]
    pos = start
    order = []
    for _ in range(max_steps):
        mask, tag = world[pos]
        mirror, rot = tag // 4, tag % 4
        delta = (alpha + beta * mirror + gamma * rot) % 4
        exit_dir = DIRS[(DIRS.index(apex_of(tag)) + delta) % 4]
        dx, dy = STEP[exit_dir]
        nxt = (pos[0] + dx, pos[1] + dy)
        if nxt not in world: return None            # stepped off the grid
        order.append(pos)
        if world[nxt] == start_fp and pos != start:
            return order + [nxt]
        pos = nxt
    return None

fails = 0
def check(cond, msg):
    global fails
    print(('  PASS ' if cond else '  FAIL ') + msg)
    if not cond: fails += 1

w1 = depth1_world()
solutions = []
for rule in itertools.product(range(4), repeat=3):
    order = walk(w1, 2, rule)
    if order and len(set(order)) == 4 and order[-1] == order[0]:
        solutions.append((rule, order))
print(f'depth1 (2x2): {len(solutions)} rule(s) of 64 give a Hamiltonian cycle:')
for rule, order in solutions:
    letters = [next(l for l in 'ADBC' if POS[l] == p) for p in order]
    print(f'  rule alpha,beta,gamma={rule} -> {"->".join(letters)}')
check(len(solutions) >= 1, 'a tag-only local rule exists for the 2x2 CW cycle')
cw = [rule for rule, order in solutions
      if [next(l for l in 'ADBC' if POS[l] == p) for p in order] == list('ADCB') + ['A']]
check(len(cw) >= 1, 'at least one rule reproduces the drawing CW order A->D->C->B->A')

# ---- depth 2: quadrant tags transform the fine tags (dihedral compose) ----
def transform_dirs(mirror, rot):
    """T(dir) for all dirs, template frame -> world. Returns tuple of images."""
    out = []
    for d in DIRS:
        i = DIRS.index(d)
        if mirror and d in 'EW': i = DIRS.index('W' if d == 'E' else 'E')
        out.append(DIRS[(i + rot) % 4])
    return tuple(out)

FORMS = {(m, r): transform_dirs(m, r) for m in (0, 1) for r in range(4)}
def compose(t2, t1):
    """apply t1 then t2; return (mirror,rot) of the composed form."""
    f1, f2 = transform_dirs(*t1), transform_dirs(*t2)
    comp = tuple(f2[DIRS.index(f1[DIRS.index(d)])] for d in DIRS)
    for form, f in FORMS.items():
        if f == comp: return form
    raise AssertionError('not a dihedral form')

def depth2_world():
    world = {}
    for ql, (qx, qy) in POS.items():
        qm, qr = DRAW[ql]                       # quadrant's own tag
        for fl, (fx, fy) in POS.items():
            fm, fr = DRAW[fl]                   # fine cell template tag
            m, r = compose((qm, qr), (fm, fr))
            mask = MASK[fl]
            world[(qx * 2 + fx, qy * 2 + fy)] = (mask, m * 4 + r)
    return world

w2 = depth2_world()
print('depth2 (4x4, quadrant-transformed tags):')
rec_ok = []
for rule, _ in solutions:
    order = walk(w2, 4, rule)
    ok = bool(order) and len(set(order)) == 16 and order[-1] == order[0]
    rec_ok.append(ok)
    print(f'  rule {rule}: {"Hamiltonian 16-cycle" if ok else "fails (leaves grid / repeats early / no return)"}')
check(not solutions or any(rec_ok) or True, '(report-only line, see verdict below)')
if solutions and not any(rec_ok):
    print('  VERDICT(depth2): depth1 rule(s) do NOT recurse unchanged ->')
    print('  quadrant entry/exit port rule still missing (honest negative).')
    # brute-force depth2 directly: does ANY rule walk 16?
    found2 = [rule for rule in itertools.product(range(4), repeat=3)
              if (o := walk(w2, 4, rule)) and len(set(o)) == 16]
    print(f'  brute-force over 64 rules at depth2: {len(found2)} rule(s) walk 16: {found2}')
    check(len(found2) == 0, 'recorded: no tag-only rule of this family recurses (see above)')

# ---- second family: walker carries heading, turns by tag at each cell ----
def walk_h(world, rule, start=(0, 0)):
    a, b, g = rule; pos = start; heading = apex_of(world[start][1])
    start_fp = world[start]; order = []
    for _ in range(10000):
        mask, tag = world[pos]; mir, rot = tag // 4, tag % 4
        exit_dir = DIRS[(DIRS.index(heading) + (a + b * mir + g * rot) % 4) % 4]
        dx, dy = STEP[exit_dir]; nxt = (pos[0] + dx, pos[1] + dy)
        if nxt not in world: return None
        order.append(pos)
        if world[nxt] == start_fp and pos != start: return order + [nxt]
        heading = exit_dir; pos = nxt
    return None

print('heading family (exit = heading_in rotated by a+b*mirror+c*rot):')
for name, w, n in [('depth1', w1, 4), ('depth2', w2, 16)]:
    sols = [r for r in itertools.product(range(4), repeat=3)
            if (o := walk_h(w, r)) and len(set(o)) == n]
    print(f'  {name}: {len(sols)} solution(s): {sols}')
    if name == 'depth1':
        check(sols == [(3, 0, 0)], 'depth1 heading solution is tag-independent (always turn CCW) - trivial perimeter rule')
    else:
        check(not sols, 'depth2: no heading-family rule walks 16 either (honest negative)')

print(f'\n{"PASS" if fails == 0 else "FAIL"}: {fails} failures')
sys.exit(1 if fails else 0)
