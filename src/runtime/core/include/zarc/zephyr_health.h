/* SPDX-License-Identifier: Apache-2.0 */
/* ZARC-SURFACE: consumed (ZARC-RT-015, ZARC-RT-034)
 * Included by the zarc.runtime.rt_015.native_health Zephyr ztest application,
 * which exercises both the report and the independent supervisor, and by
 * zarc/zephyr_indicator_probes.h and zarc/zephyr_progress_watchdog.h. Not in
 * the installed native SDK set, so it is a runtime-source surface rather than
 * a delivered SDK header. Compiling that application needs a Zephyr build;
 * allocated target supervision evidence remains open, recorded in
 * docs/design/engineering-services/candidate-implementation-links.json. */
#ifndef ZARC_ZEPHYR_HEALTH_H
#define ZARC_ZEPHYR_HEALTH_H
#include "zarc/zephyr_periodic.h"

/* Runtime health reports separate failure classes. A per-context snapshot
 * is coherent; the aggregate is a bounded sequential observation, not an
 * atomic simultaneous sample of all execution contexts.
 * Enumerator names carry the ZARC_FAULT_ prefix so these bitmask flags can
 * share a translation unit with zarc/service_descriptor.h, whose
 * zarc_service_health reserves ZARC_FAULT_UNAVAILABLE as an ordinal state
 * with a different value (MD-D1-F2). Bit values 1u<<0..1u<<5 are unchanged;
 * only the source identifiers were qualified. */
enum zarc_health_fault {
    ZARC_FAULT_LIVENESS=1u<<0, ZARC_FAULT_DEADLINE=1u<<1,
    ZARC_FAULT_LOGICAL=1u<<2, ZARC_FAULT_CLOCK=1u<<3,
    ZARC_FAULT_COUNTER=1u<<4, ZARC_FAULT_UNAVAILABLE=1u<<5
};
_Static_assert(ZARC_FAULT_LIVENESS==1u<<0 && ZARC_FAULT_DEADLINE==1u<<1 &&
    ZARC_FAULT_LOGICAL==1u<<2 && ZARC_FAULT_CLOCK==1u<<3 &&
    ZARC_FAULT_COUNTER==1u<<4 && ZARC_FAULT_UNAVAILABLE==1u<<5,
    "zarc_health_fault bit values are frozen; rename only, never renumber");
struct zarc_health_context {
    uint32_t id;
    struct zarc_zephyr_periodic *periodic;
};
struct zarc_health_entry {
    uint32_t id,epoch,sampled_tick,completed,faults;
    uint64_t elapsed,due,observed_tick;
    bool active;
};
struct zarc_health_report {
    size_t count;
    bool degraded;
    struct zarc_health_entry entries[ZARC_MAX_SERVICES];
};
static inline enum zarc_result zarc_zephyr_health_report(
    const struct zarc_health_context *contexts,size_t count,
    struct zarc_health_report *out)
{
    if (!contexts || !out || !count || count>ZARC_MAX_SERVICES)
        return ZARC_INVALID;
    for (size_t i=0;i<count;++i) {
        if (!contexts[i].id || !contexts[i].periodic) return ZARC_INVALID;
        for (size_t j=0;j<i;++j)
            if (contexts[i].id==contexts[j].id ||
                contexts[i].periodic==contexts[j].periodic) return ZARC_CONFLICT;
    }
    struct zarc_health_report next={.count=count};
    for (size_t i=0;i<count;++i) {
        struct zarc_periodic m={0};
        uint64_t observed_tick=0;
        enum zarc_result state=zarc_zephyr_periodic_snapshot_at(contexts[i].periodic,&m,&observed_tick);
        struct zarc_health_entry *entry=&next.entries[i];
        entry->id=contexts[i].id; entry->epoch=m.epoch;
        entry->sampled_tick=m.last_tick; entry->completed=m.completed;
        entry->observed_tick=observed_tick;
        entry->elapsed=m.elapsed; entry->due=m.due; entry->active=m.active;
        if (m.liveness_fault) entry->faults|=ZARC_FAULT_LIVENESS;
        if (m.deadline_fault) entry->faults|=ZARC_FAULT_DEADLINE;
        if (m.logical_fault) entry->faults|=ZARC_FAULT_LOGICAL;
        if (m.clock_fault) entry->faults|=ZARC_FAULT_CLOCK;
        if (m.counter_fault) entry->faults|=ZARC_FAULT_COUNTER;
        if (!m.configured || (state!=ZARC_OK && !entry->faults))
            entry->faults|=ZARC_FAULT_UNAVAILABLE;
        next.degraded|=entry->faults!=0;
    }
    *out=next;
    return ZARC_OK;
}
/* RT-034: designated independent response owner. Poll on an admitted
 * independent native execution context even when the worker never runs.
 * Poll gap and detection-to-reaction duration are separate observations;
 * neither proves fault-onset latency or preempts an unbounded callback. */
struct zarc_health_supervisor {
    struct zarc_health_context monitored;
    k_tid_t owner;
    uint64_t max_poll_gap,max_response,last_poll,detected,completed;
    uint32_t epoch,faults;
    bool bound,reacted,response_met,supervisor_late;
    bool (*reaction)(void *,uint32_t,uint32_t);
    void *context;
};
static inline enum zarc_result zarc_health_supervisor_bind(
    struct zarc_health_supervisor *s,const struct zarc_health_context *monitored,
    uint64_t max_poll_gap,uint64_t max_response,
    bool (*reaction)(void *,uint32_t,uint32_t),void *context)
{
    if (!s || !monitored || !monitored->id || !monitored->periodic ||
        !max_poll_gap || !max_response || !reaction || k_is_in_isr()) return ZARC_INVALID;
    if (s->bound) return ZARC_CONFLICT;
    if (!monitored->periodic->owner || monitored->periodic->owner==k_current_get())
        return ZARC_DENIED;
    struct zarc_health_report report;
    if (zarc_zephyr_health_report(monitored,1,&report)!=ZARC_OK ||
        report.degraded || !report.entries[0].epoch) return ZARC_UNAVAILABLE;
    s->monitored=*monitored; s->owner=k_current_get(); s->epoch=report.entries[0].epoch;
    s->max_poll_gap=max_poll_gap; s->max_response=max_response;
    s->reaction=reaction; s->context=context;
    s->last_poll=(uint64_t)k_uptime_ticks(); s->bound=true; return ZARC_OK;
}
static inline enum zarc_result zarc_health_supervisor_poll(struct zarc_health_supervisor *s)
{
    if (!s || !s->bound || k_is_in_isr() || s->owner!=k_current_get()) return ZARC_DENIED;
    struct zarc_health_report report;
    const uint64_t begin=(uint64_t)k_uptime_ticks();
    if (begin<s->last_poll || begin-s->last_poll>s->max_poll_gap) {
        s->supervisor_late=true; s->faults|=ZARC_FAULT_UNAVAILABLE;
    }
    s->last_poll=begin;
    if (zarc_zephyr_health_report(&s->monitored,1,&report)!=ZARC_OK ||
        report.entries[0].epoch!=s->epoch) s->faults|=ZARC_FAULT_UNAVAILABLE;
    else s->faults|=report.entries[0].faults;
    if (!s->faults) return ZARC_OK;
    if (!s->reacted) {
        s->reacted=true; s->detected=begin;
        const bool ok=s->reaction(s->context,s->monitored.id,s->faults);
        s->completed=(uint64_t)k_uptime_ticks();
        s->response_met=ok && s->completed>=s->detected &&
            s->completed-s->detected<=s->max_response;
    }
    return ZARC_UNAVAILABLE;
}
#endif
