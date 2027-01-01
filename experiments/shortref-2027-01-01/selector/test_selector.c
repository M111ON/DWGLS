/*
 * test_selector.c — WP2 selector/factor grouping tests.
 *
 * Build from repo root:
 *   gcc -std=c11 -Wall -Wextra -Wpedantic -Werror \
 *     -Iexperiments/shortref-2027-01-01/contract \
 *     -Iexperiments/shortref-2027-01-01/selector \
 *     experiments/shortref-2027-01-01/selector/test_selector.c \
 *     -o build/test_shortref_selector.exe
 */
#include "selector.h"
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

static const uint8_t ENGINE[16] = {
    'S','H','O','R','T','R','E','F','-','F','I','X','T','U','R','E'
};

static void test_canonical_validation(void) {
    printf("== canonicalization and request validation ==\n");
    uint32_t input[4] = {12, 0, 6, 11};
    uint32_t out[8] = {0};
    uint32_t count = 0;

    int rc = sref_selector_canonicalize(128, input, 4, out, 8, &count);
    CHECK(rc == SREF_SEL_OK, "valid request canonicalized");
    CHECK(count == 4, "canonical count preserved");
    CHECK(out[0] == 0 && out[1] == 6 && out[2] == 11 && out[3] == 12,
          "ids sorted ascending");

    rc = sref_selector_canonicalize(128, NULL, 0, out, 8, &count);
    CHECK(rc == SREF_SEL_E_EMPTY, "empty request rejected");

    uint32_t oor[1] = {128};
    rc = sref_selector_canonicalize(128, oor, 1, out, 8, &count);
    CHECK(rc == SREF_SEL_E_RANGE, "box id at capacity is out of range");

    uint32_t dup[3] = {4, 4, 9};
    rc = sref_selector_canonicalize(128, dup, 3, out, 8, &count);
    CHECK(rc == SREF_SEL_E_DUPLICATE, "duplicate box ids rejected");

    uint32_t too_many[SREF_SEL_MAX_BOXES + 1u];
    for (uint32_t i = 0; i <= SREF_SEL_MAX_BOXES; ++i) too_many[i] = i;
    rc = sref_selector_canonicalize(SREF_SEL_MAX_BOXES, too_many,
                                    SREF_SEL_MAX_BOXES + 1u,
                                    out, 8, &count);
    CHECK(rc == SREF_SEL_E_COUNT, "count over fixed maximum rejected before scan");

    rc = sref_selector_canonicalize(0, input, 4, out, 8, &count);
    CHECK(rc == SREF_SEL_E_RANGE, "zero capacity rejected");
}

static void test_group_spans(void) {
    printf("== factor group spans ==\n");
    uint32_t ids[7] = {0, 1, 5, 6, 11, 12, 13};
    sref_group_span groups[16];
    uint32_t group_count = 0;

    int rc = sref_selector_build_groups(ids, 7, 6, groups, 16, &group_count);
    CHECK(rc == SREF_SEL_OK && group_count == 3, "2:3 block size 6 gives 3 groups");
    CHECK(groups[0].group_key == 0 && groups[0].start_index == 0 &&
          groups[0].box_count == 3, "2:3 group 0 = ids 0,1,5");
    CHECK(groups[1].group_key == 1 && groups[1].start_index == 3 &&
          groups[1].box_count == 2, "2:3 group 1 = ids 6,11");
    CHECK(groups[2].group_key == 2 && groups[2].start_index == 5 &&
          groups[2].box_count == 2, "2:3 group 2 = ids 12,13");

    rc = sref_selector_build_groups(ids, 7, 12, groups, 16, &group_count);
    CHECK(rc == SREF_SEL_OK && group_count == 2, "4:3 block size 12 gives 2 groups");
    CHECK(groups[0].group_key == 0 && groups[0].start_index == 0 &&
          groups[0].box_count == 5, "4:3 group 0 = ids 0,1,5,6,11");
    CHECK(groups[1].group_key == 1 && groups[1].start_index == 5 &&
          groups[1].box_count == 2, "4:3 group 1 = ids 12,13");

    CHECK(sref_selector_group_size(SREF_FACTOR_2_3) == 6, "2:3 profile block = 6");
    CHECK(sref_selector_group_size(SREF_FACTOR_4_3) == 12, "4:3 profile block = 12");
    CHECK(sref_selector_group_size((sref_factor_profile)99) < 0,
          "unknown profile rejected");
}

static void test_factor_equivalence_and_descriptor(void) {
    printf("== D6 factor equivalence: same canonical ids/descriptor bytes ==\n");
    uint32_t input[7] = {13, 0, 11, 5, 12, 1, 6};
    uint32_t ids23[16], ids43[16];
    uint32_t n23 = 0, n43 = 0;
    sref_group_span g23[16], g43[16];
    uint32_t gn23 = 0, gn43 = 0;

    int rc23 = sref_selector_prepare(128, input, 7, SREF_FACTOR_2_3,
                                     ids23, 16, &n23, g23, 16, &gn23);
    int rc43 = sref_selector_prepare(128, input, 7, SREF_FACTOR_4_3,
                                     ids43, 16, &n43, g43, 16, &gn43);
    CHECK(rc23 == SREF_SEL_OK && rc43 == SREF_SEL_OK, "both profiles prepare");
    CHECK(n23 == n43 && n23 == 7, "same canonical box count");
    CHECK(memcmp(ids23, ids43, sizeof(uint32_t) * 7) == 0,
          "same canonical box_id set/order under 2:3 and 4:3");
    CHECK(gn23 == 3 && gn43 == 2, "grouping differs while ids do not");

    uint8_t d23[256], d43[256];
    sref_desc_req req;
    memset(&req, 0, sizeof(req));
    req.registry_version = 42;
    req.snapshot_id = 0x20270101ULL;
    req.engine_fingerprint = ENGINE;
    req.short_ref = 1001;
    req.request_id = 7;
    req.expected_len = 0;
    req.expected_checksum = 0;
    req.box_count = n23;
    req.box_ids = ids23;
    int len23 = sref_desc_encode(d23, sizeof(d23), &req);
    req.box_ids = ids43;
    int len43 = sref_desc_encode(d43, sizeof(d43), &req);

    CHECK(len23 == len43 && len23 == 76 + 7 * 4,
          "descriptor length is profile-independent");
    CHECK(len23 > 0 && memcmp(d23, d43, (size_t)len23) == 0,
          "descriptor bytes are identical for 2:3 and 4:3");

    sref_desc_view view;
    CHECK(sref_desc_decode(d23, (size_t)len23, &view) == SREF_OK,
          "selector-produced descriptor decodes");
    CHECK(view.box_count == 7, "decoded selector descriptor carries 7 boxes");
}

int main(void) {
    test_canonical_validation();
    test_group_spans();
    test_factor_equivalence_and_descriptor();

    printf("\n%s: %d checks, %d failures\n", failures ? "FAIL" : "PASS",
           checks, failures);
    return failures ? 1 : 0;
}
