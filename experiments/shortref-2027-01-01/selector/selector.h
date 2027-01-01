/*
 * selector.h — SHORTREF WP2 CPU selector / factor grouping experiment.
 *
 * Status: EXPERIMENT DRAFT v0.1 (2027-01-01). No production consumer yet.
 *
 * D6 contract used here:
 *   - The selector validates and canonicalizes requested box ids.
 *   - A factor profile changes only CPU-side group spans/scheduling hints.
 *   - It MUST NOT change the canonical box_id set or descriptor bytes.
 *
 * The selector never receives artifact bytes: its only data inputs are the
 * pack capacity and an array of box ids. This makes "no payload read" a
 * property of the API shape, not a runtime promise.
 *
 * Proposed MVP grouping (not the final WP9 dispatcher policy):
 *   2:3 profile -> group block = 2*3 = 6 box ids
 *   4:3 profile -> group block = 4*3 = 12 box ids
 * Both products divide 12 and stay inside the {2,3} prime basis. Groups are
 * floor(box_id / block_size); sparse requests simply produce sparse spans.
 */
#ifndef SHORTREF_SELECTOR_H
#define SHORTREF_SELECTOR_H

#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>

#define SREF_SEL_MAX_BOXES 20736u

#define SREF_SEL_OK              0
#define SREF_SEL_E_ARG          -1
#define SREF_SEL_E_EMPTY        -2
#define SREF_SEL_E_COUNT        -3
#define SREF_SEL_E_RANGE        -4
#define SREF_SEL_E_DUPLICATE    -5
#define SREF_SEL_E_FULL         -6
#define SREF_SEL_E_PROFILE      -7

typedef enum {
    SREF_FACTOR_2_3 = 1,
    SREF_FACTOR_4_3 = 2
} sref_factor_profile;

/* One contiguous run of sorted box ids sharing floor(box_id / group_size). */
typedef struct sref_group_span {
    uint32_t group_key;   /* floor(first_box_id / group_size) */
    uint32_t start_index; /* index into the canonical sorted id array */
    uint32_t box_count;   /* number of requested ids in this group */
} sref_group_span;

static inline int sref_sel_u32_cmp(const void *a, const void *b) {
    uint32_t x = *(const uint32_t *)a;
    uint32_t y = *(const uint32_t *)b;
    return (x > y) - (x < y);
}

/*
 * Validate a request and write its canonical form: sorted ascending, unique.
 * input may alias output only when input == output and there is enough space.
 */
static inline int sref_selector_canonicalize(
        uint32_t capacity,
        const uint32_t *input,
        uint32_t input_count,
        uint32_t *output,
        uint32_t output_capacity,
        uint32_t *output_count) {
    if (!output || !output_count) return SREF_SEL_E_ARG;
    if (input_count == 0u) return SREF_SEL_E_EMPTY;
    if (!input) return SREF_SEL_E_ARG;
    if (capacity == 0u || capacity > SREF_SEL_MAX_BOXES)
        return SREF_SEL_E_RANGE;
    if (input_count > SREF_SEL_MAX_BOXES ||
        input_count > output_capacity)
        return SREF_SEL_E_COUNT;

    for (uint32_t i = 0; i < input_count; ++i) {
        if (input[i] >= capacity) return SREF_SEL_E_RANGE;
        output[i] = input[i];
    }

    qsort(output, input_count, sizeof(output[0]), sref_sel_u32_cmp);

    for (uint32_t i = 1; i < input_count; ++i) {
        if (output[i - 1] == output[i])
            return SREF_SEL_E_DUPLICATE;
    }

    *output_count = input_count;
    return SREF_SEL_OK;
}

static inline int sref_selector_group_size(sref_factor_profile profile) {
    switch (profile) {
        case SREF_FACTOR_2_3: return 6;
        case SREF_FACTOR_4_3: return 12;
    }
    return SREF_SEL_E_PROFILE;
}

static inline int sref_selector_group_key(uint32_t box_id,
                                          uint32_t group_size,
                                          uint32_t *group_key) {
    if (!group_key || group_size == 0u) return SREF_SEL_E_ARG;
    *group_key = box_id / group_size;
    return SREF_SEL_OK;
}

/*
 * Build group spans for a canonical sorted id array. Because ids are sorted,
 * every group occupies one contiguous index range. The caller supplies
 * group_storage with room for at least ceil(max_box_id/group_size)+1 spans;
 * for a request of N ids, N is always sufficient.
 */
static inline int sref_selector_build_groups(
        const uint32_t *sorted_ids,
        uint32_t id_count,
        uint32_t group_size,
        sref_group_span *group_storage,
        uint32_t group_capacity,
        uint32_t *group_count) {
    if (!sorted_ids || !group_storage || !group_count)
        return SREF_SEL_E_ARG;
    if (id_count == 0u) return SREF_SEL_E_EMPTY;
    if (group_size == 0u) return SREF_SEL_E_ARG;

    uint32_t groups = 0;
    uint32_t start = 0;
    uint32_t current_key = 0;

    for (uint32_t i = 0; i < id_count; ++i) {
        uint32_t key = sorted_ids[i] / group_size;
        if (i == 0) {
            current_key = key;
            start = 0;
        } else if (key != current_key) {
            if (groups >= group_capacity) return SREF_SEL_E_FULL;
            group_storage[groups].group_key = current_key;
            group_storage[groups].start_index = start;
            group_storage[groups].box_count = i - start;
            groups++;
            current_key = key;
            start = i;
        }
    }

    if (groups >= group_capacity) return SREF_SEL_E_FULL;
    group_storage[groups].group_key = current_key;
    group_storage[groups].start_index = start;
    group_storage[groups].box_count = id_count - start;
    groups++;

    *group_count = groups;
    return SREF_SEL_OK;
}

/* Convenience: canonicalize then build factor-specific group spans. */
static inline int sref_selector_prepare(
        uint32_t capacity,
        const uint32_t *input_ids,
        uint32_t input_count,
        sref_factor_profile profile,
        uint32_t *canonical_ids,
        uint32_t canonical_capacity,
        uint32_t *canonical_count,
        sref_group_span *groups,
        uint32_t group_capacity,
        uint32_t *group_count) {
    int group_size = sref_selector_group_size(profile);
    if (group_size < 0) return group_size;

    int rc = sref_selector_canonicalize(capacity, input_ids, input_count,
                                       canonical_ids, canonical_capacity,
                                       canonical_count);
    if (rc != SREF_SEL_OK) return rc;

    return sref_selector_build_groups(canonical_ids, *canonical_count,
                                      (uint32_t)group_size, groups,
                                      group_capacity, group_count);
}

#endif /* SHORTREF_SELECTOR_H */
