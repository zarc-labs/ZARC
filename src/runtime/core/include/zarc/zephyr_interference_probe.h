/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_INTERFERENCE_PROBE_H
#define ZARC_ZEPHYR_INTERFERENCE_PROBE_H
#include <zephyr/kernel.h>
#include "zarc/rt_allocation.h"

/* Stable storage, designated producer for each source and serialized
 * supervisor snapshots. Actual driver/ISR hooks bracket the allocated
 * interference operation. An uptime tick interval measures elapsed time,
 * not exclusive CPU time. Sub-tick observations need external calibration.
 * Multiple concurrent sources are permitted; nesting within one source
 * requires separate probe instances and an approved aggregation model. */
struct zarc_interference_probe {
    struct k_spinlock lock;
    uint64_t start,last,max_elapsed,samples,budget;
    bool active,fault,bound;
};
struct zarc_interference_probe_report {
    uint64_t max_elapsed,samples,budget;
    bool active,fault;
};
static inline enum zarc_result zarc_interference_probe_bind(
    struct zarc_interference_probe *p,uint64_t budget)
{
    if (!p || !budget || k_is_in_isr()) return ZARC_INVALID;
    if (p->bound) return ZARC_CONFLICT;
    p->budget=budget; p->bound=true; return ZARC_OK;
}
static inline enum zarc_result zarc_interference_probe_begin(struct zarc_interference_probe *p)
{
    if (!p || !p->bound) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    uint64_t now=(uint64_t)k_uptime_ticks();
    if (p->active || p->fault || now<p->last) {
        p->fault=true; k_spin_unlock(&p->lock,key); return ZARC_UNAVAILABLE;
    }
    p->start=now; p->last=now; p->active=true;
    k_spin_unlock(&p->lock,key); return ZARC_OK;
}
static inline enum zarc_result zarc_interference_probe_end(struct zarc_interference_probe *p)
{
    if (!p || !p->bound) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    uint64_t now=(uint64_t)k_uptime_ticks();
    if (!p->active || now<p->start || p->samples==UINT64_MAX) p->fault=true;
    else {
        uint64_t elapsed=now-p->start;
        if (elapsed>p->max_elapsed) p->max_elapsed=elapsed;
        if (elapsed>p->budget) p->fault=true;
        ++p->samples;
    }
    p->active=false; p->last=now;
    const bool fault=p->fault;
    k_spin_unlock(&p->lock,key); return fault?ZARC_UNAVAILABLE:ZARC_OK;
}
static inline enum zarc_result zarc_interference_probe_read(
    struct zarc_interference_probe *p,struct zarc_interference_probe_report *out)
{
    if (!p || !p->bound || !out) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    uint64_t now=(uint64_t)k_uptime_ticks();
    if (now<p->last || (p->active && (now<p->start || now-p->start>p->budget))) p->fault=true;
    *out=(struct zarc_interference_probe_report){p->max_elapsed,p->samples,p->budget,p->active,p->fault};
    const bool fault=p->fault;
    k_spin_unlock(&p->lock,key); return fault?ZARC_UNAVAILABLE:ZARC_OK;
}
#endif
