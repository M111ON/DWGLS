p='tools/tess_gguf_pack.c'
s=open(p).read()

old = '''            uint32_t n_zones = (tensor_D + 63) / 64;
            if (n_zones == 0) n_zones = 1;
            if (n_zones > SHELL_FIELD_MAX_ZONES) n_zones = SHELL_FIELD_MAX_ZONES;
            sfcfg.n_zones = n_zones;
            for (uint32_t z = 0; z < n_zones; z++) {
                sfcfg.zones[z].n_shells = 1;
                sfcfg.zones[z].dims_per = tensor_D / n_zones;
                if (z == n_zones - 1) sfcfg.zones[z].dims_per += tensor_D % n_zones;
                if (sfcfg.zones[z].dims_per == 0) sfcfg.zones[z].dims_per = 1;
            }'''

new = '''            /* 12 shells, dims_per = D/12 (remainder in last shell) */
            uint32_t n_shells = 12;
            if (tensor_D < 12) n_shells = 1;
            sfcfg.n_zones = 1;
            sfcfg.zones[0].n_shells = n_shells;
            sfcfg.zones[0].dims_per = tensor_D / n_shells;
            if (sfcfg.zones[0].dims_per == 0) sfcfg.zones[0].dims_per = 1;'''

assert old in s, 'old not found'
s = s.replace(old, new, 1)

# Also need to handle remainder: add a second zone for remainder? 
# Simpler: just use 12 shells with D/12 dims (integer division, total may be < D).
# Fix: adjust last shell's dims_per to absorb remainder.
old2 = '''            sfcfg.zones[0].dims_per = tensor_D / n_shells;
            if (sfcfg.zones[0].dims_per == 0) sfcfg.zones[0].dims_per = 1;'''
new2 = '''            sfcfg.zones[0].dims_per = tensor_D / n_shells;
            if (sfcfg.zones[0].dims_per == 0) sfcfg.zones[0].dims_per = 1;
            /* remainder: add extra zone for leftover dims */
            uint32_t used = sfcfg.zones[0].dims_per * n_shells;
                sfcfg.zones[sfcfg.n_zones].n_shells = 1;
                sfcfg.zones[sfcfg.n_zones].dims_per = tensor_D - used;
                sfcfg.n_zones++;
            }'''
assert old2 in s
s = s.replace(old2, new2, 1)

open(p, 'w').write(s)
print('done')
p='patch_zone.py'
lines=open(p).read().split('\n')
open(p,'w').write('\n'.join(lines))