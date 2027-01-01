/*
 * test_contract.c — WP1 contract/registry tests (experimental).
 *
 * Build from repo root:
 *   gcc -std=c11 -Wall -Wextra -Wpedantic -Werror \
 *     -Iexperiments/shortref-2027-01-01/contract \
 *     experiments/shortref-2027-01-01/contract/test_contract.c \
 *     -o build/test_shortref_contract.exe
 *
 * Optional fixture generation:
 *   build/test_shortref_contract.exe --write-fixtures \
 *     experiments/shortref-2027-01-01/contract/fixtures
 */
#include "shortref_contract.h"

#include <stdio.h>
#include <string.h>

static int checks = 0;
static int failures = 0;

#define CHECK(cond, msg) do { \
    checks++; \
    if (cond) { printf("  PASS %s\n", msg); } \
    else { failures++; printf("  FAIL %s (%s:%d)\n", msg, __FILE__, __LINE__); } \
} while (0)

static const uint8_t FIX_ENGINE[SREF_ENGINE_FP_LEN] = {
    'S','H','O','R','T','R','E','F','-','F','I','X','T','U','R','E'
};

static int write_file(const char *dir, const char *name,
                      const uint8_t *bytes, size_t len) {
    char path[1024];
    int n = snprintf(path, sizeof(path), "%s/%s", dir, name);
    if (n <= 0 || (size_t)n >= sizeof(path)) return -1;
    FILE *f = fopen(path, "wb");
    if (!f) return -2;
    size_t wrote = fwrite(bytes, 1, len, f);
    int rc = fclose(f);
    return (wrote == len && rc == 0) ? 0 : -3;
}

static void reseal_registry_crc(uint8_t *buf, int total_len) {
    uint64_t crc = sref_crc64(buf, (size_t)total_len - SREF_REG_TRAILER_SIZE);
    sref_wr64(buf + total_len - SREF_REG_TRAILER_SIZE, crc);
}

#define FIX_STORE_SIZE 12416u /* 12288 + 128: covers the last fixture range. */

static void fill_store(uint8_t *store, size_t len) {
    for (size_t i = 0; i < len; ++i) {
        store[i] = (uint8_t)(((uint64_t)i * 73u + 17u) & 0xFFu);
    }
}

static void apply_store_checksums(sref_registry *reg, const uint8_t *store) {
    for (uint32_t i = 0; i < reg->count; ++i) {
        sref_locator *x = &reg->items[i];
        if ((x->flags & SREF_LOC_WRITTEN) && x->byte_length != 0u) {
            x->content_checksum =
                sref_crc64(store + x->byte_offset, (size_t)x->byte_length);
        }
    }
}

static void make_raw(sref_locator *x) {
    memset(x, 0, sizeof(*x));
    x->short_ref = 1001;
    x->box_id = 10;
    x->source_id = 7;
    x->capo_index = 10;
    x->encoding = SREF_ENC_RAW;
    x->codec_version = 0;
    x->view_id = 0;
    x->flags = SREF_LOC_WRITTEN;
    x->byte_offset = 4096;
    x->byte_length = 340;
    x->content_checksum = 0x1111222233334444ULL;
}

static void make_empty(sref_locator *x) {
    memset(x, 0, sizeof(*x));
    x->short_ref = 1001;
    x->box_id = 11;
    x->source_id = 7;
    x->capo_index = 11;
    x->encoding = SREF_ENC_RAW;
}

static void make_wave(sref_locator *x) {
    memset(x, 0, sizeof(*x));
    x->short_ref = 1001;
    x->box_id = 12;
    x->source_id = 7;
    x->capo_index = 12;
    x->encoding = SREF_ENC_WAVELET_SETTING;
    x->codec_version = 1;
    x->view_id = 2;
    x->flags = SREF_LOC_WRITTEN;
    x->byte_offset = 8192;
    x->byte_length = 256;
    x->setting_ref = 5001;
    x->content_checksum = 0x5555666677778888ULL;
}

static void make_timeline(sref_locator *x) {
    memset(x, 0, sizeof(*x));
    x->short_ref = 2002;
    x->box_id = 20;
    x->source_id = 7;
    x->capo_index = 20;
    x->encoding = SREF_ENC_TIMELINE_SETTING;
    x->codec_version = 1;
    x->view_id = 3;
    x->flags = SREF_LOC_WRITTEN;
    x->byte_offset = 12288;
    x->byte_length = 128;
    x->setting_ref = 5002;
    x->timeline_ref = 6002;
    x->content_checksum = 0x9999AAAABBBBCCCCULL;
}

static int build_registry(sref_registry *r, sref_locator items[4],
                          int reverse_order, uint32_t registry_version) {
    int rc = sref_registry_init(r, items, 4, registry_version,
                                0x20270101ULL, FIX_ENGINE, 7, 128);
    if (rc != SREF_OK) return rc;

    sref_locator raw, empty, wave, timeline;
    make_raw(&raw);
    make_empty(&empty);
    make_wave(&wave);
    make_timeline(&timeline);

    sref_locator forward[4] = {raw, empty, wave, timeline};
    sref_locator reverse[4] = {timeline, wave, empty, raw};
    sref_locator *order = reverse_order ? reverse : forward;
    for (int i = 0; i < 4; ++i) {
        rc = sref_registry_add(r, &order[i]);
        if (rc != SREF_OK) return rc;
    }
    return sref_registry_canonicalize(r);
}

static int encode_simple_desc(uint8_t *buf, size_t cap, uint64_t short_ref,
                              const uint32_t *boxes, uint32_t count,
                              uint32_t registry_version,
                              const uint8_t *engine) {
    sref_desc_req req;
    memset(&req, 0, sizeof(req));
    req.registry_version = registry_version;
    req.snapshot_id = 0x20270101ULL;
    req.engine_fingerprint = engine ? engine : FIX_ENGINE;
    req.short_ref = short_ref;
    req.request_id = 0x4242ULL;
    req.expected_len = 340;
    req.expected_checksum = 0x1111222233334444ULL;
    req.box_count = count;
    req.box_ids = boxes;
    return sref_desc_encode(buf, cap, &req);
}

static void test_crc64_known_vectors(void) {
    printf("== CRC-64/ECMA-182 known vectors (spec values, not self-derived) ==\n");
    /* CRC-64/WE catalogue check values: init/xorout = all-ones, non-reflected.
       Empty input: init^xorout = 0. "123456789" check = 0x62ec59e3f1a4f00a. */
    CHECK(sref_crc64((const uint8_t *)"", 0) == 0ULL, "crc64 empty = 0");
    CHECK(sref_crc64((const uint8_t *)"123456789", 9) == 0x62EC59E3F1A4F00AULL,
          "crc64 catalogue check value for 123456789");
    CHECK(sref_crc64((const uint8_t *)"a", 1) == 0xCE73F427ACC0A99AULL,
          "crc64 single byte a");
}

static void test_descriptor_wire(void) {
    printf("== descriptor exact wire bytes ==\n");
    uint8_t engine0[16];
    for (int i = 0; i < 16; ++i) engine0[i] = (uint8_t)i;

    uint32_t boxes[2] = {0x12345678u, 0x9ABCDEF0u};
    sref_desc_req req;
    memset(&req, 0, sizeof(req));
    req.registry_version = 1;
    req.snapshot_id = 0x1122334455667788ULL;
    req.engine_fingerprint = engine0;
    req.short_ref = 0xA1B2C3D4E5F60718ULL;
    req.request_id = 0x0102030405060708ULL;
    req.expected_len = 0x1000ULL;
    req.expected_checksum = 0xDEADBEEFCAFEBABEULL;
    req.box_count = 2;
    req.box_ids = boxes;

    uint8_t buf[256];
    int n = sref_desc_encode(buf, sizeof(buf), &req);
    const uint8_t expected[84] = {
        0x53,0x52,0x45,0x46, 0x01,0x00,0x4C,0x00,
        0x54,0x00,0x00,0x00, 0x01,0x00,0x00,0x00,
        0x88,0x77,0x66,0x55, 0x44,0x33,0x22,0x11,
        0x00,0x01,0x02,0x03, 0x04,0x05,0x06,0x07,
        0x08,0x09,0x0A,0x0B, 0x0C,0x0D,0x0E,0x0F,
        0x18,0x07,0xF6,0xE5, 0xD4,0xC3,0xB2,0xA1,
        0x02,0x00,0x00,0x00, 0x08,0x07,0x06,0x05,
        0x04,0x03,0x02,0x01, 0x00,0x10,0x00,0x00,
        0x00,0x00,0x00,0x00, 0xBE,0xBA,0xFE,0xCA,
        0xEF,0xBE,0xAD,0xDE, 0x78,0x56,0x34,0x12,
        0xF0,0xDE,0xBC,0x9A
    };
    CHECK(n == 84, "descriptor encodes to 76-byte header + 2*4 box ids");
    CHECK(n == (int)sizeof(expected) && memcmp(buf, expected, sizeof(expected)) == 0,
          "descriptor bytes match hand-derived little-endian wire layout");

    sref_desc_view d;
    int rc = sref_desc_decode(buf, (size_t)n, &d);
    CHECK(rc == SREF_OK, "descriptor decodes");
    CHECK(d.registry_version == 1 && d.box_count == 2, "decoded version/count");
    CHECK(d.short_ref == 0xA1B2C3D4E5F60718ULL, "decoded short_ref");
    CHECK(d.expected_checksum == 0xDEADBEEFCAFEBABEULL, "decoded checksum");
    uint32_t b0 = 0, b1 = 0;
    CHECK(sref_desc_box(&d, 0, &b0) == SREF_OK && b0 == boxes[0], "box id 0 roundtrip");
    CHECK(sref_desc_box(&d, 1, &b1) == SREF_OK && b1 == boxes[1], "box id 1 roundtrip");
}

static void test_descriptor_rejections(void) {
    printf("== descriptor validation and no-trailing-payload ==\n");
    uint32_t boxes[2] = {10, 12};
    uint8_t good[256];
    int n = encode_simple_desc(good, sizeof(good), 1001, boxes, 2, 42, FIX_ENGINE);
    CHECK(n > 0, "fixture descriptor encoded");

    sref_desc_view d;
    CHECK(sref_desc_decode(good, (size_t)n, &d) == SREF_OK, "good descriptor decodes");
    CHECK(sref_desc_check_target(&d, 128, 42, FIX_ENGINE) == SREF_OK,
          "target capacity/version/engine accepted");

    uint8_t bad[256];
    memcpy(bad, good, (size_t)n);
    bad[0] ^= 0xFFu;
    CHECK(sref_desc_decode(bad, (size_t)n, &d) == SREF_E_MAGIC, "bad magic rejected");

    memcpy(bad, good, (size_t)n);
    bad[4] = 99;
    CHECK(sref_desc_decode(bad, (size_t)n, &d) == SREF_E_VERSION, "unsupported contract version rejected");

    memcpy(bad, good, (size_t)n);
    bad[6] = 77;
    CHECK(sref_desc_decode(bad, (size_t)n, &d) == SREF_E_LENGTH, "wrong header size rejected");

    memcpy(bad, good, (size_t)n);
    sref_wr32(bad + 48, SREF_DESC_MAX_BOXES + 1u);
    CHECK(sref_desc_decode(bad, (size_t)n, &d) == SREF_E_COUNT, "box count over limit rejected");

    CHECK(sref_desc_decode(good, (size_t)n - 1u, &d) == SREF_E_LENGTH, "truncated descriptor rejected");

    uint8_t trailing[300];
    memcpy(trailing, good, (size_t)n);
    memset(trailing + n, 0xAA, 16);
    CHECK(sref_desc_decode(trailing, (size_t)n + 16u, &d) == SREF_E_LENGTH,
          "trailing payload bytes rejected (exact message framing)");

    uint32_t huge[1] = {9999};
    int hn = encode_simple_desc(good, sizeof(good), 1001, huge, 1, 42, FIX_ENGINE);
    CHECK(hn > 0 && sref_desc_decode(good, (size_t)hn, &d) == SREF_OK,
          "out-of-range box is structurally encodable...");
    CHECK(sref_desc_check_target(&d, 128, 42, FIX_ENGINE) == SREF_E_RANGE,
          "...and rejected by capacity check");

    uint32_t dup[2] = {10, 10};
    int dn = encode_simple_desc(good, sizeof(good), 1001, dup, 2, 42, FIX_ENGINE);
    CHECK(dn > 0 && sref_desc_decode(good, (size_t)dn, &d) == SREF_OK,
          "duplicate box descriptor decodes structurally");
    CHECK(sref_desc_has_duplicate_boxes(&d) == 1, "duplicate box ids detected");

    int zn = encode_simple_desc(good, sizeof(good), 1001, boxes, 0, 42, FIX_ENGINE);
    CHECK(zn == SREF_E_COUNT, "zero-box descriptor rejected at encode");

    int en = encode_simple_desc(good, sizeof(good), 1001, boxes, 2, 43, FIX_ENGINE);
    CHECK(en > 0 && sref_desc_decode(good, (size_t)en, &d) == SREF_OK,
          "wrong registry version descriptor decodes...");
    CHECK(sref_desc_check_target(&d, 128, 42, FIX_ENGINE) == SREF_E_VERSION,
          "...and target check rejects version drift");

    uint8_t other_engine[16];
    memcpy(other_engine, FIX_ENGINE, 16);
    other_engine[0] ^= 0x01;
    int gn = encode_simple_desc(good, sizeof(good), 1001, boxes, 2, 42, other_engine);
    CHECK(gn > 0 && sref_desc_decode(good, (size_t)gn, &d) == SREF_OK,
          "wrong engine descriptor decodes...");
    CHECK(sref_desc_check_target(&d, 128, 42, FIX_ENGINE) == SREF_E_ENGINE,
          "...and target check rejects engine fingerprint drift");
}

static void test_registry_and_resolve(void) {
    printf("== canonical registry, lookup, misses, mutation ==\n");
    sref_locator items_a[4], items_b[4];
    sref_registry ra, rb;
    CHECK(build_registry(&ra, items_a, 1, 42) == SREF_OK, "reverse insertion registry canonicalized");
    CHECK(build_registry(&rb, items_b, 0, 42) == SREF_OK, "forward insertion registry canonicalized");

    uint8_t abuf[1024], bbuf[1024];
    int na = sref_registry_encode(&ra, abuf, sizeof(abuf));
    int nb = sref_registry_encode(&rb, bbuf, sizeof(bbuf));
    CHECK(na > 0, "registry A encoded");
    CHECK(nb == na && memcmp(abuf, bbuf, (size_t)na) == 0,
          "canonical bytes independent of insertion order");
    printf("  info: registry bytes for 4 records = %d (header 64 + records 384 + crc 8)\n", na);

    sref_reg_view rv;
    CHECK(sref_reg_decode(abuf, (size_t)na, &rv) == SREF_OK, "registry decodes and checksum verifies");
    CHECK(rv.record_count == 4 && rv.capacity == 128, "registry count/capacity");
    CHECK(rv.registry_version == 42, "registry version");

    sref_locator x;
    CHECK(sref_reg_resolve(&rv, 1001, 10, &x) == SREF_OK, "raw hit resolves");
    CHECK(x.byte_offset == 4096 && x.byte_length == 340, "raw locator offset/length");
    CHECK(x.encoding == SREF_ENC_RAW && x.capo_index == 10, "raw locator type/capo");

    CHECK(sref_reg_resolve(&rv, 1001, 11, &x) == SREF_E_EMPTY, "unwritten box is explicit EMPTY");
    CHECK(sref_reg_resolve(&rv, 9999, 10, &x) == SREF_E_NOT_FOUND, "unknown short_ref is NOT_FOUND");
    CHECK(sref_reg_resolve(&rv, 1001, 99, &x) == SREF_E_NOT_FOUND, "unknown box is NOT_FOUND");
    CHECK(sref_reg_resolve(&rv, 1001, 9999, &x) == SREF_E_RANGE, "out-of-range box is RANGE");

    CHECK(sref_reg_resolve(&rv, 1001, 12, &x) == SREF_OK, "wavelet setting box resolves");
    CHECK(x.encoding == SREF_ENC_WAVELET_SETTING && x.setting_ref == 5001 &&
          x.timeline_ref == 0, "wavelet locator carries setting_ref only");
    CHECK(sref_reg_resolve(&rv, 2002, 20, &x) == SREF_OK, "timeline box resolves");
    CHECK(x.encoding == SREF_ENC_TIMELINE_SETTING && x.setting_ref == 5002 &&
          x.timeline_ref == 6002, "timeline locator carries setting+timeline refs");

    uint32_t boxes[3] = {10, 11, 12};
    uint8_t dbuf[256];
    int dn = encode_simple_desc(dbuf, sizeof(dbuf), 1001, boxes, 3, 42, FIX_ENGINE);
    sref_desc_view dv;
    CHECK(dn > 0 && sref_desc_decode(dbuf, (size_t)dn, &dv) == SREF_OK,
          "multi-box descriptor decoded");
    CHECK(sref_resolve_descriptor_box(&dv, &rv, 0, &x) == SREF_OK, "descriptor box 0 -> raw hit");
    CHECK(sref_resolve_descriptor_box(&dv, &rv, 1, &x) == SREF_E_EMPTY, "descriptor box 1 -> empty miss");
    CHECK(sref_resolve_descriptor_box(&dv, &rv, 2, &x) == SREF_OK, "descriptor box 2 -> encoded hit");

    uint32_t snap_boxes[1] = {10};
    sref_desc_req sreq;
    memset(&sreq, 0, sizeof(sreq));
    sreq.registry_version = 42;
    sreq.snapshot_id = 0xDEADULL; /* registry snapshot is 0x20270101 */
    sreq.engine_fingerprint = FIX_ENGINE;
    sreq.short_ref = 1001;
    sreq.box_count = 1;
    sreq.box_ids = snap_boxes;
    uint8_t sbuf[256];
    int sn = sref_desc_encode(sbuf, sizeof(sbuf), &sreq);
    sref_desc_view sv;
    CHECK(sn > 0 && sref_desc_decode(sbuf, (size_t)sn, &sv) == SREF_OK,
          "snapshot-mismatched descriptor decodes structurally");
    CHECK(sref_resolve_descriptor_box(&sv, &rv, 0, &x) == SREF_E_SNAPSHOT,
          "snapshot mismatch rejected at resolve");

    uint8_t corrupt[1024];
    memcpy(corrupt, abuf, (size_t)na);
    corrupt[SREF_REG_HEADER_SIZE + 32] ^= 0x01u; /* first record byte_offset low byte */
    CHECK(sref_reg_decode(corrupt, (size_t)na, &rv) == SREF_E_CHECKSUM,
          "one record mutation fails registry checksum");

    uint8_t semantic[1024];
    memcpy(semantic, abuf, (size_t)na);
    semantic[SREF_REG_HEADER_SIZE + 28] |= 0x80u; /* reserved flag bit, first record */
    reseal_registry_crc(semantic, na);
    CHECK(sref_reg_decode(semantic, (size_t)na, &rv) == SREF_E_REGISTRY,
          "reserved flag rejected even when registry CRC is valid");

    memcpy(semantic, abuf, (size_t)na);
    semantic[SREF_REG_HEADER_SIZE + SREF_REG_RECORD_SIZE + 32] = 1u; /* empty box11 offset */
    reseal_registry_crc(semantic, na);
    CHECK(sref_reg_decode(semantic, (size_t)na, &rv) == SREF_E_REGISTRY,
          "stale locator bytes on an unwritten record rejected");

    memcpy(semantic, abuf, (size_t)na);
    semantic[SREF_REG_HEADER_SIZE + 80] = 1u; /* first record reserved u64 */
    reseal_registry_crc(semantic, na);
    CHECK(sref_reg_decode(semantic, (size_t)na, &rv) == SREF_E_REGISTRY,
          "nonzero record reserved bytes rejected after reseal");

    memcpy(semantic, abuf, (size_t)na);
    semantic[56] = 1u; /* header reserved u64 */
    reseal_registry_crc(semantic, na);
    CHECK(sref_reg_decode(semantic, (size_t)na, &rv) == SREF_E_REGISTRY,
          "nonzero header reserved rejected after reseal");

    memcpy(semantic, abuf, (size_t)na);
    sref_wr32(semantic + SREF_REG_HEADER_SIZE + 12, 999u); /* record source_id */
    reseal_registry_crc(semantic, na);
    CHECK(sref_reg_decode(semantic, (size_t)na, &rv) == SREF_E_REGISTRY,
          "record source_id != header source_id rejected after reseal");

    sref_registry dup_reg;
    sref_locator dup_items[2];
    CHECK(sref_registry_init(&dup_reg, dup_items, 2, 42, 1, FIX_ENGINE, 7, 128) == SREF_OK,
          "duplicate registry initialized");
    sref_locator raw;
    make_raw(&raw);
    CHECK(sref_registry_add(&dup_reg, &raw) == SREF_OK, "first duplicate key added");
    CHECK(sref_registry_add(&dup_reg, &raw) == SREF_OK, "second duplicate key added pre-canonicalize");
    CHECK(sref_registry_canonicalize(&dup_reg) == SREF_E_DUPLICATE,
          "duplicate (short_ref,box_id) rejected");

    sref_registry bad_reg;
    sref_locator bad_items[1];
    CHECK(sref_registry_init(&bad_reg, bad_items, 1, 42, 1, FIX_ENGINE, 7, 128) == SREF_OK,
          "bad encoding registry initialized");
    sref_locator bad;
    make_raw(&bad);
    bad.encoding = 99;
    CHECK(sref_registry_add(&bad_reg, &bad) == SREF_E_REGISTRY, "invalid encoding rejected on add");

    sref_locator wbad;
    make_wave(&wbad);
    wbad.timeline_ref = 777;
    CHECK(sref_registry_add(&bad_reg, &wbad) == SREF_E_REGISTRY,
          "wavelet record with timeline_ref rejected on add");
}

static int write_fixtures(const char *dir) {
    uint8_t *store = calloc(1, FIX_STORE_SIZE);
    if (!store) return -99;
    fill_store(store, FIX_STORE_SIZE);

    sref_locator items[4];
    sref_registry reg;
    int rc = build_registry(&reg, items, 1, 42);
    if (rc != SREF_OK) { free(store); return rc; }
    apply_store_checksums(&reg, store);

    uint8_t regbuf[2048];
    int rn = sref_registry_encode(&reg, regbuf, sizeof(regbuf));
    if (rn <= 0) { free(store); return rn; }
    if (write_file(dir, "box_store.bin", store, FIX_STORE_SIZE) != 0) {
        free(store); return -103;
    }
    if (write_file(dir, "registry.srefreg", regbuf, (size_t)rn) != 0) {
        free(store); return -100;
    }

    uint8_t badcrc[2048];
    memcpy(badcrc, regbuf, (size_t)rn);
    badcrc[SREF_REG_HEADER_SIZE + 32] ^= 0x01u;
    if (write_file(dir, "registry_bad_checksum.srefreg", badcrc, (size_t)rn) != 0) return -101;

    sref_locator items43[4];
    sref_registry reg43;
    rc = build_registry(&reg43, items43, 1, 43);
    if (rc != SREF_OK) { free(store); return rc; }
    apply_store_checksums(&reg43, store);
    int rn43 = sref_registry_encode(&reg43, regbuf, sizeof(regbuf));
    if (rn43 <= 0) { free(store); return rn43; }
    if (write_file(dir, "registry_wrong_version.srefreg", regbuf, (size_t)rn43) != 0) {
        free(store); return -102;
    }

    uint32_t one_hit[1] = {10};
    uint32_t empty_box[1] = {11};
    uint32_t unknown_box[1] = {10};
    uint32_t range_box[1] = {9999};
    uint32_t two_hit[2] = {10, 12};
    uint8_t dbuf[256];
    int n;

    n = encode_simple_desc(dbuf, sizeof(dbuf), 1001, one_hit, 1, 42, FIX_ENGINE);
    if (n <= 0 || write_file(dir, "hit.srefd", dbuf, (size_t)n) != 0) return -110;

    n = encode_simple_desc(dbuf, sizeof(dbuf), 1001, two_hit, 2, 42, FIX_ENGINE);
    if (n <= 0 || write_file(dir, "multi_hit.srefd", dbuf, (size_t)n) != 0) return -111;

    n = encode_simple_desc(dbuf, sizeof(dbuf), 1001, empty_box, 1, 42, FIX_ENGINE);
    if (n <= 0 || write_file(dir, "miss_empty.srefd", dbuf, (size_t)n) != 0) return -112;

    n = encode_simple_desc(dbuf, sizeof(dbuf), 9999, unknown_box, 1, 42, FIX_ENGINE);
    if (n <= 0 || write_file(dir, "miss_unknown_ref.srefd", dbuf, (size_t)n) != 0) return -113;

    n = encode_simple_desc(dbuf, sizeof(dbuf), 1001, range_box, 1, 42, FIX_ENGINE);
    if (n <= 0 || write_file(dir, "out_of_range.srefd", dbuf, (size_t)n) != 0) return -114;

    n = encode_simple_desc(dbuf, sizeof(dbuf), 1001, one_hit, 1, 42, FIX_ENGINE);
    if (n <= 0) return -115;
    dbuf[4] = 99;
    if (write_file(dir, "bad_contract_version.srefd", dbuf, (size_t)n) != 0) return -115;

    n = encode_simple_desc(dbuf, sizeof(dbuf), 1001, one_hit, 1, 99, FIX_ENGINE);
    if (n <= 0 || write_file(dir, "wrong_registry_version.srefd", dbuf, (size_t)n) != 0) return -116;

    uint8_t other_engine[16];
    memcpy(other_engine, FIX_ENGINE, sizeof(other_engine));
    other_engine[0] ^= 0x01;
    n = encode_simple_desc(dbuf, sizeof(dbuf), 1001, one_hit, 1, 42, other_engine);
    if (n <= 0 || write_file(dir, "wrong_engine.srefd", dbuf, (size_t)n) != 0) return -117;

    n = encode_simple_desc(dbuf, sizeof(dbuf), 1001, one_hit, 1, 42, FIX_ENGINE);
    if (n <= 0) return -118;
    uint8_t trailing[300];
    memcpy(trailing, dbuf, (size_t)n);
    memset(trailing + n, 0xAA, 16);
    if (write_file(dir, "trailing_payload.srefd", trailing, (size_t)n + 16u) != 0) return -118;

    printf("  wrote fixtures to %s (store %u bytes, registry %d bytes, hit descriptor 80 bytes)\n",
           dir, FIX_STORE_SIZE, rn);
    free(store);
    return 0;
}

int main(int argc, char **argv) {
    test_crc64_known_vectors();
    test_descriptor_wire();
    test_descriptor_rejections();
    test_registry_and_resolve();

    if (failures == 0 && argc == 3 && strcmp(argv[1], "--write-fixtures") == 0) {
        int rc = write_fixtures(argv[2]);
        CHECK(rc == 0, "fixture files written");
    } else if (argc != 1 && !(argc == 3 && strcmp(argv[1], "--write-fixtures") == 0)) {
        printf("usage: %s [--write-fixtures DIR]\n", argv[0]);
        return 2;
    }

    printf("\n%s: %d checks, %d failures\n", failures ? "FAIL" : "PASS",
           checks, failures);
    return failures ? 1 : 0;
}
