/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_SCHEDULING_H
#define ZARC_SCHEDULING_H
#include "zarc/core.h"

/* Candidate analysis for one preemptive fixed-priority core, distinct
 * priorities (smaller number is higher), constrained deadlines, bounded
 * blocking, zero release jitter. ISR and scheduler overhead must be included
 * in supplied execution or interference bounds. All timing fields use one
 * common allocated unit, including the observed response/execution samples.
 * No measured WCET implied. */
struct zarc_schedule_task {
    uint32_t id,priority,period,deadline,execution,blocking;
};
struct zarc_schedule_bound {
    uint32_t id,response;
};
#define ZARC_SCHEDULE_MAX_ITERATIONS 128u
/* out must hold out_capacity entries and out_capacity must cover count;
 * anything smaller is refused before a single element is written. Results are
 * published only after every task converges, so a refusal leaves out alone. */
static inline enum zarc_result zarc_schedule_analyze(
    const struct zarc_schedule_task *tasks,size_t count,
    struct zarc_schedule_bound *out,size_t out_capacity)
{
    if (!tasks || !out || !count || count>ZARC_MAX_SERVICES ||
        out_capacity<count) return ZARC_INVALID;
    struct zarc_schedule_bound bounds[ZARC_MAX_SERVICES];
    for (size_t i=0;i<count;++i) {
        const struct zarc_schedule_task *t=&tasks[i];
        if (!t->id || !t->period || !t->deadline ||
            t->deadline>t->period || !t->execution || t->execution>t->deadline)
            return ZARC_INVALID;
        for (size_t j=0;j<i;++j)
            if (tasks[j].id==t->id || tasks[j].priority==t->priority) return ZARC_CONFLICT;
    }
    for (size_t i=0;i<count;++i) {
        const struct zarc_schedule_task *t=&tasks[i];
        uint64_t base=(uint64_t)t->execution+t->blocking;
        if (base>t->deadline) return ZARC_UNAVAILABLE;
        uint64_t previous=base;
        bool converged=false;
        for (unsigned iteration=0;iteration<ZARC_SCHEDULE_MAX_ITERATIONS;++iteration) {
            uint64_t next=base;
            for (size_t j=0;j<count;++j) {
                const struct zarc_schedule_task *h=&tasks[j];
                if (h->priority>=t->priority) continue;
                uint64_t jobs=(previous+h->period-1u)/h->period;
                uint64_t interference=jobs*h->execution;
                if (interference>t->deadline-next) return ZARC_UNAVAILABLE;
                next+=interference;
            }
            if (next==previous) {
                bounds[i].id=t->id; bounds[i].response=(uint32_t)next;
                converged=true; break;
            }
            previous=next;
        }
        if (!converged) return ZARC_UNKNOWN;
    }
    for (size_t i=0;i<count;++i) out[i]=bounds[i];
    return ZARC_OK;
}

/* Evidence is scoped to an individual function and restart epoch.
 * Elapsed and execution samples must come from the selected scheduler's
 * trusted measurement boundary. Observed maxima are not WCET guarantees. */
struct zarc_schedule_evidence {
    uint32_t id,epoch,samples,maximum_response,maximum_execution;
    uint32_t deadline_misses,execution_overruns;
    uint32_t priority,period,deadline,execution_budget,blocking;
};
static inline enum zarc_result zarc_schedule_observe(
    const struct zarc_schedule_task *task,struct zarc_schedule_evidence *e,
    uint32_t epoch,uint32_t response,uint32_t execution)
{
    if (!task || !e || !epoch || !task->id || !task->deadline ||
        !task->period || task->deadline>task->period || !task->execution ||
        task->execution>task->deadline || execution>response) return ZARC_INVALID;
    if (e->id && e->id!=task->id) return ZARC_CONFLICT;
    if (e->epoch && e->epoch!=epoch) return ZARC_UNKNOWN;
    if (e->samples && (e->priority!=task->priority || e->period!=task->period ||
        e->deadline!=task->deadline || e->execution_budget!=task->execution ||
        e->blocking!=task->blocking)) return ZARC_CONFLICT;
    if (e->samples==UINT32_MAX) return ZARC_FULL;
    e->priority=task->priority; e->period=task->period; e->deadline=task->deadline;
    e->execution_budget=task->execution; e->blocking=task->blocking;
    e->id=task->id; e->epoch=epoch; ++e->samples;
    if (response>e->maximum_response) e->maximum_response=response;
    if (execution>e->maximum_execution) e->maximum_execution=execution;
    const bool missed=response>task->deadline;
    const bool overrun=execution>task->execution;
    /* The cumulative fault counters saturate at the record width instead of
     * wrapping, matching the estate convention for evidence counters
     * (zarc_campaign_loss, zarc_host_outbox). samples bounds a record built
     * through this API, but a caller may seed a record, and a wrapped miss
     * count would read as a clean epoch. */
    if (missed && e->deadline_misses!=UINT32_MAX) ++e->deadline_misses;
    if (overrun && e->execution_overruns!=UINT32_MAX) ++e->execution_overruns;
    /* The counters are the cumulative epoch evidence and clear only when the
     * caller installs a fresh zero-initialized record for a new epoch. The
     * return value describes this sample alone, so one recorded miss cannot
     * latch every later result. */
    return (missed || overrun)?ZARC_UNAVAILABLE:ZARC_OK;
}
#endif
