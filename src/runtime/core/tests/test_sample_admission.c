/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/sample_admission.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_sensor_sample good(int32_t value, uint32_t tick)
{
    struct zarc_sensor_sample sample;
    memset(&sample, 0, sizeof(sample));
    sample.unit = 1u;
    sample.calibration = 1u;
    sample.epoch = 7u;
    sample.tick_ms = tick;
    sample.value = value;
    sample.kind = (uint8_t)ZARC_SENSOR_ANALOG;
    sample.quality = (uint8_t)ZARC_SENSOR_QUALITY_GOOD;
    return sample;
}

static void test_declaration(void)
{
    struct zarc_admission set;
    memset(&set, 0, sizeof(set));

    CHECK(zarc_admission_declare(NULL, 1u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_DEGRADED, false) == ZARC_INVALID);
    CHECK(zarc_admission_declare(&set, 0u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_DEGRADED, false) == ZARC_INVALID);
    CHECK(zarc_admission_declare(&set, 1u, 0u, 0, 100, 50u, 0u,
        ZARC_ADMIT_DEGRADED, false) == ZARC_INVALID);
    CHECK(zarc_admission_declare(&set, 1u, 1u, 100, 100, 50u, 0u,
        ZARC_ADMIT_DEGRADED, false) == ZARC_INVALID);
    CHECK(zarc_admission_declare(&set, 1u, 1u, 100, 0, 50u, 0u,
        ZARC_ADMIT_DEGRADED, false) == ZARC_INVALID);
    CHECK(zarc_admission_declare(&set, 1u, 1u, 0, 100, 0u, 0u,
        ZARC_ADMIT_DEGRADED, false) == ZARC_INVALID);
    CHECK(zarc_admission_declare(&set, 1u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_VALID, false) == ZARC_INVALID);
    /* A cross-clock translation needs a declared uncertainty. */
    CHECK(zarc_admission_declare(&set, 1u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_DEGRADED, true) == ZARC_INVALID);

    CHECK(zarc_admission_declare(&set, 1u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_DEGRADED, false) == ZARC_OK);
    CHECK(zarc_admission_declare(&set, 1u, 2u, 0, 100, 50u, 0u,
        ZARC_ADMIT_DEGRADED, false) == ZARC_CONFLICT);
    CHECK(zarc_admission_declare(&set, 2u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_UNAVAILABLE, false) == ZARC_OK);
    CHECK(zarc_admission_declare(&set, 3u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_UNAVAILABLE, false) == ZARC_OK);
    CHECK(zarc_admission_declare(&set, 4u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_UNAVAILABLE, false) == ZARC_OK);
    CHECK(zarc_admission_declare(&set, 5u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_UNAVAILABLE, false) == ZARC_FULL);
}

static void test_admission_rules(void)
{
    struct zarc_admission set;
    struct zarc_admission_result result;
    struct zarc_sensor_sample sample;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_admission_declare(&set, 1u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_DEGRADED, false) == ZARC_OK);

    CHECK(zarc_admission_admit(NULL, 1u, NULL, 0u, &result) == ZARC_INVALID);
    CHECK(zarc_admission_admit(&set, 1u, NULL, 0u, NULL) == ZARC_INVALID);
    CHECK(zarc_admission_admit(&set, 9u, NULL, 0u, &result) == ZARC_INVALID);
    CHECK(result.valid == false);
    CHECK(set.refusals == 1u);

    /* Missing input takes the allocated unavailable response. */
    CHECK(zarc_admission_admit(&set, 1u, NULL, 1000u, &result) == ZARC_OK);
    CHECK(result.verdict == ZARC_ADMIT_UNAVAILABLE);
    CHECK(result.reason == ZARC_ADMIT_REASON_MISSING);
    CHECK(result.valid == false);

    sample = good(10, 1000u);
    sample.epoch = 0u;
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.reason == ZARC_ADMIT_REASON_MISSING);
    CHECK(result.valid == false);

    sample = good(10, 1000u);
    sample.quality = (uint8_t)ZARC_SENSOR_QUALITY_INVALID;
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.verdict == ZARC_ADMIT_UNAVAILABLE);
    CHECK(result.reason == ZARC_ADMIT_REASON_QUALITY);
    CHECK(result.value == 0);

    sample = good(10, 0u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.reason == ZARC_ADMIT_REASON_CLOCK);
    CHECK(result.valid == false);

    sample = good(10, 1001u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.reason == ZARC_ADMIT_REASON_FUTURE);
    CHECK(result.valid == false);

    /* The age boundary itself is admissible; one millisecond past it is not. */
    sample = good(10, 950u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.verdict == ZARC_ADMIT_VALID);
    CHECK(result.valid == true);
    CHECK(result.value == 10);
    CHECK(result.age_ms == 50u);

    sample = good(10, 949u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.verdict == ZARC_ADMIT_UNAVAILABLE);
    CHECK(result.reason == ZARC_ADMIT_REASON_STALE);
    CHECK(result.valid == false);
    CHECK(result.age_ms == 51u);

    /* Both value boundaries are inside the domain. */
    sample = good(0, 1000u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.valid == true);
    sample = good(100, 1000u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.valid == true);

    /* Out of domain the value is never valid, and this allocation calls it
     * degraded rather than unavailable. */
    sample = good(101, 1000u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.verdict == ZARC_ADMIT_DEGRADED);
    CHECK(result.reason == ZARC_ADMIT_REASON_RANGE);
    CHECK(result.valid == false);
    CHECK(result.value == 101);
    CHECK(set.degraded == 1u);

    CHECK(zarc_admission_declare(&set, 2u, 1u, 0, 100, 50u, 0u,
        ZARC_ADMIT_UNAVAILABLE, false) == ZARC_OK);
    sample = good(-1, 1000u);
    CHECK(zarc_admission_admit(&set, 2u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.verdict == ZARC_ADMIT_UNAVAILABLE);
    CHECK(result.reason == ZARC_ADMIT_REASON_RANGE);
    CHECK(result.value == 0);
    CHECK(set.unavailable == 7u);
    CHECK(set.admitted == 3u);
}

static void test_cross_clock(void)
{
    struct zarc_admission set;
    struct zarc_admission_result result;
    struct zarc_sensor_sample sample;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_admission_declare(&set, 1u, 2u, 0, 100, 120u, 10u,
        ZARC_ADMIT_UNAVAILABLE, true) == ZARC_OK);

    /* The translation uncertainty is added to the age, so a sample is never
     * claimed fresher than the declared bound allows. */
    sample = good(10, 900u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.valid == true);
    CHECK(result.age_ms == 110u);

    /* Exactly on the bound once the uncertainty is included is still valid. */
    sample = good(10, 890u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.valid == true);
    CHECK(result.age_ms == 120u);

    /* One millisecond beyond it is stale, which the raw age alone would not
     * have shown. */
    sample = good(10, 889u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, 1000u, &result) == ZARC_OK);
    CHECK(result.reason == ZARC_ADMIT_REASON_STALE);
    CHECK(result.age_ms == 121u);
    CHECK(result.valid == false);
}

static void test_cross_clock_wide_age(void)
{
    struct zarc_admission set = {0};
    struct zarc_admission_result result;
    struct zarc_sensor_sample sample = good(10, 1u);
    CHECK(zarc_admission_declare(&set, 1u, 2u, 0, 100, UINT32_MAX, 2u,
        ZARC_ADMIT_UNAVAILABLE, true) == ZARC_OK);
    CHECK(zarc_admission_admit(&set, 1u, &sample, UINT32_MAX - 2u, &result) == ZARC_OK);
    CHECK(result.valid && result.age_ms == UINT32_MAX - 1u);
    CHECK(zarc_admission_admit(&set, 1u, &sample, UINT32_MAX - 1u, &result) == ZARC_OK);
    CHECK(result.valid && result.age_ms == UINT32_MAX);
    CHECK(zarc_admission_admit(&set, 1u, &sample, UINT32_MAX, &result) == ZARC_OK);
    CHECK(!result.valid && result.verdict == ZARC_ADMIT_UNAVAILABLE);
    CHECK(result.reason == ZARC_ADMIT_REASON_STALE && result.value == 0);
    CHECK(result.age_ms == UINT32_MAX);
    CHECK(set.admitted == 2u && set.unavailable == 1u);
    CHECK(zarc_admission_declare(&set, 2u, 2u, 0, 100, 50u, UINT32_MAX,
        ZARC_ADMIT_UNAVAILABLE, true) == ZARC_OK);
    CHECK(zarc_admission_admit(&set, 2u, &sample, 2u, &result) == ZARC_OK);
    CHECK(!result.valid && result.reason == ZARC_ADMIT_REASON_STALE);
    CHECK(result.age_ms == UINT32_MAX && set.admitted == 2u && set.unavailable == 2u);
}

static void test_ordered_stream(void)
{
    struct zarc_sample_stream stream;
    enum zarc_stream_delivery delivery;

    CHECK(zarc_stream_bind(NULL, 5u, true) == ZARC_INVALID);
    memset(&stream, 0, sizeof(stream));
    CHECK(zarc_stream_bind(&stream, 0u, true) == ZARC_INVALID);
    CHECK(zarc_stream_bind(&stream, 5u, true) == ZARC_OK);
    CHECK(stream.epoch == 5u);
    CHECK(stream.ordered == true);

    CHECK(zarc_stream_accept(NULL, 5u, 1u, &delivery) == ZARC_INVALID);
    CHECK(zarc_stream_accept(&stream, 5u, 1u, NULL) == ZARC_INVALID);
    CHECK(zarc_stream_accept(&stream, 0u, 1u, &delivery) == ZARC_INVALID);
    CHECK(stream.refused == 1u);

    CHECK(zarc_stream_accept(&stream, 5u, 1u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_NEW);
    /* Reusing an identity is never a fresh sample. */
    CHECK(zarc_stream_accept(&stream, 5u, 1u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_DUPLICATE);
    CHECK(zarc_stream_accept(&stream, 5u, 3u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_NEW);
    CHECK(zarc_stream_accept(&stream, 5u, 2u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_OUT_OF_ORDER);
    CHECK(stream.out_of_order == 1u);
    CHECK(stream.accepted == 2u);
    CHECK(stream.duplicates == 1u);

    /* The counter wraps from the top of the space back to a low value. */
    CHECK(zarc_stream_accept(&stream, 5u, 0xFFFFFFFFu, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_NEW);
    CHECK(zarc_stream_accept(&stream, 5u, 1u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_WRAP);
    CHECK(stream.wraps == 1u);
    CHECK(zarc_stream_accept(&stream, 5u, 2u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_NEW);

    /* A new producer epoch restarts the sequence. */
    CHECK(zarc_stream_accept(&stream, 6u, 0u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_RESTART);
    CHECK(stream.epoch == 6u);
    CHECK(stream.restarts == 1u);
    CHECK(zarc_stream_accept(&stream, 6u, 0u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_DUPLICATE);
    /* A sample from an epoch that has already been superseded is lost. */
    CHECK(zarc_stream_accept(&stream, 4u, 9u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_LOST_EPOCH);
    CHECK(stream.refused == 2u);
}

static void test_unordered_stream(void)
{
    struct zarc_sample_stream stream;
    enum zarc_stream_delivery delivery;
    memset(&stream, 0, sizeof(stream));
    CHECK(zarc_stream_bind(&stream, 3u, false) == ZARC_OK);

    /* An unordered profile makes no increasing-sequence claim, so a lower
     * sequence is a different sample and not a reordering. */
    CHECK(zarc_stream_accept(&stream, 3u, 50u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_NEW);
    CHECK(zarc_stream_accept(&stream, 3u, 7u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_NEW);
    CHECK(stream.out_of_order == 0u);
    CHECK(stream.wraps == 0u);
    CHECK(zarc_stream_accept(&stream, 3u, 7u, &delivery) == ZARC_OK);
    CHECK(delivery == ZARC_STREAM_DUPLICATE);
    CHECK(stream.accepted == 2u);
    CHECK(stream.duplicates == 1u);
}

int main(void)
{
    test_declaration();
    test_admission_rules();
    test_cross_clock();
    test_cross_clock_wide_age();
    test_ordered_stream();
    test_unordered_stream();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-SAMPLE-ADMISSION PASS\n");
    return 0;
}
