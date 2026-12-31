/* geo_epicycle_chain.h — Epicycle ring chain: one codec, stacked rings.
 *
 * A "ring" is one field encoded as a rotating phasor: frequency `freq`
 * picks its orthogonal DFT bin, `phases` is its bound (number of phase
 * steps on the circle). Values are NOT fixed-size per stage: each ring
 * chooses its own bound (phases) as long as every value stays < phases;
 * gear (ring) count is unlimited. Widening the bound = more phases or a
 * bigger circle (EC_PHASE_BITS), never a new formula.
 *
 * Encode: waveform[t] = sum_rings exp(i * (freq_r * t * (M/L)
 *                                         + value_r * (M/phases_r)))
 * Decode (bottom-up peel): per bin, angle -> nearest phase -> value.
 * Rings are orthogonal, so each ring peels independently: decoding ring k
 * needs nothing from the others (sibling rings are the "residual" layer,
 * bottom-up path = parent walk of the chain).
 *
 * Integer phasor tables are built once on first use (single-threaded
 * assumption, same as the rest of the header-only core). Angle decode
 * uses atan2 — values are small integers, margin reported in phase
 * steps (0..0.5; larger = safer against noise).
 *
 * Proven configs (experiments/epicycle-seed-chain-probe):
 *   nibble rings  4 x Ring(k,16)          FP16 codes exact 65536/65536
 *   seed rings    Ring(1,256) Ring(2,4) Ring(3,64)  seed16 exact 150000/150000
 * Container placement (stride-37 scatter) stays owned by
 * geo_frame_seek.h / geo_tess_container.h — this header is the rings.
 */
#ifndef GEO_EPICYCLE_CHAIN_H
#define GEO_EPICYCLE_CHAIN_H

#include <stdint.h>
#include <stddef.h>
#include <math.h>

#ifndef EC_PHASE_BITS
#define EC_PHASE_BITS 10u
#endif
#define EC_M     (1u << EC_PHASE_BITS)   /* phase circle steps */
#ifndef EC_L
#define EC_L     8u                      /* waveform samples per code */
#endif
#define EC_AMP   (1 << 14)               /* phasor amplitude scale */

typedef struct {
    uint32_t freq;    /* DFT bin (1..) */
    uint32_t phases;  /* bound: values in [0, phases) */
} EcRing;

static int32_t ec_cos_tab[EC_M];
static int32_t ec_sin_tab[EC_M];
static int     ec_tabs_built = 0;

static inline void ec_build_tabs(void)
{
    if (ec_tabs_built) return;
    for (uint32_t i = 0; i < EC_M; i++) {
        double a = (double)i * (2.0 * 3.14159265358979323846) / (double)EC_M;
        ec_cos_tab[i] = (int32_t)lround(cos(a) * (double)EC_AMP);
        ec_sin_tab[i] = (int32_t)lround(sin(a) * (double)EC_AMP);
    }
    ec_tabs_built = 1;
}

/* Encode n_codes values-per-ring into waveforms.
 * fields: row-major [n_codes][n_rings] uint32 (each < its ring's phases).
 * wave:   [n_codes][EC_L][2] int32 (I,Q). */
static inline void ec_encode_chain(const uint32_t *fields, const EcRing *rings,
                                   uint32_t n_rings, uint32_t n_codes, int32_t *wave)
{
    ec_build_tabs();
    const uint32_t step_t = EC_M / EC_L;
    for (uint32_t c = 0; c < n_codes; c++) {
        int32_t *w = wave + (size_t)c * EC_L * 2;
        for (uint32_t t = 0; t < EC_L; t++) { w[t * 2] = 0; w[t * 2 + 1] = 0; }
        for (uint32_t r = 0; r < n_rings; r++) {
            uint32_t v = fields[(size_t)c * n_rings + r];
            uint32_t step_p = EC_M / rings[r].phases;
            for (uint32_t t = 0; t < EC_L; t++) {
                uint32_t ph = (rings[r].freq * t * step_t + v * step_p) & (EC_M - 1);
                w[t * 2]     += ec_cos_tab[ph];
                w[t * 2 + 1] += ec_sin_tab[ph];
            }
        }
    }
}

/* Peel ONE ring from encoded waveforms (bottom-up step).
 * wave: [n_codes][EC_L][2]. out: [n_codes] values in [0, ring.phases).
 * margin_min (nullable): worst decision margin in phase steps (0..0.5). */
static inline void ec_decode_ring(const int32_t *wave, EcRing ring,
                                  uint32_t n_codes, uint32_t *out,
                                  float *margin_min)
{
    ec_build_tabs();
    const uint32_t step_t = EC_M / EC_L;
    int32_t ctab[EC_L], stab[EC_L];
    for (uint32_t t = 0; t < EC_L; t++) {
        uint32_t ph = (-(int32_t)(ring.freq * t * step_t)) & (EC_M - 1);
        ctab[t] = ec_cos_tab[ph]; stab[t] = ec_sin_tab[ph];
    }
    float worst = 0.5f;
    const double two_pi = 2.0 * 3.14159265358979323846;
    for (uint32_t c = 0; c < n_codes; c++) {
        const int32_t *w = wave + (size_t)c * EC_L * 2;
        double Xr = 0.0, Xi = 0.0;
        for (uint32_t t = 0; t < EC_L; t++) {
            double zi = (double)w[t * 2], zq = (double)w[t * 2 + 1];
            Xr += zi * (double)ctab[t] - zq * (double)stab[t];
            Xi += zi * (double)stab[t] + zq * (double)ctab[t];
        }
        double ang = atan2(Xi, Xr) / two_pi * (double)ring.phases;
        double r = round(ang);
        double m = 0.5 - fabs(ang - r);
        if ((float)m < worst) worst = (float)m;
        int64_t v = (int64_t)r % (int64_t)ring.phases;
        if (v < 0) v += ring.phases;
        out[c] = (uint32_t)v;
    }
    if (margin_min) *margin_min = worst;
}

#endif /* GEO_EPICYCLE_CHAIN_H */
