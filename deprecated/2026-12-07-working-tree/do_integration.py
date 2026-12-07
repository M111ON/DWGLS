# Integration patch for 12-based shell addressing
p = 'tools/tess_gguf_pack.c'
s = open(p).read()

# 1. Add include
s = s.replace('#include "geo_tess_container.h"', '#include "geo_tess_container.h"\n#include "geo_shell_field.h"')

# 2. Add --shell flag variable
s = s.replace(
    '    uint32_t axis_id = 0;       /* default: X axis */\n    uint32_t axis_position = 0;  /* default: position 0 */',
    '    uint32_t axis_id = 0;       /* default: X axis */\n    uint32_t axis_position = 0;  /* default: position 0 */\n    uint32_t shell_D = 0;        /* 0 = stride-37, >0 = shell mode */')

# 3. Add --shell flag parsing
old_parse = '        } else if (!filter) {\n            filter = argv[a];\n        }'
             '            shell_D = (uint32_t)atoi(argv[a + 1]);\n'
             '            a++;\n'
             '        } else if (!filter) {\n'
             '            filter = argv[a];\n'
             '        }')
assert old_parse in s
s = s.replace(old_parse, new_parse)

# 4. Add shell field init before tensor loop
old_loop = '    for (uint32_t i = 0; i < gguf.n_tensors; i++) {'
new_loop = ('    ShellField sf_shell;\n'
            '    ShellField *sf_ptr = NULL;\n\n'
            '    for (uint32_t i = 0; i < gguf.n_tensors; i++) {')
assert old_loop in s
s = s.replace(old_loop, new_loop, 1)

# 5. Add shell init after n_blocks
old_blocks = '        uint32_t n_blocks = gguf.sizes[i] / csz;\n        if (n_blocks == 0) continue;'
new_blocks = ('        uint32_t n_blocks = gguf.sizes[i] / csz;\n'
              '        if (n_blocks == 0) continue;\n'
              '\n'
              '        sf_ptr = NULL;\n'
              '        if (shell_D > 0) {\n'
              '            uint32_t tensor_D = shell_D;\n'
              '                tensor_D = (uint32_t)gguf.dims[(size_t)i * 4];\n'
              '            uint32_t N = n_blocks / tensor_D;\n'
              '            if (N == 0) N = 1;\n'
              '            ShellFieldConfig sfcfg;\n'
              '            memset(&sfcfg, 0, sizeof(sfcfg));\n'
              '            sfcfg.N = N;\n'
              '            sfcfg.D = tensor_D;\n'
              '            uint32_t n_shells = 12;\n'
              '            if (tensor_D < 12) n_shells = 1;\n'
              '            sfcfg.n_zones = 1;\n'
              '            sfcfg.zones[0].n_shells = n_shells;\n'
              '            sfcfg.zones[0].dims_per = tensor_D / n_shells;\n'
              '            if (sfcfg.zones[0].dims_per == 0) sfcfg.zones[0].dims_per = 1;\n'
              '            sfcfg.gear_fn = shell_gear_37;\n'
              '            if (shell_field_init(&sf_shell, &sfcfg) == 0) {\n'
              '                sf_ptr = &sf_shell;\n'
              '            } else {\n'
              '                fprintf(stderr, "    shell init failed for %s\\n", gguf.names[i]);\n'
              '            }\n'
              '        }')
assert old_blocks in s
s = s.replace(old_blocks, new_blocks, 1)

# 6. Tail ledger check: skip in shell mode

# 7. stride_seed in formula
s = s.replace('    fml.stride_seed = TESS_STRIDE_37;',
              '    fml.stride_seed = sf ? 0u : TESS_STRIDE_37;')

# 8. Store D in _pad
old_memset = '    memcpy(p, &fml, TESS_FORMULA_SIZE); p += TESS_FORMULA_SIZE;'
new_memset = ('    if (sf) {\n'
              '        uint32_t D = sf->cfg.D;\n'
              '        memcpy(fml._pad, &D, sizeof(D));\n'
              '    }\n'
              '    memcpy(p, &fml, TESS_FORMULA_SIZE); p += TESS_FORMULA_SIZE;')
assert old_memset in s
s = s.replace(old_memset, new_memset, 1)

# 9. Scatter loop
old_scatter = '''    for (uint32_t i = 0; i < n_elems; i++) {
        uint32_t slot = tess_stride_scatter_in(i, eff_slots);
        uint32_t off = slot * cell_size;
        if (off + cell_size <= cube_bytes)
            memcpy(cube + off, src_b + (uint64_t)i * cell_size, cell_size);
    }'''
new_scatter = '''    for (uint32_t i = 0; i < n_elems; i++) {
        uint32_t slot;
        if (sf) {
            slot = tess_shell_scatter(sf, i);
            if (slot >= eff_slots) slot = i % eff_slots;
        } else {
            slot = tess_stride_scatter_in(i, eff_slots);
        }
        uint32_t off = slot * cell_size;
        if (off + cell_size <= cube_bytes)
            memcpy(cube + off, src_b + (uint64_t)i * cell_size, cell_size);
    }'''
assert old_scatter in s
s = s.replace(old_scatter, new_scatter, 1)

# 10. Update encode_capo call
old_call = '                          capo_buf, capo_buf_cap);'
new_call = '                          capo_buf, capo_buf_cap,\n                          sf_ptr);'
assert old_call in s
s = s.replace(old_call, new_call, 1)

# 11. Update encode_capo signature
old_sig = '                            void *dst, uint32_t dst_cap) {'
new_sig = '                            void *dst, uint32_t dst_cap,\n                            const ShellField *sf) {'
assert old_sig in s
s = s.replace(old_sig, new_sig, 1)

open(p, 'w').write(s)
print('pack patched OK')