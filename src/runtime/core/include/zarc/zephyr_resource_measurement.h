/* SPDX-License-Identifier: MIT */
#ifndef ZARC_ZEPHYR_RESOURCE_MEASUREMENT_H
#define ZARC_ZEPHYR_RESOURCE_MEASUREMENT_H
#include <zephyr/kernel.h>
#include "zarc/core.h"

/* Stable, owner-admitted live thread/slab objects only. Stack scanning
 * is not a critical-path operation. The caller supplies full reservations
 * from the map separately; usable stack excludes some reserved bytes. */
struct zarc_stack_measurement {
    uint64_t tick;
    size_t usable,unused,used_peak;
};
static inline enum zarc_result zarc_measure_stack(k_tid_t thread,struct zarc_stack_measurement *out)
{
    if (!thread || !out || k_is_in_isr()) return ZARC_INVALID;
#if defined(CONFIG_THREAD_STACK_INFO) && defined(CONFIG_INIT_STACKS)
    size_t unused=0;
    if (k_thread_stack_space_get(thread,&unused) || unused>thread->stack_info.size)
        return ZARC_UNAVAILABLE;
    *out=(struct zarc_stack_measurement){(uint64_t)k_uptime_ticks(),
        thread->stack_info.size,unused,thread->stack_info.size-unused};
    return ZARC_OK;
#else
    return ZARC_UNAVAILABLE;
#endif
}
/* Separate native reads; require a quiescent slab for a coherent snapshot.
 * On a live slab the fields are sequential observations, not atomic. */
struct zarc_slab_measurement {
    uint64_t tick;
    uint32_t used,peak,capacity;
};
static inline enum zarc_result zarc_measure_slab(struct k_mem_slab *slab,struct zarc_slab_measurement *out)
{
    if (!slab || !out || k_is_in_isr()) return ZARC_INVALID;
#ifdef CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION
    uint32_t used=k_mem_slab_num_used_get(slab);
    uint32_t peak=k_mem_slab_max_used_get(slab);
    uint32_t capacity=slab->info.num_blocks;
    if (used>peak || peak>capacity) return ZARC_UNAVAILABLE;
    *out=(struct zarc_slab_measurement){(uint64_t)k_uptime_ticks(),used,peak,capacity};
    return ZARC_OK;
#else
    return ZARC_UNAVAILABLE;
#endif
}
/* Native per-thread accumulated execution cycles, not CPU utilization.
 * Derive utilization using an approved interval and clock conversion. */
struct zarc_cpu_measurement { uint64_t tick,execution_cycles; };
static inline enum zarc_result zarc_measure_thread_cpu(k_tid_t thread,struct zarc_cpu_measurement *out)
{
    if (!thread || !out || k_is_in_isr()) return ZARC_INVALID;
#ifdef CONFIG_THREAD_RUNTIME_STATS
    k_thread_runtime_stats_t stats;
    if (k_thread_runtime_stats_get(thread,&stats)) return ZARC_UNAVAILABLE;
    *out=(struct zarc_cpu_measurement){(uint64_t)k_uptime_ticks(),stats.execution_cycles};
    return ZARC_OK;
#else
    return ZARC_UNAVAILABLE;
#endif
}
#endif
