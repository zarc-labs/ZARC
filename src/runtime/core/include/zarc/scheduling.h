/* SPDX-License-Identifier: MIT */
#ifndef ZARC_SCHEDULING_H
#define ZARC_SCHEDULING_H
#include "zarc/core.h"

/* Candidate analysis for one preemptive fixed-priority core, distinct
 * priorities (smaller number is higher), constrained deadlines, bounded
 * blocking, zero release jitter. ISR and scheduler overhead must be included
 * in supplied execution or interference bounds. No measured WCET implied.
 * One time unit is shared by period, deadline, execution, blocking, response
 * and every measured sample. The unit is the caller's selected trusted
 * scheduler tick; this module never converts or assumes a duration. */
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
 * trusted measurement boundary. Observed maxima are not WCET guarantees.
 * The deadline and execution budget that the samples were judged against are
 * retained here, so evidence never has to be re-read against whatever budget
 * the task happens to declare later. A budget change inside one epoch is a
 * new configuration and is refused rather than mixed into these counters. */
struct zarc_schedule_evidence {
    uint32_t id,epoch,samples,maximum_response,maximum_execution;
    uint32_t deadline_misses,execution_overruns;
    uint32_t deadline,execution_budget;
};
static inline enum zarc_result zarc_schedule_observe(
    const struct zarc_schedule_task *task,struct zarc_schedule_evidence *e,
    uint32_t epoch,uint32_t response,uint32_t execution)
{
    /* The same complete task constraints as zarc_schedule_analyze, plus the
     * sample ordering that only observation can see. */
    if (!task || !e || !epoch || !task->id || !task->period || !task->deadline ||
        task->deadline>task->period || !task->execution ||
        task->execution>task->deadline || execution>response) return ZARC_INVALID;
    if (e->id && e->id!=task->id) return ZARC_CONFLICT;
    if (e->epoch && e->epoch!=epoch) return ZARC_UNKNOWN;
    /* Timing budgets are part of the measured configuration. Evidence taken
     * under one budget cannot be extended under another within an epoch. */
    if (e->samples && (e->deadline!=task->deadline ||
        e->execution_budget!=task->execution)) return ZARC_CONFLICT;
    if (e->samples==UINT32_MAX) return ZARC_FULL;
    e->id=task->id; e->epoch=epoch;
    e->deadline=task->deadline; e->execution_budget=task->execution;
    ++e->samples;
    if (response>e->maximum_response) e->maximum_response=response;
    if (execution>e->maximum_execution) e->maximum_execution=execution;
    const bool missed=response>task->deadline;
    const bool overrun=execution>task->execution;
    if (missed) ++e->deadline_misses;
    if (overrun) ++e->execution_overruns;
    /* The counters are the cumulative epoch evidence and clear only when the
     * caller installs a fresh zero-initialized record for a new epoch. The
     * return value describes this sample alone, so one recorded miss cannot
     * latch every later result. */
    return (missed || overrun)?ZARC_UNAVAILABLE:ZARC_OK;
}
#endif
