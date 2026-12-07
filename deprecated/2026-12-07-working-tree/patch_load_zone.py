p='tools/tess_load.c'
s=open(p).read()

old = '''            uint32_t n_zones = (D + 63) / 64;
            if (n_zones == 0) n_zones = 1;
            if (n_zones > SHELL_FIELD_MAX_ZONES) n_zones = SHELL_FIELD_MAX_ZONES;
            sfcfg.n_zones = n_zones;
            for (uint32_t z = 0; z < n_zones; z++) {
                sfcfg.zones[z].n_shells = 1;
                sfcfg.zones[z].dims_per = D / n_zones;
                if (z == n_zones - 1) sfcfg.zones[z].dims_per += D % n_zones;
                if (sfcfg.zones[z].dims_per == 0) sfcfg.zones[z].dims_per = 1;
            }'''

new = '''            uint32_t n_shells = 12;
            if (D < 12) n_shells = 1;
            sfcfg.n_zones = 1;
            sfcfg.zones[0].n_shells = n_shells;
            sfcfg.zones[0].dims_per = D / n_shells;
            if (sfcfg.zones[0].dims_per == 0) sfcfg.zones[0].dims_per = 1;
            uint32_t used = sfcfg.zones[0].dims_per * n_shells;
                sfcfg.zones[sfcfg.n_zones].n_shells = 1;
                sfcfg.zones[sfcfg.n_zones].dims_per = D - used;
                sfcfg.n_zones++;
            }'''

assert old in s
s = s.replace(old, new, 1)
open(p, 'w').write(s)
print('done')
p='patch_load_zone.py'
lines=open(p).read().split('\n')
open(p,'w').write('\n'.join(lines))