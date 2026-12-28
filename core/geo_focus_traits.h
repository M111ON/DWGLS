#pragma once
#ifndef GEO_FOCUS_TRAITS_H
#define GEO_FOCUS_TRAITS_H
/*
 * geo_focus_traits.h — blueprint traits + CPU focus chooser (Stage1).
 *
 * One shared address field 20736 = 12^4 = 144^2 = 2^8*3^4 (equation,
 * NOT a transfer size). CPU reads the blueprint once (per-tensor
 * entries, resident control plane) and CHOOSES which blocks of ANY
 * size go to GPU per step. Result returns in canonical 20736 shape;
 * disk just opens the slot and places it (owner rounds195-198).
 *
 * Type Traits per entry extend ggml_get_type_traits() with what the
 * chooser needs: address (body_off+fpos), byte size, tier digit
 * [2][3][4][6] on the 144 ring (addr = d2*72 + d3*24 + d4*6 + d6),
 * and register/focus state. No per-box table: with millions of
 * 20736 boxes the address is computed (capo_base + offset), O(1).
 *
 * CPU:GPU work proportion 1:12 = owner decision round205 (line148).
 * Exact field divisors are only 2^a*3^b (a<=8,b<=4): 256 is the last
 * pure power of two; 384/576/648/768 tile exactly, 512/1024 do not.
 */
#include <stdint.h>
#include <stddef.h>
#include <string.h>

#define GEO_FIELD_BOX_BYTES 20736u          /* 12^4, the equation unit */
#define GEO_FIELD_SIDE      12u
#define GEO_FIELD_RING      144u            /* 12x12 local box */
#define GEO_CPU_PART        1u              /* owner 1:12 (round205) */
#define GEO_GPU_PART        12u
#define GEO_BLUEPRINT_HDR_BYTES 23040u      /* Qwen0.5B index header */

/* tier digits on the 144 ring; place values for mixed-radix address */
enum { GEO_D2 = 2, GEO_D3 = 3, GEO_D4 = 4, GEO_D6 = 6 };
static inline uint32_t geo_place2(void) { return 72u; }  /* x72 */
static inline uint32_t geo_place3(void) { return 24u; }  /* x24 */
static inline uint32_t geo_place4(void) { return 6u;  }  /* x6  */
static inline uint32_t geo_place6(void) { return 1u;  }  /* x1  */

/* addr = d2*72 + d3*24 + d4*6 + d6, digits range-checked by caller. */
static inline uint32_t geo_addr144(uint32_t d2, uint32_t d3,
                                   uint32_t d4, uint32_t d6)
{
    return d2 * 72u + d3 * 24u + d4 * 6u + d6;
}
static inline void geo_unaddr144(uint32_t a, uint32_t *d2, uint32_t *d3,
                                 uint32_t *d4, uint32_t *d6)
{
    *d2 = a / 72u; a %= 72u; *d3 = a / 24u; a %= 24u;
    *d4 = a / 6u;  *d6 = a % 6u;
}

/* exact divisor of 20736? only 2^a*3^b, a<=8, b<=4 (45 values). */
static inline int geo_is_exact_divisor(uint64_t n)
{
    if (!n || n > GEO_FIELD_BOX_BYTES) return 0;
    uint64_t t = n; int a = 0, b = 0;
    while ((t & 1u) == 0) { t >>= 1; a++; }
    while (t % 3u == 0)   { t /= 3u; b++; }
    return t == 1 && a <= 8 && b <= 4;
}

/* boxes needed to hold `bytes` in the canonical shape (ceil). */
static inline uint64_t geo_boxes_for(uint64_t bytes)
{
    return (bytes + GEO_FIELD_BOX_BYTES - 1u) / GEO_FIELD_BOX_BYTES;
}
/* spare bytes when `bytes` is placed into whole boxes. */
static inline uint64_t geo_box_spare(uint64_t bytes)
{
    return geo_boxes_for(bytes) * GEO_FIELD_BOX_BYTES - bytes;
}

/* One blueprint entry = one tensor/block the CPU can choose by label. */
typedef struct {
    uint32_t id;          /* stable label/index in the blueprint */
    uint64_t addr;        /* byte address in field = body_off + fpos */
    uint64_t size;        /* exact bytes (any size, NOT box-rounded) */
    uint32_t type_id;     /* ggml type -> Type Traits lookup */
    uint8_t  tier_digit;  /* 2,3,4 or 6 (which engine family owns it) */
    uint8_t  registered;  /* toll paid (round181): kernel may look */
    uint8_t  pinned;      /* owner pin rule: never evicted (round158) */
    uint8_t  reserved;
} GeoFocusEntry;

/* Focus plan: the chooser's output for one step. Calling code uploads
 * exactly these bytes (arbitrary sizes), computes, and writes the
 * result back into the same-shape 20736 box at the same address. */
typedef struct {
    const GeoFocusEntry *entries; /* blueprint table (not owned) */
    uint32_t n_entries;
    uint32_t want[256];           /* chosen ids, in order */
    uint32_t n_want;
    uint64_t total_bytes;         /* sum of chosen exact sizes */
    uint64_t active_vram;         /* == total_bytes if all chosen resident */
    uint64_t writeback_boxes;     /* canonical 20736 boxes for result */
} GeoFocusPlan;

static inline void geo_focus_plan_init(GeoFocusPlan *p,
                                       const GeoFocusEntry *entries,
                                       uint32_t n_entries)
{
    memset(p, 0, sizeof(*p));
    p->entries = entries;
    p->n_entries = n_entries;
}

/* add one id to the plan; returns 0 ok, -1 unknown id / plan full. */
static inline int geo_focus_plan_add(GeoFocusPlan *p, uint32_t id)
{
    const GeoFocusEntry *e = NULL;
    for (uint32_t i = 0; i < p->n_entries; i++)
        if (p->entries[i].id == id) { e = &p->entries[i]; break; }
    if (!e) return -1;
    if (p->n_want >= sizeof(p->want) / sizeof(p->want[0])) return -1;
    p->want[p->n_want++] = id;
    p->total_bytes += e->size;
    p->active_vram += e->size;
    p->writeback_boxes = geo_boxes_for(p->total_bytes);
    return 0;
}

/* how many whole boxes would the whole field/file of `file_bytes`
 * make? (round128: count only; computes arithmetically, no table) */
static inline uint64_t geo_field_boxes(uint64_t file_bytes)
{
    return file_bytes / GEO_FIELD_BOX_BYTES;
}

#endif /* GEO_FOCUS_TRAITS_H */
