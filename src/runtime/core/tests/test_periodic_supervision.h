/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_PERIODIC_SUPERVISION_TEST_H
#define ZARC_PERIODIC_SUPERVISION_TEST_H
#include "zarc/periodic_supervision.h"
#include "zarc/scheduling.h"

static int scheduling_analysis_test(void)
{
    struct zarc_schedule_task tasks[]={
        {.id=2,.priority=1,.period=10,.deadline=8,.execution=3,.blocking=1},
        {.id=1,.priority=0,.period=5,.deadline=5,.execution=2,.blocking=0}
    };
    struct zarc_schedule_bound bounds[2]={{99,99},{99,99}};
    CHECK(zarc_schedule_analyze(tasks,2,bounds,2)==ZARC_OK);
    CHECK(bounds[0].id==2 && bounds[0].response==8);
    CHECK(bounds[1].id==1 && bounds[1].response==2);
    tasks[0].deadline=7; bounds[0].response=99;
    CHECK(zarc_schedule_analyze(tasks,2,bounds,2)==ZARC_UNAVAILABLE && bounds[0].response==99);
    tasks[0].deadline=8; tasks[0].priority=0;
    CHECK(zarc_schedule_analyze(tasks,2,bounds,2)==ZARC_CONFLICT);
    tasks[0].priority=1; tasks[0].deadline=11;
    CHECK(zarc_schedule_analyze(tasks,2,bounds,2)==ZARC_INVALID);
    tasks[0].deadline=8; tasks[0].blocking=UINT32_MAX;
    CHECK(zarc_schedule_analyze(tasks,2,bounds,2)==ZARC_UNAVAILABLE);
    tasks[0].blocking=1;
    struct zarc_schedule_task unbounded[]={
        {.id=1,.priority=0,.period=1,.deadline=1,.execution=1},
        {.id=2,.priority=1,.period=UINT32_MAX,.deadline=UINT32_MAX,.execution=1}
    };
    CHECK(zarc_schedule_analyze(unbounded,2,bounds,2)==ZARC_UNKNOWN);
    /* A caller array shorter than count is refused before any element moves. */
    bounds[0].response=77; bounds[1].response=78;
    CHECK(zarc_schedule_analyze(tasks,2,bounds,1)==ZARC_INVALID);
    CHECK(bounds[0].response==77 && bounds[1].response==78);
    CHECK(zarc_schedule_analyze(tasks,2,bounds,2)==ZARC_OK);
    CHECK(bounds[0].id==2 && bounds[0].response==8);
    struct zarc_schedule_evidence a={0},b={0};
    CHECK(zarc_schedule_observe(&tasks[0],&a,1,8,3)==ZARC_OK);
    CHECK(a.samples==1 && a.maximum_response==8 && a.maximum_execution==3);
    CHECK(zarc_schedule_observe(&tasks[0],&a,1,9,4)==ZARC_UNAVAILABLE);
    CHECK(a.deadline_misses==1 && a.execution_overruns==1 && a.samples==2);
    /* The recorded miss stays in the counters without latching later results. */
    CHECK(zarc_schedule_observe(&tasks[0],&a,1,2,1)==ZARC_OK);
    CHECK(a.deadline_misses==1 && a.execution_overruns==1 && a.samples==3);
    CHECK(zarc_schedule_observe(&tasks[1],&a,1,2,2)==ZARC_CONFLICT);
    CHECK(zarc_schedule_observe(&tasks[0],&a,2,2,1)==ZARC_UNKNOWN && a.samples==3);
    CHECK(zarc_schedule_observe(&tasks[1],&b,1,2,2)==ZARC_OK);
    CHECK(b.samples==1 && !b.deadline_misses && !b.execution_overruns);
    CHECK(a.priority==1 && a.period==10 && a.deadline==8 &&
          a.execution_budget==3 && a.blocking==1);
    struct zarc_schedule_task changed=tasks[0];
    changed.deadline=9;
    CHECK(zarc_schedule_observe(&changed,&a,1,2,1)==ZARC_CONFLICT && a.samples==3);
    changed.period=0;
    CHECK(zarc_schedule_observe(&changed,&a,1,2,1)==ZARC_INVALID && a.samples==3);
    changed=tasks[0]; changed.execution=9;
    CHECK(zarc_schedule_observe(&changed,&a,1,2,1)==ZARC_INVALID && a.samples==3);
    CHECK(zarc_schedule_observe(&tasks[1],&b,1,1,2)==ZARC_INVALID && b.samples==1);
    /* MD-D1 scheduling observation: the cumulative fault counters saturate at
     * the record width, so a record seeded near the width cannot wrap into an
     * apparently clean epoch. */
    struct zarc_schedule_evidence saturated=a;
    saturated.deadline_misses=UINT32_MAX;
    saturated.execution_overruns=UINT32_MAX;
    CHECK(zarc_schedule_observe(&tasks[0],&saturated,1,9,4)==ZARC_UNAVAILABLE);
    CHECK(saturated.deadline_misses==UINT32_MAX &&
          saturated.execution_overruns==UINT32_MAX);
    CHECK(saturated.samples==a.samples+1u);
    /* One step below the width still accumulates. */
    saturated.deadline_misses=UINT32_MAX-1u;
    saturated.execution_overruns=UINT32_MAX-1u;
    CHECK(zarc_schedule_observe(&tasks[0],&saturated,1,9,4)==ZARC_UNAVAILABLE);
    CHECK(saturated.deadline_misses==UINT32_MAX &&
          saturated.execution_overruns==UINT32_MAX);
    return 0;
}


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
    CHECK(zarc_periodic_supervise(&s, &m, 16, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 2 && f.epoch == 1 &&
          f.faults == (ZARC_PERIODIC_LIVENESS | ZARC_PERIODIC_DEADLINE));
    CHECK(zarc_periodic_supervise(&s, &m, 16, periodic_reaction, &f) == ZARC_UNAVAILABLE && f.calls == 2);
    CHECK(zarc_periodic_init(&m, 2, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&m, 2, 10) == ZARC_OK);
    CHECK(zarc_periodic_supervise(&s, &m, 16, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 3 && f.epoch == 2 && f.faults == ZARC_PERIODIC_DEADLINE);
    CHECK(zarc_periodic_init(&m, 3, 100, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_supervise(&s, &m, 99, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 4 && f.epoch == 3 && f.faults == ZARC_PERIODIC_CLOCK);
    CHECK(zarc_periodic_init(&m, 4, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&m, 4, 10) == ZARC_OK);
    CHECK(zarc_periodic_complete(&m, 4, 11, false) == ZARC_UNAVAILABLE);
    CHECK(zarc_periodic_supervise(&s, &m, 11, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 5 && f.faults == ZARC_PERIODIC_LOGICAL);
    CHECK(zarc_periodic_init(&m, 5, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&m, 5, 10) == ZARC_OK);
    m.completed = UINT32_MAX;
    CHECK(zarc_periodic_complete(&m, 5, 11, true) == ZARC_UNAVAILABLE);
    CHECK(zarc_periodic_supervise(&s, &m, 11, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 6 && f.faults == ZARC_PERIODIC_COUNTER);
    CHECK(zarc_periodic_init(&m, 6, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_begin(&m, 6, 10) == ZARC_OK);
    CHECK(zarc_periodic_supervise(&s, &m, 16, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 7 && f.epoch == 6 && f.faults == ZARC_PERIODIC_DEADLINE);
    CHECK(zarc_periodic_complete(&m, 6, 16, false) == ZARC_UNAVAILABLE);
    CHECK(zarc_periodic_supervise(&s, &m, 16, periodic_reaction, &f) == ZARC_UNAVAILABLE);
    CHECK(f.calls == 8 && f.epoch == 6 &&
          f.faults == (ZARC_PERIODIC_DEADLINE | ZARC_PERIODIC_LOGICAL));
    struct zarc_periodic other = {0};
    CHECK(zarc_periodic_init(&other, 1, 0, 10, 2, 5) == ZARC_OK);
    CHECK(zarc_periodic_supervise(&s, &other, 16, periodic_reaction, &f) == ZARC_CONFLICT);
    CHECK(f.calls == 8 && other.elapsed == 0 && other.last_tick == 0);
    CHECK(scheduling_analysis_test()==0);
    return 0;
}
#endif
