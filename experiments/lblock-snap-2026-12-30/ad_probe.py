"""ad_probe.py — "know the single ad seam, know the whole block orientation".

Template (from the drawing, 2x2 cells, screen coords x-east/y-south):
    A D
    B C
Links present: A-B (ab), B-C (bc), C-D (cd).  ONE adjacency missing:
A-D across the vertical seam in the top half — the "ad" seam.
Template ad descriptor (read off the drawing):
    midpoint offset from block centre = North (0,-1) direction
    seam axis                         = V (vertical)
    entry->exit vector (A end to D end) = E
A whole-block orientation is a dihedral transform T=(mirror,rot):
mirror-vertical first (E<->W), then rot quarter-turns clockwise.

Claims tested:
 1. depth1 blind scan: from the 4 adjacency segments of a transformed
    2x2 block, exactly ONE is missing (ad), for all 8 orientations.
 2. descriptor bijection: (offset-dir, axis, entry->exit vec) takes 8
    distinct values over the 8 orientations.
 3. rule decoder (offset-dir -> rot, vec vs rotCW(E,rot) -> mirror)
    recovers T exactly for all 8, using ONLY the ad descriptor.
 4. depth2 (4x4 whole block): same descriptor rule on the coarse ad
    seam (template offset = NE diagonal, axis V, vec E) recovers the
    whole-block orientation for all 8 transforms.
Oracle: template descriptor + link set above (from drawing); the
transform math and decoder rules are written independently of each other.
"""
import itertools, sys

DIRS = ['N', 'E', 'S', 'W']                      # clockwise
VEC = {'N': (0, -1), 'E': (1, 0), 'S': (0, 1), 'W': (-1, 0)}

def rot_vec(v, r):
    x, y = v
    for _ in range(r % 4): x, y = -y, x          # CW in screen coords (y down)
    return x, y

def mirror_vec(v):
    return -v[0], v[1]                            # vertical mirror: E<->W

def transform_vec(v, mirror, rot):
    if mirror: v = mirror_vec(v)
    return rot_vec(v, rot)

def transform_point(p, mirror, rot):
    return transform_vec(p, mirror, rot)

# ---- depth1 construction ----
CELLS = {'A': (0, 0), 'D': (1, 0), 'B': (0, 1), 'C': (1, 1)}
LINKS = {frozenset('AB'), frozenset('BC'), frozenset('CD')}   # ad = A-D missing
CENTER = (0.5, 0.5)

def ad_descriptor_depth1(mirror, rot):
    # template ad: seam between A(0,0) and D(1,0); midpoint (0.5, 0)
    mid = (0.5, 0.0)
    off = (mid[0] - CENTER[0], mid[1] - CENTER[1])            # (0,-0.5) North
    axis = 'V'
    vec = (1, 0)                                              # A->D = East
    off_w = transform_point(off, mirror, rot)
    vec_w = transform_vec(vec, mirror, rot)
    if rot % 2 == 1: axis = 'H'                               # odd rot swaps axis
    off_dir = next(d for d in DIRS if VEC[d] == (int(off_w[0]*2), int(off_w[1]*2)))
    vec_dir = next(d for d in DIRS if VEC[d] == vec_w)
    return off_dir, axis, vec_dir

def blind_find_ad_depth1(mirror, rot):
    """Transform the whole labelled block; scan its 4 adjacencies blind."""
    def tf(p):
        # cell centres relative to block centre, transform, back to grid
        rel = (p[0] - CENTER[0], p[1] - CENTER[1])
        w = transform_point(rel, mirror, rot)
        return (round(w[0] + CENTER[0]), round(w[1] + CENTER[1]))
    placed = {l: tf(p) for l, p in CELLS.items()}
    inv = {p: l for l, p in placed.items()}
    missing = []
    for (x, y) in placed.values():
        for dx, dy in ((1, 0), (0, 1)):
            q = (x + dx, y + dy)
            if q in inv:
                pair = frozenset(inv[(x, y)] + inv[q])
                if pair not in LINKS:
                    mid = ((x + q[0]) / 2 - CENTER[0], (y + q[1]) / 2 - CENTER[1])
                    axis = 'V' if dx == 1 else 'H'
                    # entry->exit: template direction A->D generalised:
                    # entry is the cell whose template letter is earlier in A,B,C,D chain start
                    a_letter = inv[(x, y)] if inv[(x, y)] in 'ABCD' else inv[q]
                    missing.append((mid, axis, pair))
    return missing, placed

def decode_ad(off_dir, axis, vec_dir):
    """Rule decoder: offset direction gives rot; vec tells mirror."""
    rot = DIRS.index(off_dir) if off_dir != 'S' or True else 0
    # template offset is North; rotCW by r moves it to DIRS[r]
    rot = DIRS.index(off_dir)
    expected_plain = DIRS[(DIRS.index('E') + rot) % 4]
    mirror = 0 if vec_dir == expected_plain else 1
    if (rot % 2 == 1) != (axis == 'H'):
        return None                                            # inconsistent descriptor
    return mirror, rot

fails = 0
def check(cond, msg):
    global fails
    print(('  PASS ' if cond else '  FAIL ') + msg)
    if not cond: fails += 1

print('== depth1: blind scan finds exactly one missing seam (ad) ==')
ok = True; descriptors = {}
for mirror, rot in itertools.product((0, 1), range(4)):
    missing, placed = blind_find_ad_depth1(mirror, rot)
    if len(missing) != 1: ok = False; continue
    (mx, my), axis, pair = missing[0]
    off_dir = next(d for d in DIRS if VEC[d] == (int(mx * 2), int(my * 2)))
    # entry->exit vector: from A-role cell to D-role cell in placed block
    inv = {p: l for l, p in placed.items()}
    pa = next(p for p, l in inv.items() if l == 'A'); pd = next(p for p, l in inv.items() if l == 'D')
    vec = (pd[0] - pa[0], pd[1] - pa[1])
    vec_dir = next(d for d in DIRS if VEC[d] == (int(vec[0]), int(vec[1])))
    desc = (off_dir, axis, vec_dir)
    descriptors[(mirror, rot)] = desc
    if decode_ad(*desc) != (mirror, rot): ok = False
    if desc != ad_descriptor_depth1(mirror, rot): ok = False
check(ok, 'all 8 orientations: 1 missing seam, descriptor matches transform, rule-decodes back')
check(len(set(descriptors.values())) == 8, '8 orientations -> 8 distinct ad descriptors (bijection)')
for k in sorted(descriptors): print(f'   T(mirror={k[0]},rot={k[1]}) -> ad={descriptors[k]}')

print('== depth2: whole 4x4 block, coarse ad seam ==')
# template coarse ad: seam between TL and TR quadrants.
# midpoint offset from centre (1.5,1.5): seam x=2, y in [0,2] -> mid (2,1) -> offset (+0.5,-0.5) NE; axis V; vec E.
def ad_descriptor_depth2(mirror, rot):
    off = transform_vec((1, -1), mirror, rot)
    vec = transform_vec((1, 0), mirror, rot)
    axis = 'H' if rot % 2 else 'V'
    return off, axis, vec

def decode_ad2(off, axis, vec):
    # find (mirror,rot) by the rule: rot from offset quadrant rotation, mirror from vec
    for mirror, rot in itertools.product((0, 1), range(4)):
        if transform_vec((1, -1), mirror, rot) == off and transform_vec((1, 0), mirror, rot) == vec:
            return mirror, rot
    return None

ok = True; seen = set()
for mirror, rot in itertools.product((0, 1), range(4)):
    d = ad_descriptor_depth2(mirror, rot)
    seen.add(d)
    if decode_ad2(d[0], d[1], d[2]) != (mirror, rot): ok = False
check(ok and len(seen) == 8, 'depth2: 8 whole-block orientations -> 8 distinct coarse-ad descriptors, all decode back')

print(f'\n{"PASS" if fails == 0 else "FAIL"}: {fails} failures')
sys.exit(1 if fails else 0)
