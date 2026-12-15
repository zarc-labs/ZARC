/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_RESOURCE_MEASUREMENT_H
#define ZARC_ZEPHYR_RESOURCE_MEASUREMENT_H
#include <zephyr/kernel.h>
#include "zarc/core.h"
#include "zarc/rt_memory_map.h"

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
/* RT-012: native high-water adapters for distinct map reservations.
 * Use exact linker region IDs and full reservations supplied by owner.
 * The native usable stack may exclude guard/metadata; count full
 * reservation in map, not the measured high-water value. */
static inline enum zarc_result zarc_measure_stack_region(k_tid_t thread,
    uint32_t region,uint64_t reserved,uint64_t evidence,
    struct zarc_rt_memory_watermark *out)
{
    if (!region || !reserved || !evidence || !out) return ZARC_INVALID;
    struct zarc_stack_measurement m;
    enum zarc_result r=zarc_measure_stack(thread,&m);
    if (r!=ZARC_OK) return r;
    if (m.usable>reserved) return ZARC_UNAVAILABLE;
    *out=(struct zarc_rt_memory_watermark){region,reserved,
        reserved-m.usable+m.used_peak,evidence};
    return ZARC_OK;
}
static inline enum zarc_result zarc_measure_slab_region(struct k_mem_slab *slab,
    uint32_t region,uint64_t reserved,uint64_t evidence,
    struct zarc_rt_memory_watermark *out)
{
    if (!region || !reserved || !evidence || !out) return ZARC_INVALID;
    struct zarc_slab_measurement m;
    enum zarc_result r=zarc_measure_slab(slab,&m);
    if (r!=ZARC_OK) return r;
    const uint64_t block=slab->info.block_size;
    if (!block || m.capacity>reserved/block) return ZARC_UNAVAILABLE;
    *out=(struct zarc_rt_memory_watermark){region,reserved,
        reserved-m.capacity*block+m.peak*block,evidence};
    return ZARC_OK;
}
#endif
