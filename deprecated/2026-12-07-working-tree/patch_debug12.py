p='tools/tess_gguf_pack.c'
s=open(p).read()
old = '''        uint32_t off = slot * cell_size;
        if (off + cell_size <= cube_bytes)
            memcpy(cube + off, src_b + (uint64_t)i * cell_size, cell_size);'''
new = '''        uint32_t off = slot * cell_size;
        if (i == 160) fprintf(stderr, "DEBUG3: i=160 slot=%u src_b[0..3]=%02x%02x%02x%02x\\n", slot, src_b[0], src_b[1], src_b[2], src_b[3]);
        if (off + cell_size <= cube_bytes)
            memcpy(cube + off, src_b + (uint64_t)i * cell_size, cell_size);'''
assert old in s, 'old not found'
s=s.replace(old,new,1)
open(p,'w').write(s)
print('done')
p='patch_debug12.py'
lines=open(p).read().split('\n')
open(p,'w').write('\n'.join(lines))