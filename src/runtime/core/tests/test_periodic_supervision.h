/* SPDX-License-Identifier: MIT */
#ifndef ZARC_PERIODIC_SUPERVISION_TEST_H
#define ZARC_PERIODIC_SUPERVISION_TEST_H
#include "zarc/periodic_supervision.h"

static int periodic_supervision_test(void)
{
    struct zarc_periodic a = {0};
    uint32_t start = UINT32_MAX - 5u;
    CHECK(zarc_periodic_init(&a, 1, start, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&a, 1, start + 9u) == ZARC_CONFLICT);
    CHECK(zarc_periodic_begin(&a, 2, start + 10u) == ZARC_UNAVAILABLE);
    CHECK(zarc_periodic_begin(&a, 1, start + 12u) == ZARC_OK);
    CHECK(zarc_periodic_begin(&a, 1, start + 12u) == ZARC_CONFLICT);
    CHECK(zarc_periodic_complete(&a, 1, start + 15u, true) == ZARC_OK);
    CHECK(a.completed == 1 && a.due == 20 && a.elapsed == 15);
    CHECK(zarc_periodic_begin(&a, 1, start + 19u) == ZARC_CONFLICT);
    CHECK(zarc_periodic_poll(&a, start + 22u) == ZARC_OK);
    CHECK(zarc_periodic_poll(&a, start + 23u) == ZARC_UNAVAILABLE);
    CHECK(a.liveness_fault && !a.deadline_fault && !a.logical_fault);
    CHECK(zarc_periodic_poll(&a, start + 26u) == ZARC_UNAVAILABLE);
    CHECK(a.deadline_fault && a.completed == 1);
    CHECK(zarc_periodic_init(&a, 1, 0, 10, 2, 5) == ZARC_CONFLICT);
    CHECK(zarc_periodic_init(&a, 2, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&a, 2, 10) == ZARC_OK);
    CHECK(zarc_periodic_poll(&a, 16) == ZARC_UNAVAILABLE);
    CHECK(!a.liveness_fault && a.deadline_fault);
    CHECK(zarc_periodic_complete(&a, 2, 16, true) == ZARC_UNAVAILABLE);
    CHECK(a.completed == 0);
    CHECK(zarc_periodic_init(&a, 3, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&a, 3, 10) == ZARC_OK);
    CHECK(zarc_periodic_complete(&a, 3, 11, false) == ZARC_UNAVAILABLE);
    CHECK(a.logical_fault && !a.deadline_fault && a.completed == 0);
    CHECK(zarc_periodic_init(&a, 4, 100, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_poll(&a, 99) == ZARC_UNAVAILABLE && a.clock_fault);
    return 0;
}
#endif
