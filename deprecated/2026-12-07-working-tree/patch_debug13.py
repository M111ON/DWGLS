p='tests/test_shell_roundtrip.c'
s=open(p).read()
old = '''        for (uint32_t i = 0; i < n_elems; i++) {
            uint64_t idx = base + i;'''
new = '''        for (uint32_t i = 0; i < n_elems; i++) {
                fprintf(stderr, "  i=64: slot=%u dec=%02x%02x%02x src=%02x%02x%02x\\n",
                    sf_ptr ? tess_shell_scatter(sf_ptr, 64) : 0,
                    decoded[64*cell_sz], decoded[64*cell_sz+1], decoded[64*cell_sz+2],
                    src_data[(base+64)*csz], src_data[(base+64)*csz+1], src_data[(base+64)*csz+2]);
            }
            uint64_t idx = base + i;'''
assert old in s
s=s.replace(old,new,1)
open(p,'w').write(s)
print('done')
p='patch_debug13.py'
lines=open(p).read().split('\n')
open(p,'w').write('\n'.join(lines))