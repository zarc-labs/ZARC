/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/telemetry_export.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void publish(struct zarc_telemetry_exporter *exporter, uint32_t scope,
    uint32_t configuration)
{
    memset(exporter, 0, sizeof(*exporter));
    CHECK(zarc_telemetry_publish(exporter, 0xC0u, configuration, scope, 100u) ==
        ZARC_OK);
}

static void test_publish(void)
{
    struct zarc_telemetry_exporter exporter;
    memset(&exporter, 0, sizeof(exporter));
    CHECK(zarc_telemetry_publish(NULL, 1u, 0u, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_telemetry_publish(&exporter, 0u, 0u, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_telemetry_publish(&exporter, 1u, 0u, 0u, 1u) == ZARC_INVALID);
    CHECK(zarc_telemetry_publish(&exporter, 1u, 0u, 1u, 0u) == ZARC_INVALID);
    /* An unallocated configuration identity is allowed and stays unknown. */
    CHECK(zarc_telemetry_publish(&exporter, 1u, 0u, 0xFu, 10u) == ZARC_OK);
    CHECK(exporter.sealed == true);
    CHECK(zarc_telemetry_publish(&exporter, 2u, 0u, 0xFu, 10u) == ZARC_CONFLICT);
    CHECK(exporter.conflicts == 1u);
    CHECK(exporter.controller == 1u);
}

static void test_scope(void)
{
    struct zarc_telemetry_exporter exporter;
    memset(&exporter, 0, sizeof(exporter));
    /* Nothing is declared before the policy is published. */
    CHECK(zarc_telemetry_field(&exporter, 10u) == ZARC_UNAVAILABLE);
    CHECK(exporter.refusals == 1u);

    publish(&exporter, 0x3u, 0u);
    CHECK(zarc_telemetry_field(NULL, 10u) == ZARC_INVALID);
    CHECK(zarc_telemetry_field(&exporter, 0u) == ZARC_INVALID);
    CHECK(zarc_telemetry_field(&exporter, 10u) == ZARC_OK);
    CHECK(zarc_telemetry_field(&exporter, 11u) == ZARC_OK);
    /* Field index 2 is outside the approved scope. */
    CHECK(zarc_telemetry_field(&exporter, 12u) == ZARC_DENIED);
    CHECK(exporter.refusals == 1u);
    CHECK(exporter.count == 2u);
    CHECK(zarc_telemetry_field(&exporter, 10u) == ZARC_CONFLICT);

    publish(&exporter, 0xFu, 0u);
    CHECK(zarc_telemetry_field(&exporter, 10u) == ZARC_OK);
    CHECK(zarc_telemetry_field(&exporter, 11u) == ZARC_OK);
    CHECK(zarc_telemetry_field(&exporter, 12u) == ZARC_OK);
    CHECK(zarc_telemetry_field(&exporter, 13u) == ZARC_OK);
    CHECK(zarc_telemetry_field(&exporter, 14u) == ZARC_FULL);
}

static void test_freshness(void)
{
    struct zarc_telemetry_exporter exporter;
    struct zarc_telemetry_snapshot snapshot;
    publish(&exporter, 0xFu, 0x900u);
    CHECK(zarc_telemetry_field(&exporter, 10u) == ZARC_OK);
    CHECK(zarc_telemetry_field(&exporter, 11u) == ZARC_OK);

    CHECK(zarc_telemetry_record(&exporter, 10u, 42u, 100u) == ZARC_OK);
    /* Field 11 was declared but never reported. */
    CHECK(zarc_telemetry_export(&exporter, 150u, &snapshot) == ZARC_OK);
    CHECK(snapshot.controller == 0xC0u);
    CHECK(snapshot.configuration == 0x900u);
    CHECK(snapshot.configuration_known == true);
    CHECK(snapshot.exported_ms == 150u);
    CHECK(snapshot.count == 2u);
    CHECK(snapshot.fields[0].id == 10u);
    CHECK(snapshot.fields[0].value == 42u);
    CHECK(snapshot.fields[0].age_ms == 50u);
    CHECK(snapshot.fields[0].quality == ZARC_TELEMETRY_FRESH);
    CHECK(snapshot.fields[1].quality == ZARC_TELEMETRY_LOST);
    CHECK(snapshot.fields[1].age_ms == 0u);
    CHECK(snapshot.pressure == false);
    CHECK(exporter.exports == 1u);

    /* The same value, long after the freshness limit, is stale. */
    CHECK(zarc_telemetry_export(&exporter, 300u, &snapshot) == ZARC_OK);
    CHECK(snapshot.fields[0].age_ms == 200u);
    CHECK(snapshot.fields[0].quality == ZARC_TELEMETRY_STALE);

    /* An unallocated configuration identity is exported as unknown. */
    publish(&exporter, 0xFu, 0u);
    CHECK(zarc_telemetry_field(&exporter, 10u) == ZARC_OK);
    CHECK(zarc_telemetry_export(&exporter, 10u, &snapshot) == ZARC_OK);
    CHECK(snapshot.configuration == 0u);
    CHECK(snapshot.configuration_known == false);
}

static void test_delayed(void)
{
    struct zarc_telemetry_exporter exporter;
    struct zarc_telemetry_snapshot snapshot;
    publish(&exporter, 0xFu, 0u);
    CHECK(zarc_telemetry_field(&exporter, 10u) == ZARC_OK);

    CHECK(zarc_telemetry_record(&exporter, 10u, 200u, 200u) == ZARC_OK);
    CHECK(zarc_telemetry_export(&exporter, 250u, &snapshot) == ZARC_OK);
    CHECK(snapshot.fields[0].value == 200u);

    /* A delayed sample never overwrites the newer value. */
    CHECK(zarc_telemetry_record(&exporter, 10u, 100u, 100u) == ZARC_OK);
    CHECK(zarc_telemetry_export(&exporter, 260u, &snapshot) == ZARC_OK);
    CHECK(exporter.delayed == 1u);
    CHECK(snapshot.fields[0].value == 200u);
    CHECK(snapshot.fields[0].age_ms == 60u);

    /* A sample from the future cannot be exported. */
    CHECK(zarc_telemetry_record(&exporter, 10u, 300u, 400u) == ZARC_OK);
    CHECK(zarc_telemetry_export(&exporter, 300u, &snapshot) == ZARC_INVALID);
}

static void test_export_retry(void)
{
    struct zarc_telemetry_exporter exporter;
    struct zarc_telemetry_snapshot snapshot;
    publish(&exporter, 0xFu, 0u);
    CHECK(zarc_telemetry_field(&exporter, 10u) == ZARC_OK);
    CHECK(zarc_telemetry_field(&exporter, 11u) == ZARC_OK);
    CHECK(zarc_telemetry_record(&exporter, 10u, 42u, 100u) == ZARC_OK);
    CHECK(zarc_telemetry_export(&exporter, 150u, &snapshot) == ZARC_OK);
    CHECK(zarc_telemetry_record(&exporter, 10u, 43u, 175u) == ZARC_OK);
    CHECK(zarc_telemetry_record(&exporter, 11u, 44u, 250u) == ZARC_OK);

    /* A rejected snapshot must leave all staged values available for retry. */
    CHECK(zarc_telemetry_export(&exporter, 200u, &snapshot) == ZARC_INVALID);
    CHECK(exporter.fields[0].value == 42u);
    CHECK(exporter.fields[0].timestamp_ms == 100u);
    CHECK(exporter.fields[1].reported == false);
    CHECK(exporter.pending_count == 2u);
    CHECK(exporter.refusals == 1u);
    CHECK(exporter.exports == 1u);
    CHECK(snapshot.exported_ms == 150u);
    CHECK(snapshot.fields[0].value == 42u);

    CHECK(zarc_telemetry_export(&exporter, 250u, &snapshot) == ZARC_OK);
    CHECK(snapshot.fields[0].value == 43u);
    CHECK(snapshot.fields[1].value == 44u);
    CHECK(exporter.pending_count == 0u);
    CHECK(exporter.delayed == 0u);
    CHECK(exporter.exports == 2u);
}

static void test_pressure(void)
{
    struct zarc_telemetry_exporter exporter;
    struct zarc_telemetry_snapshot snapshot;
    publish(&exporter, 0xFu, 0u);
    CHECK(zarc_telemetry_field(&exporter, 10u) == ZARC_OK);

    CHECK(zarc_telemetry_record(NULL, 10u, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_telemetry_record(&exporter, 10u, 1u, 0u) == ZARC_INVALID);
    /* An undeclared field is unknown, not silently exported. */
    CHECK(zarc_telemetry_record(&exporter, 99u, 1u, 1u) == ZARC_UNKNOWN);

    /* The staging buffer is bounded to the field count. */
    CHECK(zarc_telemetry_record(&exporter, 10u, 1u, 10u) == ZARC_OK);
    CHECK(zarc_telemetry_record(&exporter, 10u, 2u, 20u) == ZARC_OK);
    CHECK(zarc_telemetry_record(&exporter, 10u, 3u, 30u) == ZARC_OK);
    CHECK(zarc_telemetry_record(&exporter, 10u, 4u, 40u) == ZARC_OK);
    CHECK(zarc_telemetry_record(&exporter, 10u, 5u, 50u) == ZARC_FULL);
    CHECK(exporter.pressure == true);
    CHECK(exporter.drops == 1u);

    CHECK(zarc_telemetry_export(&exporter, 60u, &snapshot) == ZARC_OK);
    CHECK(snapshot.pressure == true);
    CHECK(snapshot.fields[0].value == 4u);
    CHECK(exporter.pending_count == 0u);

    CHECK(zarc_telemetry_export(NULL, 60u, &snapshot) == ZARC_INVALID);
    CHECK(zarc_telemetry_export(&exporter, 60u, NULL) == ZARC_INVALID);
    CHECK(zarc_telemetry_export(&exporter, 0u, &snapshot) == ZARC_INVALID);

    memset(&exporter, 0, sizeof(exporter));
    CHECK(zarc_telemetry_export(&exporter, 60u, &snapshot) == ZARC_UNAVAILABLE);
    CHECK(zarc_telemetry_record(&exporter, 10u, 1u, 1u) == ZARC_UNAVAILABLE);
}

/* Two fictional controller instances use separate logical times and values.
 * Identical local field identifiers must not imply identical sources. */
static void test_independent_synthetic_sources(void)
{
    struct zarc_telemetry_exporter front = {0}, rear = {0};
    struct zarc_telemetry_snapshot a, b;
    CHECK(zarc_telemetry_publish(&front, 1u, 101u, 1u, 100u) == ZARC_OK);
    CHECK(zarc_telemetry_publish(&rear, 2u, 202u, 1u, 20u) == ZARC_OK);
    CHECK(zarc_telemetry_field(&front, 10u) == ZARC_OK);
    CHECK(zarc_telemetry_field(&rear, 10u) == ZARC_OK);
    CHECK(zarc_telemetry_record(&front, 10u, 11u, 50u) == ZARC_OK);
    CHECK(zarc_telemetry_record(&rear, 10u, 22u, 500u) == ZARC_OK);
    CHECK(zarc_telemetry_export(&front, 80u, &a) == ZARC_OK);
    CHECK(rear.pending_count == 1u);
    CHECK(rear.exports == 0u);
    CHECK(zarc_telemetry_export(&rear, 525u, &b) == ZARC_OK);
    CHECK(a.controller == 1u && b.controller == 2u);
    CHECK(a.configuration == 101u && b.configuration == 202u);
    CHECK(a.fields[0].id == b.fields[0].id);
    CHECK(a.fields[0].value == 11u && b.fields[0].value == 22u);
    CHECK(a.fields[0].age_ms == 30u && b.fields[0].age_ms == 25u);
    CHECK(a.fields[0].quality == ZARC_TELEMETRY_FRESH);
    CHECK(b.fields[0].quality == ZARC_TELEMETRY_STALE);
    CHECK(a.exported_ms == 80u && b.exported_ms == 525u);
    CHECK(zarc_telemetry_record(&front, 10u, 33u, 90u) == ZARC_OK);
    CHECK(zarc_telemetry_export(&front, 95u, &a) == ZARC_OK);
    CHECK(a.fields[0].value == 33u);
    CHECK(b.fields[0].value == 22u);
    CHECK(rear.fields[0].value == 22u && rear.exports == 1u);
}

int main(void)
{
    test_publish();
    test_scope();
    test_freshness();
    test_delayed();
    test_export_retry();
    test_pressure();
    test_independent_synthetic_sources();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-TELEMETRY-EXPORT PASS\n");
    return 0;
}
