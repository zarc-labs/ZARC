/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_RESPONSE_TIME_CONFORMANCE_TEST_H
#define ZARC_RESPONSE_TIME_CONFORMANCE_TEST_H
#include "zarc/scheduling.h"

/* ARCH-REV-000004: this header records the native half of the response-time
 * conformance evidence. The shared task-set corpus is
 * tests/fixtures/conformance/response-time-task-sets.json and the differential
 * comparison of both engines is tests/platform/test_response_time_conformance.py.
 * The cases below are the same task sets, kept here so the portable native suite
 * alone still fails when a ceiling or the recurrence changes under either engine. */

/* Six unit-execution power-of-two producers plus one consumer. Every producer
 * deadline is its own converged bound, so the whole set is schedulable. With a
 * base demand of 15 the recurrence needs 127 passes, one below
 * ZARC_SCHEDULE_MAX_ITERATIONS; with 16 it needs 130 passes. */
static const uint32_t conformance_periods[] = {2u, 4u, 8u, 16u, 32u, 64u};
static const uint32_t conformance_bounds[] = {1u, 2u, 4u, 8u, 16u, 32u};

static size_t conformance_chain(struct zarc_schedule_task *tasks, uint32_t execution,
                                uint32_t blocking, uint32_t deadline)
{
    size_t index;
    for (index = 0; index < 6u; ++index) {
        tasks[index].id = (uint32_t)(index + 1u);
        tasks[index].priority = (uint32_t)index;
        tasks[index].period = conformance_periods[index];
        tasks[index].deadline = conformance_bounds[index];
        tasks[index].execution = 1u;
        tasks[index].blocking = 0u;
    }
    tasks[6].id = 7u;
    tasks[6].priority = 6u;
    tasks[6].period = deadline;
    tasks[6].deadline = deadline;
    tasks[6].execution = execution;
    tasks[6].blocking = blocking;
    return 7u;
}

static int response_time_conformance_test(void)
{
    struct zarc_schedule_task tasks[ZARC_MAX_SERVICES];
    struct zarc_schedule_bound out[ZARC_MAX_SERVICES];
    struct zarc_schedule_task wide[9];
    struct zarc_schedule_bound wide_out[9];
    size_t index, count;

    /* The ceilings the differential contract is written against. A silent change
     * here must break this check and the platform-side corpus assertion. */
    CHECK(ZARC_MAX_SERVICES == 8u);
    CHECK(ZARC_SCHEDULE_MAX_ITERATIONS == 128u);

    for (index = 0; index < ZARC_MAX_SERVICES; ++index) {
        out[index].id = 0u;
        out[index].response = 0u;
    }
    count = conformance_chain(tasks, 10u, 5u, 960u);
    CHECK(zarc_schedule_analyze(tasks, count, out, ZARC_MAX_SERVICES) == ZARC_OK);
    for (index = 0; index < count; ++index) {
        CHECK(out[index].id == (uint32_t)(index + 1u));
    }
    CHECK(out[6].response == 960u);

    /* 130 required passes: the native ceiling is exhausted, so nothing is
     * published even though the platform engine converges and reports PASS. */
    for (index = 0; index < ZARC_MAX_SERVICES; ++index) {
        out[index].id = 77u;
        out[index].response = 78u;
    }
    count = conformance_chain(tasks, 15u, 1u, 1024u);
    CHECK(zarc_schedule_analyze(tasks, count, out, ZARC_MAX_SERVICES) == ZARC_UNKNOWN);
    for (index = 0; index < count; ++index) {
        CHECK(out[index].id == 77u && out[index].response == 78u);
    }

    /* Provable deadline exceedance is a different answer than non-convergence. */
    count = conformance_chain(tasks, 10u, 5u, 200u);
    CHECK(zarc_schedule_analyze(tasks, count, out, ZARC_MAX_SERVICES) == ZARC_UNAVAILABLE);

    /* Unit utilization never converges, and a maximal period keeps the iterate
     * inside its deadline for the whole run. */
    tasks[0].id = 1u; tasks[0].priority = 0u; tasks[0].period = 2u;
    tasks[0].deadline = 2u; tasks[0].execution = 2u; tasks[0].blocking = 0u;
    tasks[1].id = 2u; tasks[1].priority = 1u; tasks[1].period = UINT32_MAX;
    tasks[1].deadline = UINT32_MAX; tasks[1].execution = 1u; tasks[1].blocking = 0u;
    CHECK(zarc_schedule_analyze(tasks, 2u, out, ZARC_MAX_SERVICES) == ZARC_UNKNOWN);

    /* One task at the uint32 ceiling that is schedulable, then its miss case. */
    tasks[0].id = 1u; tasks[0].period = 10u; tasks[0].deadline = 10u;
    tasks[0].execution = 2u; tasks[0].priority = 0u; tasks[0].blocking = 0u;
    tasks[1].id = 2u; tasks[1].period = UINT32_MAX; tasks[1].deadline = UINT32_MAX;
    tasks[1].execution = 1u; tasks[1].priority = 1u; tasks[1].blocking = 0u;
    CHECK(zarc_schedule_analyze(tasks, 2u, out, ZARC_MAX_SERVICES) == ZARC_OK);
    CHECK(out[1].response == 3u);
    tasks[1].execution = UINT32_MAX - 1u;
    CHECK(zarc_schedule_analyze(tasks, 2u, out, ZARC_MAX_SERVICES) == ZARC_UNAVAILABLE);

    /* Above the native task ceiling the analysis is refused before any element
     * moves, while the platform engine accepts up to its own 128 task ceiling. */
    for (index = 0; index < 9u; ++index) {
        wide[index].id = (uint32_t)(index + 1u);
        wide[index].priority = (uint32_t)index;
        wide[index].period = 10u * (uint32_t)(index + 1u);
        wide[index].deadline = 10u * (uint32_t)(index + 1u);
        wide[index].execution = 1u;
        wide[index].blocking = 0u;
        wide_out[index].id = 55u;
        wide_out[index].response = 56u;
    }
    CHECK(zarc_schedule_analyze(wide, 9u, wide_out, 9u) == ZARC_INVALID);
    CHECK(wide_out[0].response == 56u && wide_out[8].response == 56u);

    /* Duplicate identities and priorities are refused, not analysed. */
    count = conformance_chain(tasks, 10u, 5u, 960u);
    tasks[1].priority = 0u;
    CHECK(zarc_schedule_analyze(tasks, count, out, ZARC_MAX_SERVICES) == ZARC_CONFLICT);
    tasks[1].priority = 1u;
    tasks[2].id = 1u;
    CHECK(zarc_schedule_analyze(tasks, count, out, ZARC_MAX_SERVICES) == ZARC_CONFLICT);
    tasks[2].id = 3u;
    tasks[3].deadline = tasks[3].period + 1u;
    CHECK(zarc_schedule_analyze(tasks, count, out, ZARC_MAX_SERVICES) == ZARC_INVALID);
    return 0;
}
#endif
