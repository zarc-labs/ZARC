/* SPDX-License-Identifier: MIT */
#ifndef ZARC_ZEPHYR_HEALTH_H
#define ZARC_ZEPHYR_HEALTH_H
#include "zarc/zephyr_periodic.h"

/* Runtime health reports separate failure classes. A per-context snapshot
 * is coherent; the aggregate is a bounded sequential observation, not an
 * atomic simultaneous sample of all execution contexts. */
enum zarc_health_fault {
    ZARC_HEALTH_LIVENESS=1u<<0, ZARC_HEALTH_DEADLINE=1u<<1,
    ZARC_HEALTH_LOGICAL=1u<<2, ZARC_HEALTH_CLOCK=1u<<3,
    ZARC_HEALTH_COUNTER=1u<<4, ZARC_HEALTH_UNAVAILABLE=1u<<5
};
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
        if (m.liveness_fault) entry->faults|=ZARC_HEALTH_LIVENESS;
        if (m.deadline_fault) entry->faults|=ZARC_HEALTH_DEADLINE;
        if (m.logical_fault) entry->faults|=ZARC_HEALTH_LOGICAL;
        if (m.clock_fault) entry->faults|=ZARC_HEALTH_CLOCK;
        if (m.counter_fault) entry->faults|=ZARC_HEALTH_COUNTER;
        if (!m.configured || (state!=ZARC_OK && !entry->faults))
            entry->faults|=ZARC_HEALTH_UNAVAILABLE;
        next.degraded|=entry->faults!=0;
    }
    *out=next;
    return ZARC_OK;
}
#endif
