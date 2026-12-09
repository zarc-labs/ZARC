/* SPDX-License-Identifier: MIT */
#ifndef ZARC_RT_ALLOCATION_H
#define ZARC_RT_ALLOCATION_H
#include "zarc/core.h"

#define ZARC_RT_CONTEXT_LIMIT 32u
enum zarc_rt_kind { ZARC_RT_THREAD, ZARC_RT_WORKQUEUE, ZARC_RT_ISR, ZARC_RT_CALLBACK, ZARC_RT_VENDOR };
struct zarc_rt_context {
    uint32_t id,owner,trigger,core,priority,kind;
    uint64_t period_ticks,deadline_ticks,cpu_ticks,blocking_ticks,stack_bytes;
    uint32_t reaction;
    bool critical,independent_supervision,blocking_not_applicable,stack_not_applicable;
};
/* Exact resolved build context identity is supplied by the approved
 * native inventory adapter, not derived from thread names or addresses.
 * Observations must include non-thread contexts from build/IRQ inventory.
 * Missing, unexpected, duplicate and changed contexts all fail admission. */
struct zarc_rt_observed {
    uint32_t id,core,priority,kind;
    uint64_t stack_bytes;
};
static inline enum zarc_result zarc_rt_reconcile(const struct zarc_rt_context *allocated,
    size_t count,const struct zarc_rt_observed *observed,size_t observed_count)
{
    if (!allocated || !observed || !count || count>ZARC_RT_CONTEXT_LIMIT ||
        observed_count>ZARC_RT_CONTEXT_LIMIT) return ZARC_INVALID;
    if (count!=observed_count) return ZARC_UNAVAILABLE;
    uint32_t seen=0;
    for (size_t i=0;i<count;++i) {
        const struct zarc_rt_context *a=&allocated[i];
        if (!a->id || !a->owner || !a->trigger || a->kind>ZARC_RT_VENDOR ||
            !a->deadline_ticks || !a->cpu_ticks || a->cpu_ticks>a->deadline_ticks ||
            (a->period_ticks && a->deadline_ticks>a->period_ticks) ||
            (!a->blocking_ticks && !a->blocking_not_applicable) ||
            (!a->stack_bytes && !a->stack_not_applicable) ||
            (a->critical && !a->reaction) ||
            (a->kind==ZARC_RT_ISR && a->blocking_ticks)) return ZARC_INVALID;
        for (size_t j=0;j<i;++j) if (allocated[j].id==a->id) return ZARC_CONFLICT;
        size_t j=0;
        while (j<observed_count && observed[j].id!=a->id) ++j;
        if (j==observed_count) return ZARC_UNAVAILABLE;
        const uint32_t bit=UINT32_C(1)<<j;
        if (seen&bit) return ZARC_CONFLICT;
        seen|=bit;
        const struct zarc_rt_observed *o=&observed[j];
        if (o->kind!=a->kind || o->core!=a->core || o->priority!=a->priority ||
            (!a->stack_not_applicable && (!o->stack_bytes || o->stack_bytes>a->stack_bytes)))
            return ZARC_UNAVAILABLE;
    }
    return ZARC_OK;
}

/* RT-009: each allocated interference source requires independently
 * retained analysis and observed bound. Separate simulation evidence from
 * physical observations; these maxima are not WCET proofs. */
enum zarc_interference_source { ZARC_IF_IRQ,ZARC_IF_DMA,ZARC_IF_CACHE,ZARC_IF_BUS,
    ZARC_IF_FLASH,ZARC_IF_MEMORY,ZARC_IF_CLOCK,ZARC_IF_FREQUENCY,ZARC_IF_COUNT };
#define ZARC_IF_MASK ((UINT32_C(1)<<ZARC_IF_COUNT)-1u)
struct zarc_interference_budget {
    uint64_t bound_ticks,analysis_evidence;
};
struct zarc_interference_campaign {
    uint32_t configuration,mode,required,observed,failed,physical;
    struct zarc_interference_budget budget[ZARC_IF_COUNT];
    uint64_t maxima[ZARC_IF_COUNT],evidence[ZARC_IF_COUNT];
    bool bound;
};
static inline enum zarc_result zarc_interference_init(struct zarc_interference_campaign *c,
    uint32_t configuration,uint32_t mode,uint32_t required,
    const struct zarc_interference_budget budgets[ZARC_IF_COUNT],bool approved)
{
    if (!c || !configuration || !mode || !required || (required&~ZARC_IF_MASK) ||
        !budgets) return ZARC_INVALID;
    if (!approved) return ZARC_DENIED;
    if (c->bound) return ZARC_CONFLICT;
    for (unsigned i=0;i<ZARC_IF_COUNT;++i)
        if ((required&(UINT32_C(1)<<i)) && !budgets[i].analysis_evidence) return ZARC_INVALID;
    c->configuration=configuration; c->mode=mode; c->required=required;
    for (unsigned i=0;i<ZARC_IF_COUNT;++i) c->budget[i]=budgets[i];
    c->bound=true; return ZARC_OK;
}
static inline enum zarc_result zarc_interference_observe(struct zarc_interference_campaign *c,
    uint32_t configuration,uint32_t mode,enum zarc_interference_source source,
    uint64_t maximum_ticks,uint64_t uncertainty_ticks,uint64_t evidence,bool physical)
{
    if (!c || !c->bound || (unsigned)source>=ZARC_IF_COUNT || !evidence ||
        maximum_ticks>UINT64_MAX-uncertainty_ticks) return ZARC_INVALID;
    uint32_t bit=UINT32_C(1)<<source;
    if (configuration!=c->configuration || mode!=c->mode || !(c->required&bit))
        return ZARC_DENIED;
    if (c->observed&bit) return ZARC_CONFLICT;
    c->observed|=bit; c->maxima[source]=maximum_ticks; c->evidence[source]=evidence;
    if (physical) c->physical|=bit;
    if (maximum_ticks+uncertainty_ticks>c->budget[source].bound_ticks) c->failed|=bit;
    return c->failed&bit?ZARC_EXPIRED:ZARC_OK;
}
static inline enum zarc_result zarc_interference_result(const struct zarc_interference_campaign *c)
{
    if (!c || !c->bound) return ZARC_INVALID;
    if (c->failed) return ZARC_EXPIRED;
    return (c->physical&c->required)==c->required?ZARC_OK:ZARC_UNAVAILABLE;
}

/* RT-005/026: owner-side admission for resources actually obtained through
 * this accounting boundary. Does not substitute for an MPU/MMU, native
 * CPU scheduler enforcement, or measuring other allocation sites. */
enum zarc_rt_resource { ZARC_RT_CPU,ZARC_RT_STACK,ZARC_RT_HEAP,ZARC_RT_STATIC,
    ZARC_RT_QUEUE,ZARC_RT_IO,ZARC_RT_RESOURCE_COUNT };
struct zarc_rt_quota {
    uint32_t owner,epoch;
    uint64_t limit[ZARC_RT_RESOURCE_COUNT],used[ZARC_RT_RESOURCE_COUNT],
        peak[ZARC_RT_RESOURCE_COUNT],refused[ZARC_RT_RESOURCE_COUNT];
    bool bound,precision_lost;
};
static inline enum zarc_result zarc_rt_quota_init(struct zarc_rt_quota *q,uint32_t owner,
    uint32_t epoch,const uint64_t limits[ZARC_RT_RESOURCE_COUNT],bool enforced_boundary_admitted)
{
    if (!q || !owner || !epoch || !limits) return ZARC_INVALID;
    if (!enforced_boundary_admitted) return ZARC_DENIED;
    if (q->bound) return ZARC_CONFLICT;
    q->owner=owner; q->epoch=epoch;
    for (unsigned i=0;i<ZARC_RT_RESOURCE_COUNT;++i) q->limit[i]=limits[i];
    q->bound=true; return ZARC_OK;
}
static inline enum zarc_result zarc_rt_reserve(struct zarc_rt_quota *q,uint32_t owner,
    uint32_t epoch,enum zarc_rt_resource resource,uint64_t amount)
{
    if (!q || !q->bound || (unsigned)resource>=ZARC_RT_RESOURCE_COUNT || !amount) return ZARC_INVALID;
    if (owner!=q->owner || epoch!=q->epoch) return ZARC_DENIED;
    unsigned i=(unsigned)resource;
    if (q->used[i]>q->limit[i]) return ZARC_UNKNOWN;
    if (amount>q->limit[i]-q->used[i]) {
        if (q->refused[i]==UINT64_MAX) q->precision_lost=true; else ++q->refused[i];
        return ZARC_FULL;
    }
    q->used[i]+=amount;
    if (q->used[i]>q->peak[i]) q->peak[i]=q->used[i];
    return ZARC_OK;
}
/* CPU and I/O totals are consumed within the allocated epoch, not returned.
 * Other reservations may be released only after the actual native resource
 * has been returned by the owning provider. */
static inline enum zarc_result zarc_rt_release(struct zarc_rt_quota *q,uint32_t owner,
    uint32_t epoch,enum zarc_rt_resource resource,uint64_t amount)
{
    if (!q || !q->bound || (unsigned)resource>=ZARC_RT_RESOURCE_COUNT || !amount)
        return ZARC_INVALID;
    if (owner!=q->owner || epoch!=q->epoch || resource==ZARC_RT_CPU || resource==ZARC_RT_IO)
        return ZARC_DENIED;
    if (amount>q->used[resource]) return ZARC_CONFLICT;
    q->used[resource]-=amount; return ZARC_OK;
}
#endif
