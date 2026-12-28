#pragma once
/* hbv_geo_stream139.h - workspace replacement layer for the broken
 * hb_tile_stream_mc() (round137 finding: HbFiboLutEntry / hb_fibo_lut_build
 * are defined nowhere in hbv_bundle, so the manifest path cannot compile).
 *
 * Fetch one HBV tile by global index g with pure geo arithmetic - no
 * HbManifest, no HbFiboLutEntry:
 *   cycle = g / HB_GEO_CYCLE_CAP (4096 = HB_MAX_TILES in hamburger_encode.h)
 *   local = g % HB_GEO_CYCLE_CAP
 *   layer = g / GEO_FULL (20736 main equation field; residual 6912 of the
 *           real 27648 field stays untouched - reshape reserve, owner round138)
 *   node  = g % GEO_FULL, tower = node/144, slot = node%144
 *   check geo_capo(slot, tower) == node on every fetch (fail-loud).
 * Cycle file path is printf-formatted from caller-supplied base format
 * (e.g. "hbv_mc_test_c%03u.gpx5"), never looked up in a manifest table.
 *
 * Requires before include: geo_jump.h (GEO_JUMP_INLINE), gpx5_container.h,
 * fibo_shell_walk.h, hamburger_classify.h, hamburger_pipe.h, hamburger_encode.h
 * (same order hb_tile_stream.h demanded, minus the missing fibo-lut types).
 */
#include <stdio.h>
#include <string.h>
#include <stdint.h>

#ifndef HB_GEO_CYCLE_CAP
#define HB_GEO_CYCLE_CAP 4096u   /* default: HB_MAX_TILES; override (e.g. 3456) to test tower-aligned caps */
#endif
#define HB_GEO_OK        0
#define HB_GEO_ERR_CAPO -10
#define HB_GEO_ERR_IO   -1
#define HB_GEO_ERR_NOLUT -2
#define HB_GEO_ERR_RANGE -3
#define HB_GEO_ERR_CORRUPT -4
#define HB_GEO_ERR_DECODE0 -5

typedef struct {
    uint32_t cycle, local, layer, node, tower, slot;
    uint32_t decoded_bytes;
} HbGeoAddr;

/* g -> geo address (pure arithmetic). Returns HB_GEO_ERR_CAPO if the CAPO
 * round-trip geo_capo(slot,tower)==node fails (must never happen). */
static inline int hb_geo_addr_of(uint32_t g, HbGeoAddr *a) {
    a->cycle = g / HB_GEO_CYCLE_CAP;
    a->local = g % HB_GEO_CYCLE_CAP;
    a->layer = g / GEO_FULL;
    a->node  = g % GEO_FULL;
    a->tower = a->node / GEO_TOWER;
    a->slot  = a->node % GEO_TOWER;
    return (geo_capo(a->slot, a->tower) == a->node) ? HB_GEO_OK : HB_GEO_ERR_CAPO;
}

/* Fetch tile g into out (>= HB_TILE_SZ_MAX bytes). base_fmt contains one
 * %03u-style cycle specifier. addr (optional) receives the geo address. */
static inline int hb_geo_fetch_tile(const char *base_fmt, uint32_t g,
                                    uint8_t *out, HbGeoAddr *addr) {
    HbGeoAddr a;
    int rc = hb_geo_addr_of(g, &a);
    if (rc != HB_GEO_OK) return rc;
    char path[256];
    snprintf(path, sizeof path, base_fmt, a.cycle);
    Gpx5File gf;
    if (gpx5_open(path, &gf) != 0) return HB_GEO_ERR_IO;
    if (!(gf.hdr.flags & GPX5_LUT_WARM)) { gpx5_close(&gf); return HB_GEO_ERR_NOLUT; }
    if (a.local >= gf.hdr.n_tiles) { gpx5_close(&gf); return HB_GEO_ERR_RANGE; }
    uint32_t seed = gpx5_seed_local(gf.hdr.global_seed, a.local);
    uint16_t hil = gpx5_hilbert_entry(seed, (uint16_t)a.local);
    HbDispatch disp = hb_dispatch(hil, gf.pipes);
    uint32_t off = gf.lut[a.local].invert_offset;
    memset(out, 0, HB_TILE_SZ_MAX);
    uint32_t decoded = 0;
    if (off == 0xFFFFFFFFu) { /* clear tile: prediction via set data */
        uint32_t set_sz = 0;
        const uint8_t *set_data = gpx5_tile_set_data(&gf, (uint16_t)a.local, &set_sz);
        if (set_data && set_sz > 0u)
            decoded = hb_codec_invert(disp.codec, 0u, set_data, set_sz, out, HB_TILE_SZ_MAX, seed);
    } else {
        if (off >= gf.raw_sz) { gpx5_close(&gf); return HB_GEO_ERR_CORRUPT; }
        const uint8_t *inv = gf.raw + off;
        uint32_t remain = gf.raw_sz - off;
        if (remain < HB_INV_HDR_SZ) { gpx5_close(&gf); return HB_GEO_ERR_CORRUPT; }
        uint8_t ttype = inv[2];
        uint16_t res_sz = (uint16_t)((inv[3] << 8) | inv[4]);
        if ((uint32_t)HB_INV_HDR_SZ + res_sz > remain) { gpx5_close(&gf); return HB_GEO_ERR_CORRUPT; }
        decoded = hb_codec_invert(disp.codec, ttype, inv + HB_INV_HDR_SZ, res_sz, out, HB_TILE_SZ_MAX, seed);
    }
    gpx5_close(&gf);
    if (decoded == 0u) return HB_GEO_ERR_DECODE0;
    a.decoded_bytes = decoded;
    if (addr) *addr = a;
    return HB_GEO_OK;
}

/* --- Round203: Hilbert4 focus traversal (opt-in) -----------------------
 * With HB_GEO_USE_HILBERT4 defined (and DWGLS core/ on the include path),
 * focus walks the 144 slots of one tower in h4_slot_order_12 order:
 * step 0..143 -> slot, slot -> step, node = tower*144 + slot(step).
 * Address arithmetic above is untouched; this only orders the walk.
 * Returns 0xFFFFFFFFu out of range. */
#ifdef HB_GEO_USE_HILBERT4
#include "geo_hilbert4x4_202.h"
static inline uint32_t hb_geo_focus_slot(uint32_t step) { return h4_slot_at_step_12(step); }
static inline uint32_t hb_geo_focus_step(uint32_t slot) { return h4_step_of_slot_12(slot); }
static inline uint32_t hb_geo_focus_node(uint32_t tower, uint32_t step)
{
    uint32_t s = h4_slot_at_step_12(step);
    return (s == 0xFFFFFFFFu) ? 0xFFFFFFFFu : tower * GEO_TOWER + s;
}
#endif
