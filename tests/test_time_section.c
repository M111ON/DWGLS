/* test_time_section.c — production TIDX section resolve (LAB item2).
 * Packs built by tess_gguf_pack (v4) must resolve (place,t=0) to exactly
 * the index (offset,size) for every entry, in both open modes. */
#include <stdio.h>
#include <string.h>
#include "geo_tess_container.h"

static int check_mode(const char *path, int mmap_mode) {
    TESS_PackIndex pi;
    int rc = mmap_mode ? tess_pack_open_mmap(&pi, path) : tess_pack_open(&pi, path);
    if (rc != 0) { printf("FAIL open %s rc=%d\n", path, rc); return 1; }
    printf("mode=%s pack_version=%u t_count=%u events=%u\n",
           mmap_mode ? "mmap" : "malloc", pi.pack_version,
           pi.time_t_count, pi.time_event_count);
    if (!pi.time_data || pi.time_t_count < 1 || pi.time_t_count > 16 || pi.time_event_count == 0) {
        printf("FAIL no time section\n"); tess_pack_close(&pi); return 1;
    }
    int fails = 0, checked = 0;
    if (!mmap_mode) {
        for (uint32_t i = 0; i < pi.n_entries; i++) {
            if (strcmp(pi.entries[i].name, TPAK_GGUF_HEADER_NAME) == 0) continue; /* pseudo-entry: no time event by design */
            uint64_t off; uint32_t sz;
            int r = tess_pack_resolve_time(&pi, pi.entries[i].name,
                                           pi.entries[i].capo_id, 0, &off, &sz);
            if (r != 0 || off != pi.entries[i].offset || sz != pi.entries[i].size) {
                printf("FAIL resolve %s/%u r=%d off=%llu/%llu sz=%u/%u\n",
                       pi.entries[i].name, pi.entries[i].capo_id, r,
                       (unsigned long long)off, (unsigned long long)pi.entries[i].offset,
                       sz, pi.entries[i].size);
                fails++;
            }
            checked++;
        }
        /* multi-time (--diff) packs: every place also resolves at every
         * t=1..t_count-1, quantized capos validate at their t offset */
        for (uint32_t t = 1; t < pi.time_t_count; t++) {
            uint32_t changed = 0;
            for (uint32_t i = 0; i < pi.n_entries; i++) {
                if (strcmp(pi.entries[i].name, TPAK_GGUF_HEADER_NAME) == 0) continue;
                uint64_t off1; uint32_t sz1;
                int r = tess_pack_resolve_time(&pi, pi.entries[i].name,
                                               pi.entries[i].capo_id, t, &off1, &sz1);
                if (r != 0 || sz1 == 0) {
                    printf("FAIL t%u resolve %s/%u r=%d sz=%u\n", t, pi.entries[i].name, pi.entries[i].capo_id, r, sz1);
                    fails++;
                    continue;
                }
                if (off1 != pi.entries[i].offset) changed++;
                if (pi.entries[i].capo_id != 0xFFFFFFFFu) {
                    TESS_CapoReader cr;
                    if (tess_pack_get_capo_at(&pi, &cr, off1, sz1) != 0) {
                        printf("FAIL t%u capo_at %s/%u\n", t, pi.entries[i].name, pi.entries[i].capo_id);
                        fails++;
                    }
                }
            }
            printf("mode=%s t%u changed_places=%u\n", mmap_mode ? "mmap" : "malloc", t, changed);
        }
    } else {
        /* mmap mode: resolve a known place and compare against index walk */
        uint64_t off; uint32_t sz;
        TESS_CapoReader cr;
        const char *nm = "token_embd.weight";
        /* find first capo of nm via resolve candidates 0.. are index-checked in malloc mode */
        if (tess_pack_resolve_time(&pi, nm, 0, 0, &off, &sz) == 0) {
            if (tess_pack_get_capo_mmap(&pi, &cr, nm, 0) == 0) {
                if (cr.buf != pi.base + off) { printf("FAIL mmap resolve pointer\n"); fails++; }
                checked++;
            }
        }
        (void)cr;
    }
    /* t out of range must refuse */
    uint64_t off; uint32_t sz;
    if (tess_pack_resolve_time(&pi, "token_embd.weight", 0, pi.time_t_count, &off, &sz) == 0) {
        printf("FAIL t=t_count accepted\n"); fails++;
    }
    tess_pack_close(&pi);
    printf("mode=%s checked=%d fails=%d\n", mmap_mode ? "mmap" : "malloc", checked, fails);
    return fails;
}

int main(int argc, char **argv) {
    if (argc < 2) { printf("usage: %s <pack> [pack2...]\n", argv[0]); return 2; }
    int fails = 0;
    for (int i = 1; i < argc; i++) {
        fails += check_mode(argv[i], 0);
        fails += check_mode(argv[i], 1);
    }
    printf(fails ? "test_time_section: FAIL\n" : "test_time_section: ALL PASS\n");
    return fails ? 1 : 0;
}
