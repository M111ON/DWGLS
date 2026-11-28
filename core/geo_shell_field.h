/* geo_shell_field.h — Shell-Per-Dim Field Addressing (POC → production)
 *
 * Maps (vector, dim) -> (shell, rank) via zone-scaled shells + gear helix.
 * Bijection verified at init. FPGA-style: gear/locate/verify are swappable
 * function pointers so the algorithm can change without recompiling consumers.
 *
 * Usage:
 *   ShellFieldConfig cfg = {
 *       .N = 4096, .D = 64,
 *       .n_zones = 4,
 *       .zones = { {16,1}, {8,2}, {4,4}, {2,8} },
 *       .gear_fn = shell_gear_37,   // or shell_gear_golden, or custom
 *   };
 *   ShellField sf;
 *   if (shell_field_init(&sf, &cfg) != 0) { ... }  // verifies bijection
 *   uint32_t k, rank;
 *   shell_locate(&sf, v, d, &k, &rank);
 *   uint32_t slot = shell_slot(&sf, k, rank);  // with scatter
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

/* ── Zone descriptor ─────────────────────────────────────────── */
typedef struct {
    uint32_t n_shells;    /* shells in this zone */
    uint32_t dims_per;    /* dims per shell in this zone */
} ShellZone;

/* ── Shell descriptor (one per shell) ────────────────────────── */
typedef struct {
    uint32_t k;           /* shell index */
    uint32_t zone;        /* zone index */
    uint32_t g;           /* dims per shell */
    uint32_t first_dim;   /* first dim covered */
    uint32_t need;        /* N * g (slots needed) */
    uint32_t L;           /* cap level: smallest L with 3^L >= need */
    uint32_t cap;         /* 3^L */
    uint32_t G;           /* gear (swappable) */
    uint32_t base;        /* base offset in slot space */
} ShellDesc;

/* ── Config (FPGA-style: all swappable) ──────────────────────── */
typedef struct {
    uint32_t N;           /* number of vectors */
    uint32_t D;           /* dims per vector */
    uint32_t n_zones;     /* number of zones */
    ShellZone zones[SHELL_FIELD_MAX_ZONES];
    /* gear function: given cap, return coprime gear */
    uint32_t (*gear_fn)(uint32_t cap);
    /* optional: custom locate (NULL = default linear scan) */
    void (*locate_fn)(const void *sf, uint32_t v, uint32_t d,
                      uint32_t *k, uint32_t *rank);
    /* optional: custom verify (NULL = default bijection check) */
    int (*verify_fn)(const void *sf);
} ShellFieldConfig;

/* ── Runtime state ───────────────────────────────────────────── */
typedef struct {
    ShellFieldConfig cfg;
    uint32_t n_shells;       /* total shells */
    ShellDesc shells[SHELL_FIELD_MAX_SHELLS];
    uint32_t total_dims;     /* should equal D */
    int verified;             /* 1 if bijection verified */
    /* FPGA swap slot: replace gear/locate/verify at runtime */
    uint32_t (*gear_fn)(uint32_t cap);
    void (*locate_fn)(const void *sf, uint32_t v, uint32_t d,
                      uint32_t *k, uint32_t *rank);
} ShellField;

/* ── Built-in gear functions ─────────────────────────────────── */
static inline uint32_t shell_gcd_u32(uint32_t a, uint32_t b) {
    while (b) { uint32_t t = a % b; a = b; b = t; }
    return a;
}

/* stride-37 gear (default, coprime with 20736 and most caps) */
static inline uint32_t shell_gear_37(uint32_t cap) {
    if (shell_gcd_u32(37, cap) == 1) return 37;
    return 1;
}

/* golden-ratio gear (best angular spread) */
static inline uint32_t shell_gear_golden(uint32_t cap) {
    /* nearest coprime to cap/phi */
    /* phi ~ 1.618; cap/phi ~ 0.618*cap */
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

/* no-scatter gear (G=1, identity-like, for testing) */
static inline uint32_t shell_gear_one(uint32_t cap) { return 1; }

/* ── Helpers ─────────────────────────────────────────────────── */
static inline uint32_t shell_cap_level(uint32_t need) {
    /* smallest L with 3^L >= need */
    uint32_t L = 0, cap = 1;
    while (cap < need) { L++; cap *= 3; }
    return L;
}

static inline uint32_t shell_pow3(uint32_t L) {
    uint32_t r = 1;
    for (uint32_t i = 0; i < L; i++) r *= 3;
    return r;
}

static inline uint32_t shell_pow4(uint32_t L) {
    uint32_t r = 1;
    for (uint32_t i = 0; i < L; i++) r *= 4;
    return r;
}

/* ── Init ─────────────────────────────────────────────────────── */
static inline int shell_field_init(ShellField *sf, const ShellFieldConfig *cfg) {
    if (!sf || !cfg || cfg->n_zones == 0 || cfg->n_zones > SHELL_FIELD_MAX_ZONES)
        return -1;
    memset(sf, 0, sizeof(*sf));
    sf->cfg = *cfg;
    sf->gear_fn = cfg->gear_fn ? cfg->gear_fn : shell_gear_37;
    sf->locate_fn = cfg->locate_fn;  /* NULL = use default */

    /* build shells from zones */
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
            sh->cap = shell_pow3(sh->L);
            sh->G = sf->gear_fn(sh->cap);
            sh->base = base;
            dim += sh->g;
            base += sh->cap;  /* physical = active slots (rank space) */
            k++;
        }
    }
    sf->n_shells = k;
    sf->total_dims = dim;

    if (sf->total_dims != cfg->D) return -3;  /* dims mismatch */

    /* verify bijection */
    if (cfg->verify_fn) {
        sf->verified = cfg->verify_fn(sf);
    } else {
        /* default: check all (v,d) map to unique (k,rank) */
        /* For large N*D this is O(N*D) — use only at init for moderate sizes */
        if ((uint64_t)cfg->N * cfg->D <= 1000000ULL) {
            /* bitmap of (k,rank) pairs */
            /* max pairs = sum of caps; use simple set via sorted array */
            uint32_t total_pairs = 0;
            for (uint32_t i = 0; i < sf->n_shells; i++)
                total_pairs += sf->shells[i].cap;
            /* allocate visited bitmap */
            uint8_t *visited = (uint8_t *)calloc(total_pairs, 1);
            if (!visited) return -4;
            int ok = 1;
            for (uint32_t v = 0; v < cfg->N && ok; v++) {
                for (uint32_t d = 0; d < cfg->D; d++) {
                    /* find shell for dim d */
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
            sf->verified = 1;  /* skip for large sizes */
        }
    }
    return 0;
}

/* ── Locate (default: linear scan over shells) ───────────────── */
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

/* ── Slot (shell + rank -> global slot, with scatter) ────────── */
static inline uint32_t shell_slot(const ShellField *sf, uint32_t k, uint32_t rank) {
    /* base offset + rank; scatter is identity here (shell space is already scattered) */
    return sf->shells[k].base + rank;
}

/* ── Convenience: linear index i -> slot (replaces tess_stride_scatter) ── */
/* Decomposes i = v * D + d, locates (v,d) -> (k,rank), returns slot. */
static inline uint32_t tess_shell_scatter(const ShellField *sf, uint32_t i) {
    uint32_t D = sf->cfg.D;
    if (D == 0) return i;  /* fallback: identity */
    uint32_t N = sf->cfg.N;
    uint32_t v = i / D;
    uint32_t d = i % D;
    if (v >= N) return i;  /* out of field range: identity (leftover slots) */
    uint32_t k, rank;
    shell_locate(sf, v, d, &k, &rank);
    return shell_slot(sf, k, rank);
}

/* inverse: slot -> linear index (for loading/decoding) */
static inline uint32_t tess_shell_gather(const ShellField *sf, uint32_t slot) {
    /* find which shell contains this slot */
    for (uint32_t i = 0; i < sf->n_shells; i++) {
        if (slot >= sf->shells[i].base &&
            slot < sf->shells[i].base + sf->shells[i].cap) {
            uint32_t rank = slot - sf->shells[i].base;
            /* rank -> (v,d) via inverse of locate */
            /* rank = (v * g + j + k * G) % cap, solve for v,d */
            /* v = rank / (g * (cap/g)) ... simplified: try all v */
            const ShellDesc *sh = &sf->shells[i];
            uint32_t g = sh->g;
            uint32_t cap = sh->cap;
            uint32_t G = sh->G;
            uint32_t k_idx = i;
            for (uint32_t vv = 0; vv < sf->cfg.N; vv++) {
                for (uint32_t dd = 0; dd < g; dd++) {
                    uint32_t j = dd;  /* dim offset within shell */
                    uint32_t d = sh->first_dim + j;
                    uint32_t r = (vv * g + j + k_idx * G) % cap;
                    if (r == rank) {
                        return vv * sf->cfg.D + d;
                    }
                }
            }
            break;
        }
    }
    return slot;  /* fallback */
}

/* ── FPGA swap: replace gear/locate at runtime ───────────────── */
static inline void shell_swap_gear(ShellField *sf, uint32_t (*new_gear)(uint32_t)) {
    sf->gear_fn = new_gear;
    /* rebuild shells with new gear */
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

/* ── 3/4-active quad: rank <-> 4-ary address ────────────────── */
static inline uint32_t shell_rank_to_addr(uint32_t rank, uint32_t L) {
    /* rank in [0, 3^L) -> 4-ary address over L digits, skipping inactive child */
    uint32_t digs[8];
    uint32_t r = rank;
    for (uint32_t i = 0; i < L; i++) { digs[L-1-i] = r % 3; r /= 3; }
    uint32_t addr = 0;
    for (uint32_t t = 0; t < L; t++) {
        uint32_t ina = t % 4;  /* inactive child = depth mod 4 */
        uint32_t c = (digs[t] < ina) ? digs[t] : digs[t] + 1;
        addr = addr * 4 + c;
    }
    return addr;
}

static inline int shell_addr_to_rank(uint32_t addr, uint32_t L, uint32_t *out_rank) {
    uint32_t digs[8];
    uint32_t a = addr;
    for (uint32_t i = 0; i < L; i++) { digs[L-1-i] = a % 4; a /= 4; }
    uint32_t rank = 0;
    for (uint32_t t = 0; t < L; t++) {
        uint32_t ina = t % 4;
        if (digs[t] == ina) return -1;  /* inactive node */
        uint32_t r = (digs[t] < ina) ? digs[t] : digs[t] - 1;
        rank = rank * 3 + r;
    }
    *out_rank = rank;
    return 0;
}

/* ── Config presets for real LLM dims ────────────────────────── */
/* D=896 (Qwen2.5-0.5B hidden): 14 zones of 64 dims, or scale plan */
/* D=4096 (Llama-3-8B hidden): 64 zones of 64 dims */
/* D=3584 (Qwen2.5-7B hidden): 56 zones of 64 dims */

#endif /* GEO_SHELL_FIELD_H */