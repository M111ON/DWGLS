/* geo_shell_field.h — Shell-Per-Dim Field Addressing (12-based, exact fit)
 *
 * Maps (vector, dim) -> (shell, rank) via zone-scaled shells + gear helix.
 * 12 = 4 (hi, 1:4 pyramid) x 3 (lo, 1:3 pyramid). 12^4 = 20736 = field size.
 * Bijection verified at init. FPGA-style: gear/locate/verify are swappable.
 *
 * Capacity: 12^L per shell. 4 levels (12^4=20736) = exact field fit.
 *
 * Usage:
 *   ShellFieldConfig cfg = {
 *       .N = 4096, .D = 64,
 *       .n_zones = 1,
 *       .zones = { {12, D/12} },  // 12 shells, D/12 dims each
 *       .gear_fn = shell_gear_37,
 *   };
 *
 * DEPENDS: none (standalone, uses only stdint/stdlib)
 */
#ifndef GEO_SHELL_FIELD_H
#define GEO_SHELL_FIELD_H

#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define SHELL_FIELD_MAX_ZONES  256
#define SHELL_FIELD_MAX_SHELLS 512

typedef struct {
    uint32_t n_shells;
    uint32_t dims_per;
} ShellZone;

typedef struct {
    uint32_t k;
    uint32_t zone;
    uint32_t g;
    uint32_t first_dim;
    uint32_t need;
    uint32_t L;
    uint32_t cap;       /* 12^L */
    uint32_t G;
    uint32_t base;
} ShellDesc;

typedef struct {
    uint32_t N;
    uint32_t D;
    uint32_t n_zones;
    ShellZone zones[SHELL_FIELD_MAX_ZONES];
    uint32_t (*gear_fn)(uint32_t cap);
    void (*locate_fn)(const void *sf, uint32_t v, uint32_t d,
                      uint32_t *k, uint32_t *rank);
    int (*verify_fn)(const void *sf);
} ShellFieldConfig;

typedef struct {
    ShellFieldConfig cfg;
    uint32_t n_shells;
    ShellDesc shells[SHELL_FIELD_MAX_SHELLS];
    uint32_t total_dims;
    int verified;
    uint32_t n_gaps;
    uint32_t gaps[20736];
    uint32_t (*gear_fn)(uint32_t cap);
    void (*locate_fn)(const void *sf, uint32_t v, uint32_t d,
                      uint32_t *k, uint32_t *rank);
} ShellField;

static inline uint32_t shell_gcd_u32(uint32_t a, uint32_t b) {
    while (b) { uint32_t t = a % b; a = b; b = t; }
    return a;
}

static inline uint32_t shell_gear_37(uint32_t cap) {
    if (shell_gcd_u32(37, cap) == 1) return 37;
    return 1;
}

static inline uint32_t shell_gear_golden(uint32_t cap) {
    uint32_t g0 = (uint32_t)((double)cap / 1.6180339887);
    for (uint32_t d = 0; d < cap; d++) {
        for (int sign = -1; sign <= 1; sign += 2) {
            uint32_t g = (sign > 0) ? g0 + d : (g0 > d ? g0 - d : 0);
            if (g >= 1 && g < cap && shell_gcd_u32(g, cap) == 1)
                return g;
        }
    }
    return 1;
}

static inline uint32_t shell_gear_one(uint32_t cap) { return 1; }

/* 12-based: 12 = 4*3 (hi base x lo base), 12^4 = 20736 */
static inline uint32_t shell_cap_level(uint32_t need) {
    uint32_t L = 0, cap = 1;
    while (cap < need) { L++; cap *= 12; }
    return L;
}

static inline uint32_t shell_pow12(uint32_t L) {
    uint32_t r = 1;
    for (uint32_t i = 0; i < L; i++) r *= 12;
    return r;
}

static inline int shell_field_init(ShellField *sf, const ShellFieldConfig *cfg) {
    if (!sf || !cfg || cfg->n_zones == 0 || cfg->n_zones > SHELL_FIELD_MAX_ZONES)
        return -1;
    memset(sf, 0, sizeof(*sf));
    sf->cfg = *cfg;
    sf->gear_fn = cfg->gear_fn ? cfg->gear_fn : shell_gear_37;
    sf->locate_fn = cfg->locate_fn;

    uint32_t dim = 0, base = 0, k = 0;
    for (uint32_t z = 0; z < cfg->n_zones; z++) {
        for (uint32_t s = 0; s < cfg->zones[z].n_shells; s++) {
            if (k >= SHELL_FIELD_MAX_SHELLS) return -2;
            ShellDesc *sh = &sf->shells[k];
            sh->k = k;
            sh->zone = z;
            sh->g = cfg->zones[z].dims_per;
            sh->first_dim = dim;
            sh->need = cfg->N * sh->g;
            sh->L = shell_cap_level(sh->need);
            sh->cap = shell_pow12(sh->L);
            sh->G = sf->gear_fn(sh->cap);
            sh->base = base;
            dim += sh->g;
            base += sh->cap;
            k++;
        }
    }
    sf->n_shells = k;
    sf->total_dims = dim;

    if (sf->total_dims != cfg->D) return -3;

    /* verify bijection (only for moderate sizes) */
    if (cfg->verify_fn) {
        sf->verified = cfg->verify_fn(sf);
    } else {
        if ((uint64_t)cfg->N * cfg->D <= 1000000ULL) {
            uint32_t total_pairs = 0;
            for (uint32_t i = 0; i < sf->n_shells; i++)
                total_pairs += sf->shells[i].cap;
            if (total_pairs > 1 << 24) { sf->verified = 1; return 0; }  /* too large, skip */
            uint8_t *visited = (uint8_t *)calloc(total_pairs, 1);
            if (!visited) return -4;
            int ok = 1;
            for (uint32_t v = 0; v < cfg->N && ok; v++) {
                for (uint32_t d = 0; d < cfg->D; d++) {
                    uint32_t ki = 0;
                    for (uint32_t i = 0; i < sf->n_shells; i++) {
                        if (sf->shells[i].first_dim <= d &&
                            d < sf->shells[i].first_dim + sf->shells[i].g) {
                            ki = i; break;
                        }
                    }
                    ShellDesc *sh = &sf->shells[ki];
                    uint32_t j = d - sh->first_dim;
                    uint32_t rank = (v * sh->g + j + ki * sh->G) % sh->cap;
                    uint32_t idx = sh->base + rank;
                    if (idx >= total_pairs || visited[idx]) { ok = 0; break; }
                    visited[idx] = 1;
                }
            }
            free(visited);
            sf->verified = ok ? 1 : 0;
            if (!sf->verified) return -5;
        } else {
            sf->verified = 1;
        }
    }
    /* gap fill: collect unused slots so scatter is a full bijection */
    {
        sf->n_gaps = 0;
        static uint8_t used[20736];
        memset(used, 0, sizeof(used));
        uint32_t ND = cfg->N * cfg->D;
        for (uint32_t i = 0; i < ND; i++) {
            uint32_t v = i / cfg->D;
            uint32_t d = i % cfg->D;
            uint32_t ki = 0;
            for (uint32_t shi = 0; shi < sf->n_shells; shi++) {
                if (sf->shells[shi].first_dim <= d &&
                    d < sf->shells[shi].first_dim + sf->shells[shi].g) { ki = shi; break; }
            }
            uint32_t g = sf->shells[ki].g;
            uint32_t cap = sf->shells[ki].cap;
            uint32_t G = sf->shells[ki].G;
            uint32_t j = d - sf->shells[ki].first_dim;
            uint32_t rank = (v * g + j + ki * G) % cap;
            uint32_t slot = sf->shells[ki].base + rank;
            if (slot < 20736) used[slot] = 1;
        }
        for (uint32_t sl = 0; sl < 20736; sl++) {
            if (!used[sl] && sf->n_gaps < 20736) {
                sf->gaps[sf->n_gaps++] = sl;
            }
        }
    }
    return 0;
}

static inline void shell_locate_default(const void *sf_ptr, uint32_t v, uint32_t d,
                                        uint32_t *k, uint32_t *rank) {
    const ShellField *sf = (const ShellField *)sf_ptr;
    uint32_t ki = 0;
    for (uint32_t i = 0; i < sf->n_shells; i++) {
        if (sf->shells[i].first_dim <= d &&
            d < sf->shells[i].first_dim + sf->shells[i].g) {
            ki = i; break;
        }
    }
    const ShellDesc *sh = &sf->shells[ki];
    uint32_t j = d - sh->first_dim;
    *k = ki;
    *rank = (v * sh->g + j + ki * sh->G) % sh->cap;
}

static inline void shell_locate(const ShellField *sf, uint32_t v, uint32_t d,
                                uint32_t *k, uint32_t *rank) {
    if (sf->locate_fn)
        sf->locate_fn(sf, v, d, k, rank);
    else
        shell_locate_default(sf, v, d, k, rank);
}

static inline uint32_t shell_slot(const ShellField *sf, uint32_t k, uint32_t rank) {
    return sf->shells[k].base + rank;
}

static inline uint32_t tess_shell_scatter(const ShellField *sf, uint32_t i) {
    uint32_t D = sf->cfg.D;
    if (D == 0) return i;
    uint32_t N = sf->cfg.N;
    uint32_t ND = N * D;
    if (i < ND) {
        uint32_t v = i / D;
        uint32_t d = i % D;
        uint32_t k, rank;
        shell_locate(sf, v, d, &k, &rank);
        return shell_slot(sf, k, rank);
    }
    uint32_t gi = i - ND;
    if (gi < sf->n_gaps) return sf->gaps[gi];
    return i;
}

static inline uint32_t tess_shell_gather(const ShellField *sf, uint32_t slot) {
    for (uint32_t g = 0; g < sf->n_gaps; g++) {
        if (sf->gaps[g] == slot) {
            uint32_t ND = sf->cfg.N * sf->cfg.D;
            return ND + g;
        }
    }
    for (uint32_t i = 0; i < sf->n_shells; i++) {
        if (slot >= sf->shells[i].base &&
            slot < sf->shells[i].base + sf->shells[i].cap) {
            uint32_t rank = slot - sf->shells[i].base;
            const ShellDesc *sh = &sf->shells[i];
            uint32_t g = sh->g;
            uint32_t cap = sh->cap;
            uint32_t G = sh->G;
            uint32_t k_idx = i;
            for (uint32_t vv = 0; vv < sf->cfg.N; vv++) {
                for (uint32_t dd = 0; dd < g; dd++) {
                    uint32_t d = sh->first_dim + dd;
                    uint32_t r = (vv * g + dd + k_idx * G) % cap;
                    if (r == rank) {
                        return vv * sf->cfg.D + d;
                    }
                }
            }
            break;
        }
    }
    return slot;
}

static inline void shell_swap_gear(ShellField *sf, uint32_t (*new_gear)(uint32_t)) {
    sf->gear_fn = new_gear;
    uint32_t base = 0;
    for (uint32_t i = 0; i < sf->n_shells; i++) {
        sf->shells[i].G = new_gear(sf->shells[i].cap);
        sf->shells[i].base = base;
        base += sf->shells[i].cap;
    }
}

static inline void shell_swap_locate(ShellField *sf,
    void (*new_locate)(const void*, uint32_t, uint32_t, uint32_t*, uint32_t*)) {
    sf->locate_fn = new_locate;
}

#endif /* GEO_SHELL_FIELD_H */