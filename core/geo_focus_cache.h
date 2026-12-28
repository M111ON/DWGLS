#pragma once
#ifndef GEO_FOCUS_CACHE_H
#define GEO_FOCUS_CACHE_H
/*
 * geo_focus_cache.h — VRAM focus-slot policy (Stage2, pure CPU logic).
 *
 * Hardware truth measured rounds195/199/206/208 (RTX 5060 Ti):
 *  - a miss costs one upload at bulk PCIe ~21-25 GB/s;
 *  - a hit costs nothing more (bytes already resident);
 *  - reuse>=2 breaks even; dense cyclic access (every block every
 *    token) at K<all is catastrophic thrash.
 * So the policy's job is accounting + victim choice + prefetch
 * one step ahead (owner glasses: neighbors known, not fetched).
 *
 * Owner pin rule (rounds158/161): pinned blocks are NEVER evicted;
 * their view size shrinks with pointer distance instead
 * (geo_tent_view.h). Unpinned slots follow LRU.
 *
 * This header owns NO CUDA and NO data: it answers, for a sequence
 * of block ids, hit/miss, victim slot, bytes uploaded, and resident
 * set. The CUDA runner (Stage3) executes the answers.
 */
#include <stdint.h>
#include <stddef.h>
#include <string.h>

#define GEO_FC_MAX_SLOTS 4096u
#define GEO_FC_MAX_BLOCKS 65536u

typedef struct {
    uint32_t n_slots;
    uint32_t slot_block[GEO_FC_MAX_SLOTS]; /* block id or UINT32_MAX */
    uint64_t slot_last[GEO_FC_MAX_SLOTS];  /* LRU tick */
    uint8_t  slot_pinned[GEO_FC_MAX_SLOTS];
    /* block -> slot reverse map, block ids must be < n_blocks */
    uint32_t n_blocks;
    int32_t  block_slot[GEO_FC_MAX_BLOCKS];
    uint64_t tick;
    uint64_t hits, misses, bytes_uploaded;
} GeoFocusCache;

typedef struct {
    int hit;              /* 1 resident, 0 was a miss */
    uint32_t slot;        /* slot holding the block after access */
    int32_t evicted;      /* block evicted for this miss, -1 none */
    int refused;          /* 1 = every slot pinned, cannot place */
} GeoFCResult;

static inline void geo_fc_init(GeoFocusCache *c, uint32_t n_slots,
                               uint32_t n_blocks)
{
    memset(c, 0, sizeof(*c));
    c->n_slots = n_slots > GEO_FC_MAX_SLOTS ? GEO_FC_MAX_SLOTS : n_slots;
    c->n_blocks = n_blocks > GEO_FC_MAX_BLOCKS ? GEO_FC_MAX_BLOCKS
                                               : n_blocks;
    for (uint32_t i = 0; i < c->n_slots; i++) c->slot_block[i] = UINT32_MAX;
    for (uint32_t i = 0; i < c->n_blocks; i++) c->block_slot[i] = -1;
}

static inline void geo_fc_pin(GeoFocusCache *c, uint32_t slot, int pinned)
{
    if (slot < c->n_slots) c->slot_pinned[slot] = pinned ? 1 : 0;
}

/* access one block. block_bytes counted on miss. Prefetch hint:
 * geo_fc_prefetch() places without counting an access. */
static inline GeoFCResult geo_fc_access(GeoFocusCache *c, uint32_t block,
                                        uint64_t block_bytes)
{
    GeoFCResult r; memset(&r, 0, sizeof(r)); r.evicted = -1;
    if (block >= c->n_blocks || c->n_slots == 0) { r.refused = 1; return r; }
    c->tick++;
    int32_t s = c->block_slot[block];
    if (s >= 0) {
        r.hit = 1; r.slot = (uint32_t)s;
        c->slot_last[s] = c->tick;
        c->hits++;
        return r;
    }
    /* miss: empty slot first, else LRU among unpinned */
    uint32_t v = UINT32_MAX;
    for (uint32_t i = 0; i < c->n_slots; i++)
        if (c->slot_block[i] == UINT32_MAX) { v = i; break; }
    if (v == UINT32_MAX) {
        uint64_t best = UINT64_MAX;
        for (uint32_t i = 0; i < c->n_slots; i++) {
            if (c->slot_pinned[i]) continue;
            if (c->slot_last[i] < best) { best = c->slot_last[i]; v = i; }
        }
    }
    if (v == UINT32_MAX) { r.refused = 1; c->misses++; return r; }
    if (c->slot_block[v] != UINT32_MAX) {
        r.evicted = (int32_t)c->slot_block[v];
        c->block_slot[c->slot_block[v]] = -1;
    }
    c->slot_block[v] = block;
    c->slot_last[v] = c->tick;
    c->block_slot[block] = (int32_t)v;
    r.slot = v;
    c->misses++;
    c->bytes_uploaded += block_bytes;
    return r;
}

/* prefetch: place block ahead of use (counts bytes, not a miss). */
static inline GeoFCResult geo_fc_prefetch(GeoFocusCache *c, uint32_t block,
                                          uint64_t block_bytes)
{
    uint64_t m = c->misses;
    GeoFCResult r = geo_fc_access(c, block, block_bytes);
    if (!r.hit && !r.refused) c->misses = m; /* placement, not demand miss */
    return r;
}

/* resident VRAM bytes if every slot holds slot_bytes (fixed slots,
 * Saturn-style): active used VRAM is constant, capped by K. */
static inline uint64_t geo_fc_active_bytes(const GeoFocusCache *c,
                                           uint64_t slot_bytes)
{
    uint64_t n = 0;
    for (uint32_t i = 0; i < c->n_slots; i++)
        if (c->slot_block[i] != UINT32_MAX) n++;
    return n * slot_bytes;
}

#endif /* GEO_FOCUS_CACHE_H */
