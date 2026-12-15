/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_RT_MEASUREMENT_H
#define ZARC_RT_MEASUREMENT_H
#include "zarc/core.h"

/* RT-010: independent release/completion evidence for an exact workload.
 * Sequence gaps, invalid timestamps, failures and uncertainty are retained.
 * No synthetic timestamp, WCET proof or target admission is inferred. */
struct zarc_rt_timing {
    uint32_t configuration,workload;
    uint64_t deadline,uncertainty,first_release,last_release,last_completion,
        sequence,samples,missing,misses,max_elapsed;
    bool bound,fault;
};
static inline enum zarc_result zarc_rt_timing_init(struct zarc_rt_timing *t,
    uint32_t configuration,uint32_t workload,uint64_t deadline,uint64_t uncertainty)
{
    if (!t || !configuration || !workload || !deadline || uncertainty>deadline)
        return ZARC_INVALID;
    if (t->bound) return ZARC_CONFLICT;
    t->configuration=configuration; t->workload=workload; t->deadline=deadline;
    t->uncertainty=uncertainty; t->bound=true; return ZARC_OK;
}
static inline enum zarc_result zarc_rt_timing_observe(struct zarc_rt_timing *t,
    uint64_t sequence,uint64_t release,uint64_t completion,bool successful)
{
    if (!t || !t->bound || !sequence) return ZARC_INVALID;
    if (sequence<=t->sequence || completion<release ||
        (t->samples && release<t->last_release) || t->samples==UINT64_MAX) {
        t->fault=true; return ZARC_UNKNOWN;
    }
    const uint64_t gap=sequence-t->sequence-1u,elapsed=completion-release;
    if (gap>UINT64_MAX-t->missing) { t->fault=true; return ZARC_FULL; }
    t->missing+=gap; t->sequence=sequence;
    if (!t->samples) t->first_release=release;
    ++t->samples; t->last_release=release; t->last_completion=completion;
    if (elapsed>t->max_elapsed) t->max_elapsed=elapsed;
    if (!successful || elapsed>t->deadline-t->uncertainty) {
        ++t->misses; return ZARC_EXPIRED;
    }
    return gap?ZARC_UNKNOWN:ZARC_OK;
}
/* Legacy observed-span check only. No expected release cadence or final
 * independent release count is available here. For RT-010 acceptance use
 * zarc_rt_periodic_campaign_close with pinned period and total counts. */
static inline enum zarc_result zarc_rt_timing_result(const struct zarc_rt_timing *t,
    uint64_t required_duration,bool independent_physical)
{
    if (!t || !t->bound || !required_duration) return ZARC_INVALID;
    if (t->fault || t->missing || t->misses) return ZARC_UNAVAILABLE;
    if (!independent_physical || !t->samples ||
        t->last_completion-t->first_release<required_duration) return ZARC_UNKNOWN;
    return ZARC_OK;
}

/* RT-011: ordered instrument-side offered-request ledger. Each offered
 * identity receives exactly one terminal classification, including losses.
 * A wire-ack campaign must use final response bit; an internal campaign
 * must use committed admission/refusal. The instrument supplies those
 * timestamps; firmware parser time is not substituted for first start bit. */
enum zarc_uart_outcome { ZARC_UART_ADMITTED,ZARC_UART_REFUSED,ZARC_UART_INCOMPLETE,
    ZARC_UART_LOST,ZARC_UART_DUPLICATE,ZARC_UART_REORDERED,ZARC_UART_OUTCOMES };
enum zarc_uart_boundary { ZARC_UART_INTERNAL_COMMIT,ZARC_UART_WIRE_END };
struct zarc_uart_timing {
    struct zarc_rt_timing timing;
    uint64_t outcomes[ZARC_UART_OUTCOMES],max_ring,ring_capacity;
    enum zarc_uart_boundary boundary;
};
static inline enum zarc_result zarc_uart_timing_init(struct zarc_uart_timing *u,
    uint32_t configuration,uint32_t workload,uint64_t deadline,uint64_t uncertainty,
    uint64_t ring_capacity,enum zarc_uart_boundary boundary)
{
    if (!u || !ring_capacity || (boundary!=ZARC_UART_INTERNAL_COMMIT &&
        boundary!=ZARC_UART_WIRE_END)) return ZARC_INVALID;
    enum zarc_result r=zarc_rt_timing_init(&u->timing,configuration,workload,deadline,uncertainty);
    if (r==ZARC_OK) { u->ring_capacity=ring_capacity; u->boundary=boundary; }
    return r;
}
static inline enum zarc_result zarc_uart_timing_record(struct zarc_uart_timing *u,
    uint64_t offered_sequence,uint64_t first_bit,uint64_t terminal_tick,
    enum zarc_uart_boundary boundary,enum zarc_uart_outcome outcome,uint64_t ring_peak)
{
    if (!u || !u->timing.bound || (unsigned)outcome>=ZARC_UART_OUTCOMES ||
        boundary!=u->boundary || ring_peak>u->ring_capacity) return ZARC_INVALID;
    uint64_t previous=u->timing.samples;
    /* Incomplete/lost have no valid admission or refusal acknowledgement. */
    /* Legacy API has no independent acknowledgement flag. Do not infer
     * one for duplicate, reordered, incomplete or lost requests. Use the
     * instrumented campaign API for explicit acknowledgement evidence. */
    const bool acknowledged=outcome==ZARC_UART_ADMITTED || outcome==ZARC_UART_REFUSED;
    enum zarc_result r=zarc_rt_timing_observe(&u->timing,offered_sequence,first_bit,
        terminal_tick,acknowledged);
    if (u->timing.samples!=previous) {
        ++u->outcomes[outcome];
        if (ring_peak>u->max_ring) u->max_ring=ring_peak;
    }
    return r;
}
/* RT-012/013: exact integer comparisons, no floating point or overflow.
 * 20% headroom is inclusive; nominal occupancy must be strictly <80%.
 * Used includes allocated reservations, not just live watermarks. */
static inline enum zarc_result zarc_rt_headroom(uint64_t budget,uint64_t used)
{
    if (!budget || used>budget) return ZARC_INVALID;
    uint64_t required=budget/5u+(budget%5u!=0u);
    return budget-used>=required?ZARC_OK:ZARC_UNAVAILABLE;
}
static inline enum zarc_result zarc_rt_nominal_queue(uint64_t capacity,uint64_t peak)
{
    if (!capacity || peak>capacity) return ZARC_INVALID;
    /* peak < 4/5 * capacity, equivalently free > 1/5 capacity. */
    return capacity-peak>capacity/5u?ZARC_OK:ZARC_UNAVAILABLE;
}

/* RT-033: matched instrumented and noninstrumented workload observations.
 * Image identity differs deliberately; all other comparison conditions
 * must be independently approved and carry the same workload/profile. */
struct zarc_profile_sample {
    uint32_t configuration,workload,image;
    uint64_t duration,elapsed,cpu,ram,flash,collection_bytes;
    bool enabled,valid;
};
struct zarc_profile_overhead {
    uint64_t elapsed,cpu,ram,flash,collection_bytes;
    uint32_t decreases; /* bit per metric, absolute difference retained */
};
static inline enum zarc_result zarc_profile_compare(const struct zarc_profile_sample *off,
    const struct zarc_profile_sample *on,bool matched,struct zarc_profile_overhead *out)
{
    if (!off || !on || !out || !off->valid || !on->valid || off->enabled || !on->enabled ||
        !off->configuration || !off->workload || !off->image || !on->image ||
        off->image==on->image || !off->duration) return ZARC_INVALID;
    if (!matched || off->configuration!=on->configuration || off->workload!=on->workload ||
        off->duration!=on->duration) return ZARC_UNAVAILABLE;
    const uint64_t a[]={off->elapsed,off->cpu,off->ram,off->flash,off->collection_bytes};
    const uint64_t b[]={on->elapsed,on->cpu,on->ram,on->flash,on->collection_bytes};
    uint64_t d[5]; uint32_t decreases=0;
    for (unsigned i=0;i<5;++i) {
        if (b[i]<a[i]) { decreases|=UINT32_C(1)<<i; d[i]=a[i]-b[i]; }
        else d[i]=b[i]-a[i];
    }
    *out=(struct zarc_profile_overhead){d[0],d[1],d[2],d[3],d[4],decreases};
    return ZARC_OK;
}
#endif
