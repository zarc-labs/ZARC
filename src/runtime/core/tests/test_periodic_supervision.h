/* SPDX-License-Identifier: MIT */
#ifndef ZARC_PERIODIC_SUPERVISION_TEST_H
#define ZARC_PERIODIC_SUPERVISION_TEST_H
#include "zarc/periodic_supervision.h"

static int periodic_supervision_test(void)
{
    struct zarc_periodic a = {0}, b = {0};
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
    CHECK(zarc_periodic_init(&a, 5, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_init(&b, 1, 0, 10, 2, 5) == ZARC_OK);
    struct zarc_periodic *required[] = {&a, &b};
    struct zarc_periodic *duplicate[] = {&a, &a};
    CHECK(zarc_periodic_watchdog(duplicate, 2, 0) == ZARC_INVALID);
    CHECK(zarc_periodic_watchdog(required, 2, 0) == ZARC_UNAVAILABLE);
    CHECK(zarc_periodic_begin(&a, 5, 10) == ZARC_OK);
    CHECK(zarc_periodic_complete(&a, 5, 11, true) == ZARC_OK);
    CHECK(zarc_periodic_watchdog(required, 2, 11) == ZARC_UNAVAILABLE && a.fed == 0);
    CHECK(zarc_periodic_begin(&b, 1, 12) == ZARC_OK);
    CHECK(zarc_periodic_complete(&b, 1, 15, true) == ZARC_OK);
    CHECK(zarc_periodic_watchdog(required, 2, 15) == ZARC_OK);
    CHECK(a.fed == 1 && b.fed == 1);
    CHECK(zarc_periodic_watchdog(required, 2, 15) == ZARC_UNAVAILABLE);
    CHECK(zarc_periodic_watchdog(required, 2, 23) == ZARC_UNAVAILABLE);
    CHECK(a.liveness_fault && b.liveness_fault);
    CHECK(zarc_periodic_init(&a, 6, 0, 10, 5, 5) == ZARC_INVALID);
    CHECK(zarc_periodic_init(&a, 6, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_poll(&a, UINT32_C(0x80000000)) == ZARC_UNAVAILABLE);
    CHECK(a.clock_fault);
    CHECK(zarc_periodic_init(&a, 7, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&a, 7, 10) == ZARC_OK);
    a.completed = UINT32_MAX;
    CHECK(zarc_periodic_complete(&a, 7, 11, true) == ZARC_UNAVAILABLE);
    CHECK(a.counter_fault && a.completed == UINT32_MAX);
    return 0;
}
struct periodic_reaction_fixture { unsigned calls; uint32_t epoch; uint32_t faults; };
static void periodic_reaction(void *p, uint32_t epoch, uint32_t faults)
{
    struct periodic_reaction_fixture *f = p;
    ++f->calls; f->epoch = epoch; f->faults = faults;
}
static int independent_supervision_test(void)
{
    struct zarc_periodic m = {0};
    struct zarc_periodic_supervisor s = {0};
    struct periodic_reaction_fixture f = {0};
    CHECK(zarc_periodic_init(&m, 1, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_supervise(&s, &m, 12, periodic_reaction, &f) == ZARC_OK);
    CHECK(zarc_periodic_supervise(&s, &m, 13, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 1 && f.epoch == 1 && f.faults == ZARC_PERIODIC_LIVENESS);
    CHECK(zarc_periodic_supervise(&s, &m, 16, periodic_reaction, &f) == ZARC_UNAVAILABLE && f.calls == 1);
    CHECK(zarc_periodic_init(&m, 2, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&m, 2, 10) == ZARC_OK);
    CHECK(zarc_periodic_supervise(&s, &m, 16, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 2 && f.epoch == 2 && f.faults == ZARC_PERIODIC_DEADLINE);
    CHECK(zarc_periodic_init(&m, 3, 100, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_supervise(&s, &m, 99, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 3 && f.epoch == 3 && f.faults == ZARC_PERIODIC_CLOCK);
    CHECK(zarc_periodic_init(&m, 4, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&m, 4, 10) == ZARC_OK);
    CHECK(zarc_periodic_complete(&m, 4, 11, false) == ZARC_UNAVAILABLE);
    CHECK(zarc_periodic_supervise(&s, &m, 11, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 4 && f.faults == ZARC_PERIODIC_LOGICAL);
    CHECK(zarc_periodic_init(&m, 5, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&m, 5, 10) == ZARC_OK);
    m.completed = UINT32_MAX;
    CHECK(zarc_periodic_complete(&m, 5, 11, true) == ZARC_UNAVAILABLE);
    CHECK(zarc_periodic_supervise(&s, &m, 11, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 5 && f.faults == ZARC_PERIODIC_COUNTER);
    return 0;
}
#endif
