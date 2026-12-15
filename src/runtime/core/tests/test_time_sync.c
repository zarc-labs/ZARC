/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/time_sync.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void prepare(struct zarc_time_clock *clock)
{
    memset(clock, 0, sizeof(*clock));
    CHECK(zarc_time_declare_source(clock, 1u, 500u, true) == ZARC_OK);
    CHECK(zarc_time_declare_source(clock, 2u, 500u, false) == ZARC_OK);
    CHECK(zarc_time_allocate(clock, 1000u, 2000u, 550u) == ZARC_OK);
}

static void test_sources_and_allocation(void)
{
    struct zarc_time_clock clock;
    memset(&clock, 0, sizeof(clock));

    CHECK(zarc_time_declare_source(NULL, 1u, 10u, true) == ZARC_INVALID);
    CHECK(zarc_time_declare_source(&clock, 0u, 10u, true) == ZARC_INVALID);
    CHECK(zarc_time_declare_source(&clock, 1u, 0u, true) == ZARC_INVALID);
    CHECK(zarc_time_declare_source(&clock, 1u, 10u, true) == ZARC_OK);
    CHECK(zarc_time_declare_source(&clock, 1u, 20u, true) == ZARC_CONFLICT);
    CHECK(zarc_time_declare_source(&clock, 2u, 10u, true) == ZARC_OK);
    CHECK(zarc_time_declare_source(&clock, 3u, 10u, true) == ZARC_OK);
    CHECK(zarc_time_declare_source(&clock, 4u, 10u, true) == ZARC_OK);
    CHECK(zarc_time_declare_source(&clock, 5u, 10u, true) == ZARC_FULL);

    CHECK(zarc_time_allocate(NULL, 10u, 10u, 10u) == ZARC_INVALID);
    CHECK(zarc_time_allocate(&clock, 0u, 10u, 10u) == ZARC_INVALID);
    CHECK(zarc_time_allocate(&clock, ZARC_TIME_DRIFT_LIMIT_PPM + 1u, 10u, 10u) ==
        ZARC_INVALID);
    CHECK(zarc_time_allocate(&clock, 10u, 0u, 10u) == ZARC_INVALID);
    CHECK(zarc_time_allocate(&clock, 10u, 10u, 0u) == ZARC_INVALID);
    CHECK(zarc_time_allocate(&clock, 10u, 10u, 10u) == ZARC_OK);
    /* Reinterpreting a live base under a new allocation is refused. */
    CHECK(zarc_time_allocate(&clock, 20u, 20u, 20u) == ZARC_CONFLICT);
}

static void test_sync_refusals(void)
{
    struct zarc_time_clock clock;
    prepare(&clock);

    CHECK(zarc_time_sync(NULL, 1u, 1000u, 400u, 100u) == ZARC_INVALID);
    CHECK(zarc_time_sync(&clock, 9u, 1000u, 400u, 100u) == ZARC_INVALID);
    CHECK(zarc_time_sync(&clock, 2u, 1000u, 400u, 100u) == ZARC_UNAVAILABLE);
    /* An exact claim of zero uncertainty is not a measurement. */
    CHECK(zarc_time_sync(&clock, 1u, 1000u, 0u, 100u) == ZARC_INVALID);
    /* Better than the source declares is not achievable. */
    CHECK(zarc_time_sync(&clock, 1u, 1000u, 501u, 100u) == ZARC_INCOMPATIBLE);
    CHECK(clock.resyncs == 0u);
    CHECK(clock.refusals == 4u);

    CHECK(zarc_time_sync(&clock, 1u, 1000u, 400u, 100u) == ZARC_OK);
    CHECK(clock.epoch == 1u);
    CHECK(clock.resyncs == 1u);
    /* A local reference that went backwards cannot be ordered. */
    CHECK(zarc_time_sync(&clock, 1u, 900u, 400u, 50u) == ZARC_EXPIRED);
    CHECK(clock.monotonic == false);
    CHECK(clock.epoch == 1u);
    CHECK(clock.resyncs == 1u);
}

static void test_quality_transitions(void)
{
    struct zarc_time_clock clock;
    struct zarc_time_value value;
    prepare(&clock);

    /* Nothing has ever synchronized, so nothing is usable. */
    CHECK(zarc_time_read(&clock, 1000u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_LOST);
    CHECK(value.usable == false);
    CHECK(value.time_ms == 0u);
    CHECK(value.epoch == 0u);

    CHECK(zarc_time_sync(&clock, 1u, 100000u, 400u, 1000u) == ZARC_OK);
    CHECK(zarc_time_read(&clock, 1000u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_SYNCHRONIZED);
    CHECK(value.usable == true);
    CHECK(value.time_ms == 100000u);
    CHECK(value.uncertainty_us == 400u);
    CHECK(value.epoch == 1u);

    /* 1000 ppm over 50 ms adds 50 us, which stays inside the 550 us limit. */
    CHECK(zarc_time_read(&clock, 1050u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_SYNCHRONIZED);
    CHECK(value.time_ms == 100050u);
    CHECK(value.uncertainty_us == 450u);

    /* Past the accuracy limit but inside holdover the reading degrades. */
    CHECK(zarc_time_read(&clock, 1160u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_HOLDOVER);
    CHECK(value.usable == true);
    CHECK(value.time_ms == 100160u);
    CHECK(value.uncertainty_us == 560u);
    CHECK(clock.losses == 0u);

    /* Past the holdover window the clock is lost and the value is withdrawn. */
    CHECK(zarc_time_read(&clock, 3001u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_LOST);
    CHECK(value.usable == false);
    CHECK(value.time_ms == 0u);
    CHECK(clock.losses == 1u);
    CHECK(clock.synced == false);

    /* Only a new synchronization recovers it. */
    CHECK(zarc_time_read(&clock, 3100u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_LOST);
    CHECK(clock.losses == 1u);
    CHECK(zarc_time_sync(&clock, 1u, 200000u, 400u, 3200u) == ZARC_OK);
    CHECK(clock.epoch == 2u);
    CHECK(zarc_time_read(&clock, 3200u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_SYNCHRONIZED);
    CHECK(value.time_ms == 200000u);
    CHECK(value.epoch == 2u);
}

static void test_loss_and_regression(void)
{
    struct zarc_time_clock clock;
    struct zarc_time_value value;
    prepare(&clock);
    CHECK(zarc_time_sync(&clock, 1u, 5000u, 300u, 500u) == ZARC_OK);

    CHECK(zarc_time_lost(&clock, 600u) == ZARC_OK);
    CHECK(clock.degraded == true);
    CHECK(clock.state == ZARC_SYNC_HOLDOVER);
    CHECK(zarc_time_lost(&clock, 600u) == ZARC_CONFLICT);
    CHECK(clock.refusals == 1u);
    CHECK(zarc_time_read(&clock, 700u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_HOLDOVER);
    CHECK(value.usable == true);
    CHECK(value.time_ms == 5200u);

    /* The holdover window runs out and the clock is lost for good. */
    CHECK(zarc_time_read(&clock, 2601u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_LOST);
    CHECK(value.usable == false);
    CHECK(clock.losses == 1u);

    /* A local reference that regresses loses the clock immediately. */
    prepare(&clock);
    CHECK(zarc_time_sync(&clock, 1u, 9000u, 300u, 1000u) == ZARC_OK);
    CHECK(zarc_time_read(&clock, 900u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_LOST);
    CHECK(value.usable == false);
    CHECK(clock.monotonic == false);
    CHECK(clock.losses == 1u);
    CHECK(clock.synced == false);
}

static void test_reset(void)
{
    struct zarc_time_clock clock;
    struct zarc_time_value value;
    prepare(&clock);
    CHECK(zarc_time_sync(&clock, 1u, 7000u, 300u, 100u) == ZARC_OK);
    CHECK(clock.epoch == 1u);

    zarc_time_reset(&clock);
    /* The platform sources survive; the synchronization, the allocation and the
     * epoch do not. */
    CHECK(clock.count == 2u);
    CHECK(clock.allocated == false);
    CHECK(clock.synced == false);
    CHECK(clock.epoch == 0u);
    CHECK(zarc_time_read(&clock, 100u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_LOST);
    CHECK(value.epoch == 0u);

    CHECK(zarc_time_allocate(&clock, 2000u, 500u, 800u) == ZARC_OK);
    CHECK(zarc_time_sync(&clock, 1u, 100u, 300u, 10u) == ZARC_OK);
    CHECK(clock.epoch == 1u);
    CHECK(zarc_time_read(NULL, 0u, &value) == ZARC_INVALID);
    CHECK(zarc_time_read(&clock, 0u, NULL) == ZARC_INVALID);
    CHECK(zarc_time_read(&clock, 10u, &value) == ZARC_OK);
    CHECK(value.state == ZARC_SYNC_SYNCHRONIZED);
    CHECK(value.time_ms == 100u);
}

int main(void)
{
    test_sources_and_allocation();
    test_sync_refusals();
    test_quality_transitions();
    test_loss_and_regression();
    test_reset();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-TIME-SYNC PASS\n");
    return 0;
}
