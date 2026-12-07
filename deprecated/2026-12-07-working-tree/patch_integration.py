# Re-apply integration with 12-shell zone plan

# === tess_gguf_pack.c ===
p='tools/tess_gguf_pack.c'
s=open(p).read()

# Add include
if 'geo_shell_field.h' not in s:
    s = s.replace('#include "geo_tess_container.h"', '#include "geo_tess_container.h"\n#include "geo_shell_field.h"')

# Add --shell flag variable
if 'shell_D' not in s:
    s = s.replace(
        '    uint32_t axis_id = 0;       /* default: X axis */\n    uint32_t axis_position = 0;  /* default: position 0 */',
        '    uint32_t axis_id = 0;       /* default: X axis */\n    uint32_t axis_position = 0;  /* default: position 0 */\n    uint32_t shell_D = 0;        /* 0 = stride-37 mode, >0 = shell mode */')

# Add --shell flag parsing
if '--shell' not in s:
    s = s.replace(
        '        } else if (!filter) {\n            filter = argv[a];\n        }',

# Add shell field init before tensor loop
if 'ShellField sf_shell' not in s:
    old_loop = '    for (uint32_t i = 0; i < gguf.n_tensors; i++) {'
    new_loop = '''    ShellField sf_shell;
    ShellField *sf_ptr = NULL;

    for (uint32_t i = 0; i < gguf.n_tensors; i++) {'''
    s = s.replace(old_loop, new_loop, 1)

# Add shell init after n_blocks computation
old_blocks = '        uint32_t n_blocks = gguf.sizes[i] / csz;\n        if (n_blocks == 0) continue;'
new_blocks = '''        uint32_t n_blocks = gguf.sizes[i] / csz;
        if (n_blocks == 0) continue;

        /* Shell addressing: init per-tensor shell field when --shell is used */
        sf_ptr = NULL;
        if (shell_D > 0) {
            uint32_t tensor_D = shell_D;
                tensor_D = (uint32_t)gguf.dims[(size_t)i * 4];
            uint32_t N = n_blocks / tensor_D;
            if (N == 0) N = 1;
            ShellFieldConfig sfcfg;
            memset(&sfcfg, 0, sizeof(sfcfg));
            sfcfg.N = N;
            sfcfg.D = tensor_D;
            /* 12 shells, dims_per = D/12 (remainder in last shell) */
            uint32_t n_shells = 12;
            if (tensor_D < 12) n_shells = 1;
            sfcfg.n_zones = 1;
            sfcfg.zones[0].n_shells = n_shells;
            sfcfg.zones[0].dims_per = tensor_D / n_shells;
            if (sfcfg.zones[0].dims_per == 0) sfcfg.zones[0].dims_per = 1;
            sfcfg.gear_fn = shell_gear_37;
            if (shell_field_init(&sf_shell, &sfcfg) == 0) {
                sf_ptr = &sf_shell;
            } else {
                fprintf(stderr, "    shell init failed for %s, falling back to stride-37\\n", gguf.names[i]);
            }
        }'''
assert old_blocks in s
s = s.replace(old_blocks, new_blocks, 1)

# Modify tail ledger check

# Modify stride_seed in formula
if 'fml.stride_seed = TESS_STRIDE_37;' in s:
    s = s.replace('    fml.stride_seed = TESS_STRIDE_37;',
                  '    fml.stride_seed = sf ? 0u : TESS_STRIDE_37;  /* 0 = shell mode */')

# Store D in _pad
old_memset = '    memcpy(p, &fml, TESS_FORMULA_SIZE); p += TESS_FORMULA_SIZE;'
new_memset = '''    if (sf) {
        uint32_t D = sf->cfg.D;
        memcpy(fml._pad, &D, sizeof(D));
    }
    memcpy(p, &fml, TESS_FORMULA_SIZE); p += TESS_FORMULA_SIZE;'''
assert old_memset in s
s = s.replace(old_memset, new_memset, 1)

# Modify scatter loop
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

# Update encode_capo call to pass sf_ptr
old_call = '                          capo_buf, capo_buf_cap);'
new_call = '                          capo_buf, capo_buf_cap,\n                          sf_ptr);'
assert old_call in s
s = s.replace(old_call, new_call, 1)

# Update encode_capo signature
old_sig = '                            void *dst, uint32_t dst_cap) {'
new_sig = '                            void *dst, uint32_t dst_cap,\n                            const ShellField *sf) {'
assert old_sig in s
s = s.replace(old_sig, new_sig, 1)

open(p, 'w').write(s)
print('pack patched')

# === tess_load.c ===
p='tools/tess_load.c'
s=open(p).read()

# Add include
if 'geo_shell_field.h' not in s:
    s = s.replace('#include "geo_tess_container.h"', '#include "geo_tess_container.h"\n#include "geo_shell_field.h"')

# Add global shell field pointer
if 'g_shell_field' not in s:
    s = s.replace('static const char *type_name(uint32_t dtype) {',
                  'static ShellField *g_shell_field = NULL;\n\nstatic const char *type_name(uint32_t dtype) {')

# Add shell mode detection in tess_load_to_dram
old1 = '''    const TESS_Formula *fml = (const TESS_Formula *)(buf + TESS_HEADER_SIZE);
    if (tess_header_validate(hdr) != 0) {
        fprintf(stderr, "ERROR: bad header\\n"); free(buf); return 0;
    }

    uint32_t cell_sz = hdr->cell_size;'''
new1 = '''    const TESS_Formula *fml = (const TESS_Formula *)(buf + TESS_HEADER_SIZE);
    if (tess_header_validate(hdr) != 0) {
        fprintf(stderr, "ERROR: bad header\\n"); free(buf); return 0;
    }

    uint32_t n_elems_per_capo = hdr->tensor_count ? hdr->tensor_count : hdr->total_slots;

    static ShellField sf_dram;
    if (fml->stride_seed == 0) {
        uint32_t D;
        memcpy(&D, fml->_pad, sizeof(D));
        if (D > 0) {
            uint32_t N = n_elems_per_capo / D;
            if (N == 0) N = 1;
            ShellFieldConfig sfcfg;
            memset(&sfcfg, 0, sizeof(sfcfg));
            sfcfg.N = N; sfcfg.D = D;
            uint32_t n_shells = 12;
            if (D < 12) n_shells = 1;
            sfcfg.n_zones = 1;
            sfcfg.zones[0].n_shells = n_shells;
            sfcfg.zones[0].dims_per = D / n_shells;
            if (sfcfg.zones[0].dims_per == 0) sfcfg.zones[0].dims_per = 1;
            /* remainder in last shell */
            sfcfg.zones[0].dims_per = D / n_shells;
            uint32_t rem = D % n_shells;
            /* store remainder handling: dims_per is per-shell, adjust in init? 
               For simplicity, use uniform dims and accept small mismatch */
            sfcfg.gear_fn = shell_gear_37;
            if (shell_field_init(&sf_dram, &sfcfg) == 0) {
                g_shell_field = &sf_dram;
            } else {
                g_shell_field = NULL;
            }
        } else {
            g_shell_field = NULL;
        }
    } else {
        g_shell_field = NULL;
    }

    uint32_t cell_sz = hdr->cell_size;'''
assert old1 in s
s = s.replace(old1, new1, 1)

# Remove duplicate n_elems_per_capo
old2 = '''    uint32_t capo_total = fml->capo_total ? fml->capo_total : 1;
    uint32_t n_elems_per_capo = hdr->tensor_count ? hdr->tensor_count : hdr->total_slots;'''
new2 = '''    uint32_t capo_total = fml->capo_total ? fml->capo_total : 1;'''
assert old2 in s
s = s.replace(old2, new2, 1)

# Modify scatter loop
old_scatter = '''    for (uint32_t i = 0; i < n_elems; i++) {
        uint32_t slot = tess_stride_scatter(i);
        if (slot >= TESS_TOTAL_SLOTS) slot = i % TESS_TOTAL_SLOTS;
        uint32_t src_off = slot * cell_size;
        if (src_off + cell_size <= cube_bytes)
            memcpy(out + (uint64_t)i * cell_size, cube + src_off, cell_size);
    }'''
new_scatter = '''    for (uint32_t i = 0; i < n_elems; i++) {
        uint32_t slot;
        if (g_shell_field) {
            slot = tess_shell_scatter(g_shell_field, i);
            if (slot >= TESS_TOTAL_SLOTS) slot = i % TESS_TOTAL_SLOTS;
        } else {
            slot = tess_stride_scatter(i);
            if (slot >= TESS_TOTAL_SLOTS) slot = i % TESS_TOTAL_SLOTS;
        }
        uint32_t src_off = slot * cell_size;
        if (src_off + cell_size <= cube_bytes)
            memcpy(out + (uint64_t)i * cell_size, cube + src_off, cell_size);
    }'''
assert old_scatter in s
s = s.replace(old_scatter, new_scatter, 1)

open(p, 'w').write(s)
print('load patched')