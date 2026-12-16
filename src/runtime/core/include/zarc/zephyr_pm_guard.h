/* SPDX-License-Identifier: Apache-2.0 */
/* ZARC-SURFACE: candidate (ZARC-RT-021)
 * No translation unit includes this header and it is not in the installed
 * native SDK set. Held runtime-PM guard awaiting device integration,
 * transition and timing evidence; obligations are recorded in
 * docs/design/engineering-services/candidate-implementation-links.json. */
#ifndef ZARC_ZEPHYR_PM_GUARD_H
#define ZARC_ZEPHYR_PM_GUARD_H
#include <zephyr/kernel.h>
#include <zephyr/pm/device.h>
#include <zephyr/pm/device_runtime.h>
#include "zarc/core.h"

/* Exclusive designated thread, previously admitted native runtime-PM
 * device. The device and policy must remain live. No system suspend,
 * clock retuning or implicit fallback. A driver may block beyond its
 * declared allocation: observed lateness is not forced preemption. */
struct zarc_pm_guard {
    const struct device *device;
    k_tid_t owner;
    uint64_t max_wake_ticks,max_put_ticks,last_tick,max_wake,max_put;
    uint32_t references,limit;
    bool bound,fault,ownership_uncertain;
};
static inline enum zarc_result zarc_pm_guard_bind(struct zarc_pm_guard *g,
    const struct device *device,uint32_t reference_limit,
    uint64_t max_wake_ticks,uint64_t max_put_ticks,bool admitted)
{
    if (!g || !device || !reference_limit || !max_wake_ticks || !max_put_ticks ||
        k_is_in_isr()) return ZARC_INVALID;
    if (!admitted) return ZARC_DENIED;
    if (g->bound) return ZARC_CONFLICT;
    if (!device_is_ready(device) || !pm_device_runtime_is_enabled(device))
        return ZARC_UNAVAILABLE;
    g->device=device; g->owner=k_current_get(); g->limit=reference_limit;
    g->max_wake_ticks=max_wake_ticks; g->max_put_ticks=max_put_ticks;
    g->last_tick=(uint64_t)k_uptime_ticks(); g->bound=true; return ZARC_OK;
}
static inline bool zarc_pm_owner(const struct zarc_pm_guard *g)
{
    return g && g->bound && !k_is_in_isr() && g->owner==k_current_get();
}
static inline bool zarc_pm_observed(struct zarc_pm_guard *g,uint64_t begin,
    uint64_t end,uint64_t limit,uint64_t *maximum)
{
    if (begin<g->last_tick || end<begin) { g->fault=true; return false; }
    g->last_tick=end;
    uint64_t elapsed=end-begin;
    if (elapsed>*maximum) *maximum=elapsed;
    if (elapsed>limit) g->fault=true;
    return !g->fault;
}
static inline enum zarc_result zarc_pm_guard_get(struct zarc_pm_guard *g)
{
    if (!zarc_pm_owner(g)) return ZARC_DENIED;
    if (g->fault || g->ownership_uncertain) return ZARC_UNAVAILABLE;
    if (g->references==g->limit) return ZARC_FULL;
    const uint64_t begin=(uint64_t)k_uptime_ticks();
    if (begin<g->last_tick) { g->fault=true; return ZARC_UNAVAILABLE; }
    const int status=pm_device_runtime_get(g->device);
    const uint64_t end=(uint64_t)k_uptime_ticks();
    if (!status) ++g->references; else g->fault=true;
    (void)zarc_pm_observed(g,begin,end,g->max_wake_ticks,&g->max_wake);
    /* If get succeeded but was late, the reference is still owned and
     * must be put by the designated cleanup owner. */
    return status?ZARC_UNAVAILABLE:g->fault?ZARC_EXPIRED:ZARC_OK;
}
static inline enum zarc_result zarc_pm_guard_put(struct zarc_pm_guard *g)
{
    if (!zarc_pm_owner(g)) return ZARC_DENIED;
    if (g->ownership_uncertain) return ZARC_UNKNOWN;
    if (!g->references) return ZARC_CONFLICT;
    const uint64_t begin=(uint64_t)k_uptime_ticks();
    const int status=pm_device_runtime_put(g->device);
    const uint64_t end=(uint64_t)k_uptime_ticks();
    if (!status) --g->references;
    else { g->ownership_uncertain=true; g->fault=true; }
    (void)zarc_pm_observed(g,begin,end,g->max_put_ticks,&g->max_put);
    return status?ZARC_UNKNOWN:g->fault?ZARC_EXPIRED:ZARC_OK;
}
/* The platform owns actual clock/frequency transitions. Before resuming
 * critical execution, observe the selected clock and peripheral state
 * against the independently admitted transition allocation. */
static inline enum zarc_result zarc_pm_guard_reconcile(struct zarc_pm_guard *g,
    uint64_t before,uint64_t after,uint64_t limit,bool time_quality,bool device_available)
{
    if (!zarc_pm_owner(g) || !limit) return ZARC_DENIED;
    uint64_t unused=0;
    if (!time_quality || (g->references && !device_available)) g->fault=true;
    return zarc_pm_observed(g,before,after,limit,&unused)?ZARC_OK:ZARC_UNAVAILABLE;
}
#endif
