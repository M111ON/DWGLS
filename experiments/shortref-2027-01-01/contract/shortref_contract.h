/*
 * shortref_contract.h — SHORTREF WP1 experimental descriptor/registry contract.
 *
 * Status: EXPERIMENT DRAFT v0.1 (2027-01-01). Not a production ABI, not wired
 * into tools/ or core/. The proposed defaults are:
 *   D1 short_ref = opaque u64 handle issued when an artifact is registered.
 *   D2 box_id    = one capo/box in a pack (u32).
 *   D3 registry  = sidecar binary table in this experiment.
 *   D5 snapshot  = one fixed registry snapshot; no delta/time travel.
 *   D6 factors   = grouping policy only; they never change box_ids here.
 *
 * This header is intentionally self-contained (C11, stdint/string/stdlib only).
 * It defines the control plane only. Descriptor messages contain no artifact
 * payload bytes; registry locators point at bytes that already exist.
 *
 * Wire integers are little-endian explicitly. Do not cast wire buffers to
 * structs: the on-wire layout is part of the contract and must stay stable.
 */
#ifndef SHORTREF_CONTRACT_H
#define SHORTREF_CONTRACT_H

#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdlib.h>

#define SREF_FOURCC(a,b,c,d) \
    ((uint32_t)(uint8_t)(a) | ((uint32_t)(uint8_t)(b) << 8) | \
     ((uint32_t)(uint8_t)(c) << 16) | ((uint32_t)(uint8_t)(d) << 24))

/* Descriptor message: "SREF". */
#define SREF_DESC_MAGIC          SREF_FOURCC('S','R','E','F')
#define SREF_DESC_VERSION        1u
#define SREF_DESC_HEADER_SIZE    76u
#define SREF_DESC_MAX_BOXES      20736u

/* Registry sidecar: "SREG". */
#define SREF_REG_MAGIC           SREF_FOURCC('S','R','E','G')
#define SREF_REG_FORMAT_VERSION  1u
#define SREF_REG_HEADER_SIZE     64u
#define SREF_REG_RECORD_SIZE     96u
#define SREF_REG_TRAILER_SIZE    8u
#define SREF_REG_MAX_RECORDS     20736u
#define SREF_MAX_CAPACITY        20736u

#define SREF_ENGINE_FP_LEN       16u
#define SREF_REF_NONE            0u

/* Locator flags. */
#define SREF_LOC_WRITTEN         0x00000001u

/* Encoding values for a located box. */
enum {
    SREF_ENC_RAW = 0,
    SREF_ENC_WAVELET_SETTING = 1,
    SREF_ENC_TIMELINE_SETTING = 2
};

/* Return codes. Zero is success; negatives are explicit failures. */
#define SREF_OK                  0
#define SREF_E_ARG              -1
#define SREF_E_SHORT            -2
#define SREF_E_MAGIC            -3
#define SREF_E_VERSION          -4
#define SREF_E_LENGTH           -5
#define SREF_E_COUNT            -6
#define SREF_E_RANGE            -7
#define SREF_E_CHECKSUM         -8
#define SREF_E_NOT_FOUND        -9
#define SREF_E_EMPTY           -10
#define SREF_E_ENGINE          -11
#define SREF_E_REGISTRY        -12
#define SREF_E_FULL            -13
#define SREF_E_DUPLICATE       -14
#define SREF_E_SNAPSHOT        -15

/* A host-side locator. The wire record is SREF_REG_RECORD_SIZE bytes. */
typedef struct sref_locator {
    uint64_t short_ref;
    uint64_t setting_ref;
    uint64_t timeline_ref;
    uint64_t byte_offset;
    uint64_t byte_length;
    uint64_t content_checksum;
    uint32_t box_id;
    uint32_t source_id;
    uint32_t capo_index;
    uint32_t view_id;
    uint32_t flags;
    uint32_t dtype;
    uint32_t format;
    uint16_t encoding;
    uint16_t codec_version;
} sref_locator;

/* Input for encoding a descriptor. box_count must be in [1, SREF_DESC_MAX_BOXES]. */
typedef struct sref_desc_req {
    uint32_t registry_version;
    uint64_t snapshot_id;
    const uint8_t *engine_fingerprint; /* exactly 16 bytes */
    uint64_t short_ref;
    uint64_t request_id;
    uint64_t expected_len;
    uint64_t expected_checksum;
    uint32_t box_count;
    const uint32_t *box_ids;
} sref_desc_req;

/* Zero-copy decoded view into a descriptor byte buffer. */
typedef struct sref_desc_view {
    uint16_t contract_version;
    uint32_t registry_version;
    uint64_t snapshot_id;
    uint8_t engine_fingerprint[SREF_ENGINE_FP_LEN];
    uint64_t short_ref;
    uint64_t request_id;
    uint64_t expected_len;
    uint64_t expected_checksum;
    uint32_t box_count;
    const uint8_t *box_p;
} sref_desc_view;

/* Zero-copy decoded view into a registry byte buffer. */
typedef struct sref_reg_view {
    uint16_t format_version;
    uint32_t registry_version;
    uint64_t snapshot_id;
    uint8_t engine_fingerprint[SREF_ENGINE_FP_LEN];
    uint32_t source_id;
    uint32_t capacity;
    uint32_t record_count;
    const uint8_t *record_p;
} sref_reg_view;

/* Mutable builder. Caller supplies the record storage; no allocation here. */
typedef struct sref_registry {
    uint32_t registry_version;
    uint64_t snapshot_id;
    uint8_t engine_fingerprint[SREF_ENGINE_FP_LEN];
    uint32_t source_id;
    uint32_t capacity;
    uint32_t count;
    uint32_t record_capacity;
    sref_locator *items;
    int canonical;
} sref_registry;

/* ── little-endian wire helpers ─────────────────────────────────────────── */

static inline uint16_t sref_rd16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}
static inline uint32_t sref_rd32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static inline uint64_t sref_rd64(const uint8_t *p) {
    uint64_t v = 0;
    for (int i = 7; i >= 0; --i) v = (v << 8) | p[i];
    return v;
}
static inline void sref_wr16(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
}
static inline void sref_wr32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
    p[2] = (uint8_t)((v >> 16) & 0xFFu);
    p[3] = (uint8_t)((v >> 24) & 0xFFu);
}
static inline void sref_wr64(uint8_t *p, uint64_t v) {
    for (int i = 0; i < 8; ++i) {
        p[i] = (uint8_t)(v & 0xFFu);
        v >>= 8;
    }
}

/* CRC-64/ECMA-182 (non-reflected, init/xorout all-ones): the same checksum
 * the .tess container uses per capo (tess_crc64 in core/geo_tess_container.h).
 * This is an integrity checksum for accidental corruption, not an address
 * lookup hash and not a MAC: a deliberate reseal passes by construction. */
static inline uint64_t sref_crc64(const uint8_t *p, size_t n) {
    uint64_t crc = 0xFFFFFFFFFFFFFFFFULL;
    const uint64_t poly = 0x42F0E1EBA9EA3693ULL;
    for (size_t i = 0; i < n; ++i) {
        crc ^= (uint64_t)p[i] << 56;
        for (int j = 0; j < 8; ++j)
            crc = (crc & (1ULL << 63)) ? ((crc << 1) ^ poly) : (crc << 1);
    }
    return crc ^ 0xFFFFFFFFFFFFFFFFULL;
}

/* ── descriptor ────────────────────────────────────────────────────────── */

static inline int sref_desc_encoded_size(uint32_t box_count, uint32_t *out) {
    if (!out) return SREF_E_ARG;
    if (box_count > SREF_DESC_MAX_BOXES) return SREF_E_COUNT;
    uint64_t n = (uint64_t)SREF_DESC_HEADER_SIZE + 4ull * box_count;
    if (n > UINT32_MAX) return SREF_E_COUNT;
    *out = (uint32_t)n;
    return SREF_OK;
}

static inline int sref_desc_encode(uint8_t *buf, size_t buf_len,
                                   const sref_desc_req *req) {
    if (!buf || !req || !req->engine_fingerprint) return SREF_E_ARG;
    if (req->box_count == 0u) return SREF_E_COUNT;
    if (!req->box_ids) return SREF_E_ARG;
    if (req->box_count > SREF_DESC_MAX_BOXES) return SREF_E_COUNT;

    uint32_t total = 0;
    int rc = sref_desc_encoded_size(req->box_count, &total);
    if (rc != SREF_OK) return rc;
    if (buf_len < total) return SREF_E_SHORT;

    memset(buf, 0, total);
    sref_wr32(buf + 0, SREF_DESC_MAGIC);
    sref_wr16(buf + 4, SREF_DESC_VERSION);
    sref_wr16(buf + 6, SREF_DESC_HEADER_SIZE);
    sref_wr32(buf + 8, total);
    sref_wr32(buf + 12, req->registry_version);
    sref_wr64(buf + 16, req->snapshot_id);
    memcpy(buf + 24, req->engine_fingerprint, SREF_ENGINE_FP_LEN);
    sref_wr64(buf + 40, req->short_ref);
    sref_wr32(buf + 48, req->box_count);
    sref_wr64(buf + 52, req->request_id);
    sref_wr64(buf + 60, req->expected_len);
    sref_wr64(buf + 68, req->expected_checksum);
    for (uint32_t i = 0; i < req->box_count; ++i) {
        sref_wr32(buf + SREF_DESC_HEADER_SIZE + 4u * i, req->box_ids[i]);
    }
    return (int)total;
}

static inline int sref_desc_decode(const uint8_t *buf, size_t msg_len,
                                   sref_desc_view *out) {
    if (!buf || !out) return SREF_E_ARG;
    if (msg_len < 8u) return SREF_E_SHORT;
    if (sref_rd32(buf + 0) != SREF_DESC_MAGIC) return SREF_E_MAGIC;
    if (sref_rd16(buf + 4) != SREF_DESC_VERSION) return SREF_E_VERSION;
    if (msg_len < SREF_DESC_HEADER_SIZE) return SREF_E_SHORT;
    if (sref_rd16(buf + 6) != SREF_DESC_HEADER_SIZE) return SREF_E_LENGTH;

    uint32_t total = sref_rd32(buf + 8);
    uint32_t count = sref_rd32(buf + 48);
    if (count == 0u || count > SREF_DESC_MAX_BOXES) return SREF_E_COUNT;

    uint32_t expected_total = 0;
    int rc = sref_desc_encoded_size(count, &expected_total);
    if (rc != SREF_OK) return rc;
    if (total != expected_total) return SREF_E_LENGTH;
    /* Exact-length framing rejects payload bytes smuggled after the descriptor. */
    if ((uint64_t)msg_len != expected_total) return SREF_E_LENGTH;

    memset(out, 0, sizeof(*out));
    out->contract_version = sref_rd16(buf + 4);
    out->registry_version = sref_rd32(buf + 12);
    out->snapshot_id = sref_rd64(buf + 16);
    memcpy(out->engine_fingerprint, buf + 24, SREF_ENGINE_FP_LEN);
    out->short_ref = sref_rd64(buf + 40);
    out->request_id = sref_rd64(buf + 52);
    out->expected_len = sref_rd64(buf + 60);
    out->expected_checksum = sref_rd64(buf + 68);
    out->box_count = count;
    out->box_p = buf + SREF_DESC_HEADER_SIZE;
    return SREF_OK;
}

static inline int sref_desc_box(const sref_desc_view *d, uint32_t index,
                                uint32_t *box_id) {
    if (!d || !box_id) return SREF_E_ARG;
    if (index >= d->box_count) return SREF_E_RANGE;
    *box_id = sref_rd32(d->box_p + 4u * index);
    return SREF_OK;
}

/* Structural target checks. Engine/registry versions are part of the key. */
static inline int sref_desc_check_target(const sref_desc_view *d,
                                         uint32_t registry_capacity,
                                         uint32_t expected_registry_version,
                                         const uint8_t expected_engine[16]) {
    if (!d) return SREF_E_ARG;
    if (registry_capacity == 0u || registry_capacity > SREF_MAX_CAPACITY)
        return SREF_E_RANGE;
    if (d->registry_version != expected_registry_version)
        return SREF_E_VERSION;
    if (expected_engine &&
        memcmp(d->engine_fingerprint, expected_engine, SREF_ENGINE_FP_LEN) != 0)
        return SREF_E_ENGINE;
    for (uint32_t i = 0; i < d->box_count; ++i) {
        uint32_t box = 0;
        int rc = sref_desc_box(d, i, &box);
        if (rc != SREF_OK) return rc;
        if (box >= registry_capacity) return SREF_E_RANGE;
    }
    return SREF_OK;
}

/* O(box_count) with a small stack bitset; selector should prevent duplicates. */
static inline int sref_desc_has_duplicate_boxes(const sref_desc_view *d) {
    if (!d) return SREF_E_ARG;
    uint8_t seen[SREF_DESC_MAX_BOXES];
    memset(seen, 0, sizeof(seen));
    for (uint32_t i = 0; i < d->box_count; ++i) {
        uint32_t box = 0;
        if (sref_desc_box(d, i, &box) != SREF_OK) return SREF_E_ARG;
        if (box >= SREF_DESC_MAX_BOXES) return SREF_E_RANGE;
        if (seen[box]) return 1;
        seen[box] = 1;
    }
    return 0;
}

/* ── registry records ──────────────────────────────────────────────────── */

static inline int sref_locator_validate(const sref_locator *x,
                                        uint32_t capacity) {
    if (!x) return SREF_E_ARG;
    if (capacity == 0u || capacity > SREF_MAX_CAPACITY) return SREF_E_RANGE;
    if (x->box_id >= capacity) return SREF_E_RANGE;
    if (x->encoding > SREF_ENC_TIMELINE_SETTING) return SREF_E_REGISTRY;
    if (x->flags & ~(uint32_t)SREF_LOC_WRITTEN) return SREF_E_REGISTRY;

    if (x->flags & SREF_LOC_WRITTEN) {
        if (x->byte_length == 0u) return SREF_E_REGISTRY;
        if (x->byte_offset > UINT64_MAX - x->byte_length)
            return SREF_E_RANGE;
        if (x->encoding == SREF_ENC_RAW) {
            if (x->codec_version != 0u || x->setting_ref != SREF_REF_NONE ||
                x->timeline_ref != SREF_REF_NONE)
                return SREF_E_REGISTRY;
        } else {
            if (x->codec_version == 0u || x->setting_ref == SREF_REF_NONE)
                return SREF_E_REGISTRY;
            if (x->encoding == SREF_ENC_WAVELET_SETTING &&
                x->timeline_ref != SREF_REF_NONE)
                return SREF_E_REGISTRY;
            if (x->encoding == SREF_ENC_TIMELINE_SETTING &&
                x->timeline_ref == SREF_REF_NONE)
                return SREF_E_REGISTRY;
        }
    } else {
        /* An unwritten slot carries identity only, never stale locator state. */
        if (x->codec_version != 0u || x->view_id != 0u ||
            x->byte_offset != 0u || x->byte_length != 0u ||
            x->setting_ref != SREF_REF_NONE ||
            x->timeline_ref != SREF_REF_NONE ||
            x->content_checksum != 0u)
            return SREF_E_REGISTRY;
    }
    return SREF_OK;
}

static inline void sref_reg_put_record(uint8_t *p, const sref_locator *x) {
    sref_wr64(p + 0, x->short_ref);
    sref_wr32(p + 8, x->box_id);
    sref_wr32(p + 12, x->source_id);
    sref_wr32(p + 16, x->capo_index);
    sref_wr16(p + 20, x->encoding);
    sref_wr16(p + 22, x->codec_version);
    sref_wr32(p + 24, x->view_id);
    sref_wr32(p + 28, x->flags);
    sref_wr64(p + 32, x->byte_offset);
    sref_wr64(p + 40, x->byte_length);
    sref_wr64(p + 48, x->setting_ref);
    sref_wr64(p + 56, x->timeline_ref);
    sref_wr64(p + 64, x->content_checksum);
    sref_wr32(p + 72, x->dtype);
    sref_wr32(p + 76, x->format);
    sref_wr64(p + 80, 0);
    sref_wr64(p + 88, 0);
}

static inline void sref_reg_get_record(const uint8_t *p, sref_locator *x) {
    memset(x, 0, sizeof(*x));
    x->short_ref = sref_rd64(p + 0);
    x->box_id = sref_rd32(p + 8);
    x->source_id = sref_rd32(p + 12);
    x->capo_index = sref_rd32(p + 16);
    x->encoding = sref_rd16(p + 20);
    x->codec_version = sref_rd16(p + 22);
    x->view_id = sref_rd32(p + 24);
    x->flags = sref_rd32(p + 28);
    x->byte_offset = sref_rd64(p + 32);
    x->byte_length = sref_rd64(p + 40);
    x->setting_ref = sref_rd64(p + 48);
    x->timeline_ref = sref_rd64(p + 56);
    x->content_checksum = sref_rd64(p + 64);
    x->dtype = sref_rd32(p + 72);
    x->format = sref_rd32(p + 76);
}

static inline int sref_registry_init(sref_registry *r,
                                     sref_locator *storage,
                                     uint32_t record_capacity,
                                     uint32_t registry_version,
                                     uint64_t snapshot_id,
                                     const uint8_t engine[16],
                                     uint32_t source_id,
                                     uint32_t box_capacity) {
    if (!r || !storage || !engine) return SREF_E_ARG;
    if (record_capacity == 0u || record_capacity > SREF_REG_MAX_RECORDS)
        return SREF_E_COUNT;
    if (box_capacity == 0u || box_capacity > SREF_MAX_CAPACITY)
        return SREF_E_RANGE;
    memset(r, 0, sizeof(*r));
    r->items = storage;
    r->record_capacity = record_capacity;
    r->registry_version = registry_version;
    r->snapshot_id = snapshot_id;
    memcpy(r->engine_fingerprint, engine, SREF_ENGINE_FP_LEN);
    r->source_id = source_id;
    r->capacity = box_capacity;
    r->canonical = 0;
    return SREF_OK;
}

static inline int sref_registry_add(sref_registry *r, const sref_locator *x) {
    if (!r || !x) return SREF_E_ARG;
    if (r->count >= r->record_capacity) return SREF_E_FULL;
    int rc = sref_locator_validate(x, r->capacity);
    if (rc != SREF_OK) return rc;
    r->items[r->count++] = *x;
    r->canonical = 0;
    return SREF_OK;
}

static inline int sref_locator_cmp(const sref_locator *a,
                                   const sref_locator *b) {
    if (a->short_ref != b->short_ref)
        return a->short_ref < b->short_ref ? -1 : 1;
    if (a->box_id != b->box_id)
        return a->box_id < b->box_id ? -1 : 1;
    return 0;
}

static inline int sref_locator_qsort_cmp(const void *a, const void *b) {
    return sref_locator_cmp((const sref_locator *)a,
                            (const sref_locator *)b);
}

/* Validates, sorts by (short_ref, box_id), and rejects duplicate keys. */
static inline int sref_registry_canonicalize(sref_registry *r) {
    if (!r || !r->items) return SREF_E_ARG;
    for (uint32_t i = 0; i < r->count; ++i) {
        int rc = sref_locator_validate(&r->items[i], r->capacity);
        if (rc != SREF_OK) return rc;
        if (r->items[i].source_id != r->source_id) return SREF_E_REGISTRY;
    }
    qsort(r->items, r->count, sizeof(r->items[0]),
          sref_locator_qsort_cmp);
    for (uint32_t i = 1; i < r->count; ++i) {
        if (sref_locator_cmp(&r->items[i - 1], &r->items[i]) == 0)
            return SREF_E_DUPLICATE;
    }
    r->canonical = 1;
    return SREF_OK;
}

static inline int sref_registry_encoded_size(uint32_t count,
                                             uint32_t *out) {
    if (!out) return SREF_E_ARG;
    if (count > SREF_REG_MAX_RECORDS) return SREF_E_COUNT;
    uint64_t record_bytes = (uint64_t)SREF_REG_RECORD_SIZE * count;
    uint64_t total = SREF_REG_HEADER_SIZE + record_bytes +
                     SREF_REG_TRAILER_SIZE;
    if (total > UINT32_MAX || record_bytes > UINT32_MAX)
        return SREF_E_COUNT;
    *out = (uint32_t)total;
    return SREF_OK;
}

static inline int sref_registry_encode(const sref_registry *r,
                                       uint8_t *buf, size_t buf_len) {
    if (!r || !buf || !r->items) return SREF_E_ARG;
    if (!r->canonical) return SREF_E_REGISTRY;
    if (r->count > r->record_capacity || r->count > SREF_REG_MAX_RECORDS)
        return SREF_E_COUNT;

    uint32_t total = 0;
    int rc = sref_registry_encoded_size(r->count, &total);
    if (rc != SREF_OK) return rc;
    if (buf_len < total) return SREF_E_SHORT;

    uint32_t record_bytes = SREF_REG_RECORD_SIZE * r->count;
    memset(buf, 0, total);
    sref_wr32(buf + 0, SREF_REG_MAGIC);
    sref_wr16(buf + 4, SREF_REG_FORMAT_VERSION);
    sref_wr16(buf + 6, SREF_REG_HEADER_SIZE);
    sref_wr32(buf + 8, total);
    sref_wr32(buf + 12, r->count);
    sref_wr32(buf + 16, r->registry_version);
    sref_wr64(buf + 20, r->snapshot_id);
    memcpy(buf + 28, r->engine_fingerprint, SREF_ENGINE_FP_LEN);
    sref_wr32(buf + 44, r->source_id);
    sref_wr32(buf + 48, r->capacity);
    sref_wr32(buf + 52, record_bytes);
    sref_wr64(buf + 56, 0);

    for (uint32_t i = 0; i < r->count; ++i) {
        sref_reg_put_record(buf + SREF_REG_HEADER_SIZE +
                            SREF_REG_RECORD_SIZE * i, &r->items[i]);
    }
    uint64_t crc = sref_crc64(buf, total - SREF_REG_TRAILER_SIZE);
    sref_wr64(buf + total - SREF_REG_TRAILER_SIZE, crc);
    return (int)total;
}

static inline int sref_reg_view_get(const sref_reg_view *rv,
                                    uint32_t index, sref_locator *out) {
    if (!rv || !out) return SREF_E_ARG;
    if (index >= rv->record_count) return SREF_E_RANGE;
    sref_reg_get_record(rv->record_p + SREF_REG_RECORD_SIZE * index, out);
    return SREF_OK;
}

static inline int sref_reg_decode(const uint8_t *buf, size_t len,
                                  sref_reg_view *out) {
    if (!buf || !out) return SREF_E_ARG;
    if (len < SREF_REG_HEADER_SIZE + SREF_REG_TRAILER_SIZE)
        return SREF_E_SHORT;
    if (sref_rd32(buf + 0) != SREF_REG_MAGIC) return SREF_E_MAGIC;
    if (sref_rd16(buf + 4) != SREF_REG_FORMAT_VERSION)
        return SREF_E_VERSION;
    if (sref_rd16(buf + 6) != SREF_REG_HEADER_SIZE)
        return SREF_E_LENGTH;

    uint32_t total = sref_rd32(buf + 8);
    uint32_t count = sref_rd32(buf + 12);
    uint32_t registry_version = sref_rd32(buf + 16);
    uint32_t capacity = sref_rd32(buf + 48);
    uint32_t record_bytes = sref_rd32(buf + 52);

    if (count > SREF_REG_MAX_RECORDS) return SREF_E_COUNT;
    if (capacity == 0u || capacity > SREF_MAX_CAPACITY)
        return SREF_E_RANGE;
    if (record_bytes != SREF_REG_RECORD_SIZE * count)
        return SREF_E_LENGTH;
    uint32_t expected_total = 0;
    int rc = sref_registry_encoded_size(count, &expected_total);
    if (rc != SREF_OK) return rc;
    if (total != expected_total || (uint64_t)len != expected_total)
        return SREF_E_LENGTH;

    if (sref_rd64(buf + 56) != 0u) return SREF_E_REGISTRY;
    uint64_t stored_crc = sref_rd64(buf + expected_total -
                                    SREF_REG_TRAILER_SIZE);
    uint64_t actual_crc = sref_crc64(buf, expected_total -
                                       SREF_REG_TRAILER_SIZE);
    if (stored_crc != actual_crc) return SREF_E_CHECKSUM;

    memset(out, 0, sizeof(*out));
    out->format_version = sref_rd16(buf + 4);
    out->registry_version = registry_version;
    out->snapshot_id = sref_rd64(buf + 20);
    memcpy(out->engine_fingerprint, buf + 28, SREF_ENGINE_FP_LEN);
    out->source_id = sref_rd32(buf + 44);
    out->capacity = capacity;
    out->record_count = count;
    out->record_p = buf + SREF_REG_HEADER_SIZE;

    uint32_t header_source = sref_rd32(buf + 44);
    sref_locator prev;
    memset(&prev, 0, sizeof(prev));
    for (uint32_t i = 0; i < count; ++i) {
        sref_locator x;
        rc = sref_reg_view_get(out, i, &x);
        if (rc != SREF_OK) return rc;
        rc = sref_locator_validate(&x, capacity);
        if (rc != SREF_OK) return rc;
        if (x.source_id != header_source ||
            sref_rd64(buf + SREF_REG_HEADER_SIZE +
                      SREF_REG_RECORD_SIZE * i + 80) != 0u ||
            sref_rd64(buf + SREF_REG_HEADER_SIZE +
                      SREF_REG_RECORD_SIZE * i + 88) != 0u)
            return SREF_E_REGISTRY;
        if (i > 0 && sref_locator_cmp(&prev, &x) >= 0)
            return SREF_E_DUPLICATE;
        prev = x;
    }
    return SREF_OK;
}

static inline int sref_reg_resolve(const sref_reg_view *rv,
                                   uint64_t short_ref, uint32_t box_id,
                                   sref_locator *out) {
    if (!rv || !out) return SREF_E_ARG;
    if (box_id >= rv->capacity) return SREF_E_RANGE;
    for (uint32_t i = 0; i < rv->record_count; ++i) {
        sref_locator x;
        int rc = sref_reg_view_get(rv, i, &x);
        if (rc != SREF_OK) return rc;
        if (x.short_ref == short_ref && x.box_id == box_id) {
            if (!(x.flags & SREF_LOC_WRITTEN)) return SREF_E_EMPTY;
            *out = x;
            return SREF_OK;
        }
    }
    return SREF_E_NOT_FOUND;
}

/* Resolve one box position carried by a descriptor against one registry. */
static inline int sref_resolve_descriptor_box(const sref_desc_view *d,
                                              const sref_reg_view *rv,
                                              uint32_t box_index,
                                              sref_locator *out) {
    if (!d || !rv || !out) return SREF_E_ARG;
    if (box_index >= d->box_count) return SREF_E_RANGE;
    if (d->registry_version != rv->registry_version)
        return SREF_E_VERSION;
    if (d->snapshot_id != rv->snapshot_id)
        return SREF_E_SNAPSHOT;
    if (memcmp(d->engine_fingerprint, rv->engine_fingerprint,
               SREF_ENGINE_FP_LEN) != 0)
        return SREF_E_ENGINE;

    uint32_t box_id = 0;
    int rc = sref_desc_box(d, box_index, &box_id);
    if (rc != SREF_OK) return rc;
    return sref_reg_resolve(rv, d->short_ref, box_id, out);
}

#endif /* SHORTREF_CONTRACT_H */
