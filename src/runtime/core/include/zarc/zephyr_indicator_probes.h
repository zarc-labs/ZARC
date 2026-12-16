/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_INDICATOR_PROBES_H
#define ZARC_ZEPHYR_INDICATOR_PROBES_H
#include "zarc/native_indicator_sampler.h"
#include "zarc/zephyr_resource_measurement.h"
#include "zarc/zephyr_health.h"

/* Stable target allocations only. All probes run on the dedicated
 * observation thread, never the timer ISR or control task. */
static inline struct zarc_indicator_value zarc_indicator_unavailable(void)
{
    return (struct zarc_indicator_value){0,(uint64_t)k_uptime_ticks(),ZARC_METRIC_UNAVAILABLE};
}
static inline struct zarc_indicator_value zarc_probe_stack(void *context)
{
    struct zarc_stack_measurement m;
    if (zarc_measure_stack((k_tid_t)context,&m)!=ZARC_OK)
        return zarc_indicator_unavailable();
    return (struct zarc_indicator_value){m.used_peak,m.tick,ZARC_METRIC_VALID};
}
static inline struct zarc_indicator_value zarc_probe_cpu_cycles(void *context)
{
    struct zarc_cpu_measurement m;
    if (zarc_measure_thread_cpu((k_tid_t)context,&m)!=ZARC_OK)
        return zarc_indicator_unavailable();
    return (struct zarc_indicator_value){m.execution_cycles,m.tick,ZARC_METRIC_VALID};
}
static inline struct zarc_indicator_value zarc_probe_slab_peak(void *context)
{
    struct zarc_slab_measurement m;
    if (zarc_measure_slab(context,&m)!=ZARC_OK)
        return zarc_indicator_unavailable();
    return (struct zarc_indicator_value){m.peak,m.tick,ZARC_METRIC_VALID};
}
static inline struct zarc_indicator_value zarc_probe_task_completed(void *context)
{
    struct zarc_periodic m;
    uint64_t observed_tick;
    if (!context || zarc_zephyr_periodic_snapshot_at(context,&m,&observed_tick)!=ZARC_OK)
        return zarc_indicator_unavailable();
    return (struct zarc_indicator_value){m.completed,observed_tick,ZARC_METRIC_VALID};
}
static inline struct zarc_indicator_value zarc_probe_task_faults(void *context)
{
    struct zarc_health_report report;
    struct zarc_health_context source={1,context};
    if (!context || zarc_zephyr_health_report(&source,1,&report)!=ZARC_OK ||
        (report.entries[0].faults&ZARC_HEALTH_UNAVAILABLE))
        return zarc_indicator_unavailable();
    return (struct zarc_indicator_value){report.entries[0].faults,
        report.entries[0].observed_tick,ZARC_METRIC_VALID};
}
static inline enum zarc_result zarc_zephyr_indicator_poll(struct zarc_indicator_sampler *s)
{
    if (k_is_in_isr()) return ZARC_DENIED;
    return zarc_indicator_poll(s,(uint64_t)k_uptime_ticks());
}
#endif
