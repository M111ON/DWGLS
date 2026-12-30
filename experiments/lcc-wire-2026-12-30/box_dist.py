"""box_dist.py — project a real bf16 tensor into 20736-slot boxes (18 tes x 1152)
and report how weights distribute inside the box: per-tes stats + ASCII map
of box 0 (144x144 downsampled 36x36 by block mean|w|).
"""
import json, struct, sys
import numpy as np

def load(path, name):
    with open(path, 'rb') as f:
        (n,) = struct.unpack('<Q', f.read(8)); hdr = json.loads(f.read(n)); off = 8 + n
    info = hdr[name]; s, e = info['data_offsets']
    mm = np.memmap(path, dtype=np.uint8, mode='r')
    raw = mm[off+s:off+e]
    u = np.frombuffer(raw, dtype='<u2').astype('<u4') << 16
    return u.view('<f4'), info['shape']

path = sys.argv[1]; name = sys.argv[2]
w, shape = load(path, name)
print(f'{name} shape={shape} elements={w.size}')
WIN = 20736
nbox = w.size // WIN
print(f'boxes={nbox} remainder={w.size % WIN}')
chars = ' .:-=+*#%@'
for b in [0, min(1, nbox-1)]:
    box = w[b*WIN:(b+1)*WIN].reshape(144, 144)
    m = np.abs(box).mean()
    print(f'\nbox {b}: mean|w|={m:.5f} std={box.std():.5f} min={box.min():.4f} max={box.max():.4f} zeros={np.mean(box==0)*100:.2f}%')
    # per-tes (18 x 1152 = 8 rows each of 144)
    tes_means = [np.abs(box[i*8:(i+1)*8]).mean() for i in range(18)]
    print('per-tes mean|w|:', ' '.join(f'{x:.4f}' for x in tes_means))
    # octant-ish quadrants
    q = [np.abs(box[:72,:72]).mean(), np.abs(box[:72,72:]).mean(), np.abs(box[72:,:72]).mean(), np.abs(box[72:,72:]).mean()]
    print('quadrant mean|w| TL TR BL BR:', ' '.join(f'{x:.4f}' for x in q))
    # ASCII map 36x36, block 4x4 mean, log-ish normalized by max
    small = np.abs(box).reshape(36,4,36,4).mean(axis=(1,3))
    mx = small.max()
    print(f'ASCII map box {b} (36x36, each cell 4x4 mean|w|, scale=max {mx:.4f}):')
    for r in range(36):
        line = ''.join(chars[min(9, int(small[r,c]/mx*9.99))] for c in range(36))
        print('  ' + line)
# global per-box summary
means = [np.abs(w[i*WIN:(i+1)*WIN]).mean() for i in range(nbox)]
print(f'\nall boxes mean|w|: min={min(means):.5f} max={max(means):.5f} ratio={max(means)/max(min(means),1e-12):.2f}x')
