/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/record_identity.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

#define SCHEMA 3u
#define BUILD 0xA1u

static void seal(struct zarc_record_registry *registry)
{
    memset(registry, 0, sizeof(*registry));
    CHECK(zarc_record_publish(registry, SCHEMA, BUILD) == ZARC_OK);
}

static void test_publish(void)
{
    struct zarc_record_registry registry;
    memset(&registry, 0, sizeof(registry));
    CHECK(zarc_record_publish(NULL, SCHEMA, BUILD) == ZARC_INVALID);
    CHECK(zarc_record_publish(&registry, 0u, BUILD) == ZARC_INVALID);
    CHECK(zarc_record_publish(&registry, SCHEMA, 0u) == ZARC_INVALID);
    CHECK(registry.sealed == false);

    CHECK(zarc_record_publish(&registry, SCHEMA, BUILD) == ZARC_OK);
    CHECK(registry.sealed == true);
    CHECK(registry.schema == SCHEMA);
    CHECK(registry.build == BUILD);
    /* One producer, one identity. */
    CHECK(zarc_record_publish(&registry, 4u, 0xB2u) == ZARC_CONFLICT);
    CHECK(registry.refusals == 1u);
    CHECK(registry.schema == SCHEMA);
}

static void test_allocate(void)
{
    struct zarc_record_registry registry;
    uint32_t correlation = 0u;
    memset(&registry, 0, sizeof(registry));
    CHECK(zarc_record_allocate(NULL, &correlation) == ZARC_INVALID);
    CHECK(zarc_record_allocate(&registry, NULL) == ZARC_INVALID);
    /* No allocation before the identity is published. */
    CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_UNAVAILABLE);

    seal(&registry);
    CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_OK);
    CHECK(correlation == 1u);
    CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_OK);
    CHECK(correlation == 2u);
    registry.next_correlation = UINT32_MAX - 1u;
    CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_OK);
    CHECK(correlation == UINT32_MAX);
    CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_FULL);
}

static void test_identify(void)
{
    struct zarc_record_registry registry;
    struct zarc_record_identity record;
    uint32_t correlation = 0u;
    memset(&record, 0, sizeof(record));
    seal(&registry);
    CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_OK);
    CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_OK);
    CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_OK);

    CHECK(zarc_record_identify(NULL, &record, 1u, 1u, 1u,
        ZARC_RECORD_QUALITY_GOOD, 1u, true, false) == ZARC_INVALID);
    CHECK(zarc_record_identify(&registry, NULL, 1u, 1u, 1u,
        ZARC_RECORD_QUALITY_GOOD, 1u, true, false) == ZARC_INVALID);
    CHECK(zarc_record_identify(&registry, &record, 0u, 1u, 1u,
        ZARC_RECORD_QUALITY_GOOD, 1u, true, false) == ZARC_INVALID);
    CHECK(zarc_record_identify(&registry, &record, 1u, 0u, 1u,
        ZARC_RECORD_QUALITY_GOOD, 1u, true, false) == ZARC_INVALID);
    /* The monotonic timestamp is required. */
    CHECK(zarc_record_identify(&registry, &record, 1u, 1u, 0u,
        ZARC_RECORD_QUALITY_GOOD, 1u, true, false) == ZARC_INVALID);
    CHECK(zarc_record_identify(&registry, &record, 1u, 1u, 1u,
        (enum zarc_record_quality)9, 1u, true, false) == ZARC_INVALID);
    /* Protected data is excluded, not redacted. */
    CHECK(zarc_record_identify(&registry, &record, 1u, 1u, 1u,
        ZARC_RECORD_QUALITY_GOOD, 1u, true, true) == ZARC_DENIED);
    CHECK(registry.refusals == 1u);
    /* A correlation identifier that this producer never allocated. */
    CHECK(zarc_record_identify(&registry, &record, 1u, 1u, 1u,
        ZARC_RECORD_QUALITY_GOOD, 0u, true, false) == ZARC_INVALID);
    CHECK(zarc_record_identify(&registry, &record, 1u, 1u, 1u,
        ZARC_RECORD_QUALITY_GOOD, 99u, true, false) == ZARC_INVALID);
    /* Good quality without a synchronized clock is a contradiction. */
    CHECK(zarc_record_identify(&registry, &record, 1u, 1u, 1u,
        ZARC_RECORD_QUALITY_GOOD, 1u, false, false) == ZARC_INVALID);

    CHECK(zarc_record_identify(&registry, &record, 4u, 7u, 900u,
        ZARC_RECORD_QUALITY_DEGRADED, 1u, false, false) == ZARC_OK);
    CHECK(record.source == 4u);
    CHECK(record.epoch == 7u);
    CHECK(record.timestamp_ms == 900u);
    CHECK(record.quality == ZARC_RECORD_QUALITY_DEGRADED);
    CHECK(record.schema == SCHEMA);
    CHECK(record.build == BUILD);
    CHECK(record.correlation == 1u);
    CHECK(record.synchronized == false);
    CHECK(registry.records == 1u);

    CHECK(zarc_record_identify(&registry, &record, 4u, 7u, 950u,
        ZARC_RECORD_QUALITY_GOOD, 2u, true, false) == ZARC_OK);
    CHECK(record.quality == ZARC_RECORD_QUALITY_GOOD);
    CHECK(record.synchronized == true);
    CHECK(registry.records == 2u);
}

static void test_verify(void)
{
    struct zarc_record_registry registry;
    struct zarc_record_identity record;
    uint32_t correlation = 0u;
    memset(&record, 0, sizeof(record));
    seal(&registry);
    CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_OK);
    CHECK(zarc_record_identify(&registry, &record, 4u, 7u, 900u,
        ZARC_RECORD_QUALITY_GOOD, 1u, true, false) == ZARC_OK);

    CHECK(zarc_record_verify(NULL, &record) == ZARC_INVALID);
    CHECK(zarc_record_verify(&registry, NULL) == ZARC_INVALID);
    CHECK(zarc_record_verify(&registry, &record) == ZARC_OK);

    /* Field-by-field golden validation. */
    record.build = 0xB2u;
    CHECK(zarc_record_verify(&registry, &record) == ZARC_INCOMPATIBLE);
    record.build = BUILD;
    record.schema = 4u;
    CHECK(zarc_record_verify(&registry, &record) == ZARC_INCOMPATIBLE);
    record.schema = SCHEMA;
    record.correlation = 9u;
    CHECK(zarc_record_verify(&registry, &record) == ZARC_INCOMPATIBLE);
    record.correlation = 1u;
    record.timestamp_ms = 0u;
    CHECK(zarc_record_verify(&registry, &record) == ZARC_INVALID);
    record.timestamp_ms = 900u;
    record.source = 0u;
    CHECK(zarc_record_verify(&registry, &record) == ZARC_INVALID);
    record.source = 4u;
    /* An unsynchronized record claiming good quality is not a golden record. */
    record.synchronized = false;
    CHECK(zarc_record_verify(&registry, &record) == ZARC_INVALID);
    record.quality = ZARC_RECORD_QUALITY_DEGRADED;
    CHECK(zarc_record_verify(&registry, &record) == ZARC_OK);

    {
        struct zarc_record_registry open;
        memset(&open, 0, sizeof(open));
        CHECK(zarc_record_verify(&open, &record) == ZARC_UNAVAILABLE);
    }
}

static void test_correlation(void)
{
    struct zarc_record_registry registry;
    struct zarc_record_identity first;
    struct zarc_record_identity second;
    uint32_t correlation = 0u;
    unsigned i;
    memset(&first, 0, sizeof(first));
    memset(&second, 0, sizeof(second));
    seal(&registry);

    CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_OK);
    CHECK(zarc_record_identify(&registry, &first, 1u, 2u, 100u,
        ZARC_RECORD_QUALITY_GOOD, correlation, true, false) == ZARC_OK);
    CHECK(zarc_record_identify(&registry, &second, 2u, 2u, 101u,
        ZARC_RECORD_QUALITY_GOOD, correlation, true, false) == ZARC_OK);

    CHECK(zarc_record_correlate(NULL, &first, &second) == ZARC_INVALID);
    CHECK(zarc_record_correlate(&registry, NULL, &second) == ZARC_INVALID);
    CHECK(zarc_record_correlate(&registry, &first, NULL) == ZARC_INVALID);
    CHECK(zarc_record_correlate(&registry, &first, &second) == ZARC_OK);
    CHECK(registry.correlated_count == 1u);
    CHECK(registry.correlated[0] == correlation);
    /* Joining the same pair again does not grow the record. */
    CHECK(zarc_record_correlate(&registry, &first, &second) == ZARC_OK);
    CHECK(registry.correlated_count == 1u);

    /* Different identifiers do not correlate. */
    {
        uint32_t other_id = 0u;
        struct zarc_record_identity other = first;
        CHECK(zarc_record_allocate(&registry, &other_id) == ZARC_OK);
        other.correlation = other_id;
        CHECK(zarc_record_correlate(&registry, &first, &other) == ZARC_CONFLICT);
        CHECK(registry.refusals == 1u);
        /* A cross-service join needs two different sources. */
        {
            struct zarc_record_identity same = first;
            CHECK(zarc_record_correlate(&registry, &first, &same) ==
                ZARC_INCOMPATIBLE);
            CHECK(registry.refusals == 2u);
        }
    }

    /* The bounded join list fills rather than growing without limit. */
    for (i = 1u; i < ZARC_RECORD_CORRELATIONS; i++) {
        struct zarc_record_identity a = first;
        struct zarc_record_identity b = second;
        CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_OK);
        a.correlation = correlation;
        b.correlation = correlation;
        CHECK(zarc_record_correlate(&registry, &a, &b) == ZARC_OK);
    }
    CHECK(registry.correlated_count == ZARC_RECORD_CORRELATIONS);
    {
        struct zarc_record_identity a = first;
        struct zarc_record_identity b = second;
        CHECK(zarc_record_allocate(&registry, &correlation) == ZARC_OK);
        a.correlation = correlation;
        b.correlation = correlation;
        CHECK(zarc_record_correlate(&registry, &a, &b) == ZARC_FULL);
        CHECK(registry.correlated_count == ZARC_RECORD_CORRELATIONS);
    }
}

int main(void)
{
    test_publish();
    test_allocate();
    test_identify();
    test_verify();
    test_correlation();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-RECORD-IDENTITY PASS\n");
    return 0;
}
