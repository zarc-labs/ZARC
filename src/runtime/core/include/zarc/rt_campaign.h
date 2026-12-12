/* SPDX-License-Identifier: MIT */
#ifndef ZARC_RT_CAMPAIGN_H
#define ZARC_RT_CAMPAIGN_H
#include "zarc/rt_measurement.h"
#include "zarc/rt_allocation.h"

/* RT-010: periodic, fixed configuration campaign. Start/end are instrument
 * clock boundaries, not derived from first and last observed rows. Each
 * nominal release in [start,end) must have one independently timed result.
 * Timestamps use one calibrated clock. Physical provenance and approved
 * response-time analysis remain independent acceptance inputs. */
struct zarc_rt_periodic_campaign {
    struct zarc_rt_timing timing;
    uint64_t start,end,period,jitter,expected,analysis_evidence;
    bool closed;
};
static inline enum zarc_result zarc_rt_periodic_campaign_init(
    struct zarc_rt_periodic_campaign *c,uint32_t configuration,uint32_t workload,
    uint64_t start,uint64_t end,uint64_t period,uint64_t jitter,uint64_t deadline,
    uint64_t uncertainty,uint64_t analysis_evidence)
{
    if (!c || end<=start || !period || jitter>=period || jitter>=period-jitter ||
        !deadline || deadline>period || !analysis_evidence) return ZARC_INVALID;
    enum zarc_result r=zarc_rt_timing_init(&c->timing,configuration,workload,deadline,uncertainty);
    if (r!=ZARC_OK) return r;
    c->start=start; c->end=end; c->period=period; c->jitter=jitter;
    c->expected=(end-start-1u)/period+1u; c->analysis_evidence=analysis_evidence;
    return ZARC_OK;
}
static inline enum zarc_result zarc_rt_periodic_campaign_record(
    struct zarc_rt_periodic_campaign *c,uint64_t sequence,uint64_t release,
    uint64_t completion,bool successful)
{
    if (!c || !c->timing.bound || c->closed) return ZARC_INVALID;
    if (!sequence || sequence>c->expected || release<c->start || release>=c->end) {
        c->timing.fault=true; return ZARC_UNKNOWN;
    }
    const uint64_t nominal=c->start+(sequence-1u)*c->period;
    const uint64_t error=release>=nominal?release-nominal:nominal-release;
    if (error>c->jitter) { c->timing.fault=true; return ZARC_EXPIRED; }
    return zarc_rt_timing_observe(&c->timing,sequence,release,completion,successful);
}
static inline enum zarc_result zarc_rt_periodic_campaign_close(
    struct zarc_rt_periodic_campaign *c,uint64_t instrument_end,
    uint64_t independent_releases,uint64_t independent_completions,
    uint64_t required_duration,bool physical,bool analysis_accepted)
{
    if (!c || !c->timing.bound || c->closed || !required_duration) return ZARC_INVALID;
    if (instrument_end<c->end || !physical || !analysis_accepted ||
        c->end-c->start<required_duration) return ZARC_UNAVAILABLE;
    c->closed=true;
    if (c->timing.fault || c->timing.misses || c->timing.missing ||
        c->timing.samples!=c->expected || independent_releases!=c->expected ||
        independent_completions!=c->expected || c->timing.sequence!=c->expected ||
        instrument_end<c->timing.last_completion) return ZARC_UNAVAILABLE;
    return ZARC_OK;
}

/* RT-011: independent offered-request ordinals (not protocol IDs). Each
 * row is one terminal disposition, with actual acknowledgement evidence
 * separate from malformed/duplicate/reordered classification. Bounded
 * histogram reports a conservative upper bound for nearest-rank percentiles. */
#define ZARC_UART_HIST_BINS 64u
struct zarc_uart_campaign {
    struct zarc_uart_timing ledger;
    uint32_t framing,return_path,rate;
    uint64_t bin_width,bins[ZARC_UART_HIST_BINS],acknowledged,unacknowledged;
    bool closed;
};
static inline enum zarc_result zarc_uart_campaign_init(struct zarc_uart_campaign *c,
    uint32_t configuration,uint32_t workload,uint32_t framing,uint32_t return_path,
    uint32_t offered_rate,uint64_t deadline,uint64_t uncertainty,uint64_t ring_capacity,
    enum zarc_uart_boundary boundary,uint64_t bin_width)
{
    if (!c || !framing || !return_path || !offered_rate || !bin_width ||
        bin_width>UINT64_MAX/(ZARC_UART_HIST_BINS-1u)) return ZARC_INVALID;
    enum zarc_result r=zarc_uart_timing_init(&c->ledger,configuration,workload,deadline,
        uncertainty,ring_capacity,boundary);
    if (r!=ZARC_OK) return r;
    c->framing=framing; c->return_path=return_path; c->rate=offered_rate;
    c->bin_width=bin_width; return ZARC_OK;
}
static inline enum zarc_result zarc_uart_campaign_record(struct zarc_uart_campaign *c,
    uint64_t ordinal,uint64_t first_bit,uint64_t terminal_tick,
    enum zarc_uart_boundary boundary,enum zarc_uart_outcome outcome,
    bool acknowledgement_observed,uint64_t ring_peak)
{
    if (!c || !c->ledger.timing.bound || c->closed) return ZARC_INVALID;
    struct zarc_uart_timing *u=&c->ledger;
    if ((unsigned)outcome>=ZARC_UART_OUTCOMES || boundary!=u->boundary ||
        ring_peak>u->ring_capacity || (outcome==ZARC_UART_LOST && acknowledgement_observed)) {
        u->timing.fault=true; return ZARC_INVALID;
    }
    const uint64_t previous=u->timing.samples;
    enum zarc_result r=zarc_rt_timing_observe(&u->timing,ordinal,first_bit,
        terminal_tick,acknowledgement_observed);
    if (u->timing.samples==previous) return r;
    ++u->outcomes[outcome];
    if (ring_peak>u->max_ring) u->max_ring=ring_peak;
    if (!acknowledgement_observed) { ++c->unacknowledged; return r; }
    ++c->acknowledged;
    uint64_t elapsed=terminal_tick-first_bit;
    uint64_t index=elapsed/c->bin_width;
    if (index>=ZARC_UART_HIST_BINS-1u) index=ZARC_UART_HIST_BINS-1u;
    ++c->bins[index]; return r;
}
static inline enum zarc_result zarc_uart_campaign_percentile(
    const struct zarc_uart_campaign *c,unsigned percentile,uint64_t *upper)
{
    if (!c || !c->ledger.timing.bound || !upper || !percentile || percentile>100u ||
        !c->acknowledged) return ZARC_INVALID;
    const uint64_t n=c->acknowledged;
    const uint64_t rank=(n/100u)*percentile+((n%100u)*percentile+99u)/100u;
    uint64_t seen=0;
    for (unsigned i=0;i<ZARC_UART_HIST_BINS;++i) {
        seen+=c->bins[i];
        if (seen>=rank) {
            *upper=i==ZARC_UART_HIST_BINS-1u?c->ledger.timing.max_elapsed:
                (i+1u)*c->bin_width-1u;
            return ZARC_OK;
        }
    }
    return ZARC_UNKNOWN;
}
static inline enum zarc_result zarc_uart_campaign_close(struct zarc_uart_campaign *c,
    uint64_t instrument_offered,bool physical)
{
    if (!c || !c->ledger.timing.bound || c->closed || !instrument_offered) return ZARC_INVALID;
    if (!physical) return ZARC_UNAVAILABLE;
    c->closed=true;
    const struct zarc_rt_timing *t=&c->ledger.timing;
    if (t->fault || t->missing || t->misses || c->unacknowledged ||
        t->samples!=instrument_offered || t->sequence!=instrument_offered ||
        c->acknowledged!=instrument_offered) return ZARC_UNAVAILABLE;
    return ZARC_OK;
}

/* RT-009: conservative fixed-priority single-core response-time recurrence
 * for independent sporadic higher-priority work, with release jitter.
 * Each supplied interference budget is a bound per analyzed response
 * window, not a measured maximum or per-event cost. Sum all applicable
 * sources (including combined-load contention) before iteration.
 * Reject unsupported/nonconvergent cases. */
struct zarc_rt_hp_work { uint64_t period,cost,jitter; };
struct zarc_rt_response {
    uint64_t bound,base,interference;
    unsigned iterations;
};
static inline enum zarc_result zarc_rt_response_bound(uint64_t execution,
    uint64_t blocking,uint64_t deadline,const struct zarc_interference_campaign *c,
    const struct zarc_rt_hp_work *hp,size_t count,struct zarc_rt_response *out)
{
    if (!execution || !deadline || !c || !c->bound || !out ||
        count>ZARC_RT_CONTEXT_LIMIT || (count && !hp)) return ZARC_INVALID;
    uint64_t interference=0;
    for (unsigned i=0;i<ZARC_IF_COUNT;++i) if (c->required&(UINT32_C(1)<<i)) {
        if (!c->budget[i].analysis_evidence ||
            c->budget[i].bound_ticks>UINT64_MAX-interference) return ZARC_FULL;
        interference+=c->budget[i].bound_ticks;
    }
    if (blocking>UINT64_MAX-execution || interference>UINT64_MAX-execution-blocking)
        return ZARC_FULL;
    for (size_t i=0;i<count;++i)
        if (!hp[i].period || !hp[i].cost || hp[i].cost>hp[i].period) return ZARC_INVALID;
    const uint64_t base=execution+blocking+interference;
    uint64_t response=base;
    for (unsigned iteration=1;iteration<=128u;++iteration) {
        if (response>deadline) {
            *out=(struct zarc_rt_response){response,base,interference,iteration};
            return ZARC_EXPIRED;
        }
        uint64_t next=base;
        for (size_t i=0;i<count;++i) {
            if (hp[i].jitter>UINT64_MAX-response) return ZARC_FULL;
            uint64_t window=response+hp[i].jitter;
            uint64_t jobs=window/hp[i].period+(window%hp[i].period!=0u);
            if (jobs>(UINT64_MAX-next)/hp[i].cost) return ZARC_FULL;
            next+=jobs*hp[i].cost;
        }
        if (next==response) {
            *out=(struct zarc_rt_response){response,base,interference,iteration};
            return ZARC_OK;
        }
        response=next;
    }
    *out=(struct zarc_rt_response){response,base,interference,128};
    return ZARC_UNAVAILABLE;
}
#endif
