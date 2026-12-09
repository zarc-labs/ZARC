/* SPDX-License-Identifier: MIT */
#ifndef ZARC_CAMPAIGN_CAPTURE_H
#define ZARC_CAMPAIGN_CAPTURE_H
#include <stdbool.h>
#include <stdint.h>

#define ZARC_CAMPAIGN_CAPACITY 32u
/* Caller serializes access, including ISR writes. Fixed storage, no I/O,
 * no waiting. All counters and the fault latch survive draining.
 *
 * Accounting unit: every rejected release or completion increments lost exactly
 * once. Clock validation itself never accounts a loss; the rejecting operation
 * does. Once a fault is latched, later releases still increment released and,
 * because they can no longer produce a sample, also increment lost; they never
 * become the active sample. That post-fault population is therefore explicit. */
struct zarc_campaign_sample {
    uint64_t sequence,release_tick,completion_tick;
    bool logical_ok;
};
struct zarc_campaign_status {
    uint64_t released,completed,lost;
    unsigned pending,high_water;
    bool active,fault;
};
struct zarc_campaign_capture {
    struct zarc_campaign_sample samples[ZARC_CAMPAIGN_CAPACITY];
    uint64_t released,completed,lost,release_tick,last_tick;
    unsigned head,count,high_water;
    bool active,seen,fault;
};
static inline void zarc_campaign_loss(struct zarc_campaign_capture *c)
{
    if (c->lost!=UINT64_MAX) ++c->lost;
    c->fault=true;
}
static inline bool zarc_campaign_clock(struct zarc_campaign_capture *c,uint64_t tick)
{
    /* Validation only: the caller accounts exactly one loss for the rejected
     * operation, so a regressed clock is never counted twice. */
    if (c->seen && tick<c->last_tick) return false;
    c->seen=true; c->last_tick=tick; return true;
}
static inline void zarc_campaign_release(struct zarc_campaign_capture *c,uint64_t tick)
{
    if (c->released==UINT64_MAX || !zarc_campaign_clock(c,tick)) {
        c->fault=true; zarc_campaign_loss(c); return;
    }
    ++c->released;
    if (c->active || c->fault) {
        /* A late release while one is outstanding, or any release after a
         * latched fault, produces no sample and is counted in both released and
         * lost. */
        zarc_campaign_loss(c); return;
    }
    c->release_tick=tick; c->active=true;
}
static inline void zarc_campaign_complete(struct zarc_campaign_capture *c,uint64_t tick,bool ok)
{
    if (!zarc_campaign_clock(c,tick)) { zarc_campaign_loss(c); return; }
    if (!c->active) { zarc_campaign_loss(c); return; }
    c->active=false;
    if (c->completed==UINT64_MAX) { zarc_campaign_loss(c); return; }
    ++c->completed;
    if (c->fault || c->count==ZARC_CAMPAIGN_CAPACITY) {
        zarc_campaign_loss(c); return;
    }
    unsigned index=(c->head+c->count)%ZARC_CAMPAIGN_CAPACITY;
    c->samples[index]=(struct zarc_campaign_sample){
        c->released-1,c->release_tick,tick,ok};
    if (++c->count>c->high_water) c->high_water=c->count;
    if (!ok) c->fault=true;
}
static inline bool zarc_campaign_read(struct zarc_campaign_capture *c,struct zarc_campaign_sample *out)
{
    if (!c->count) return false;
    *out=c->samples[c->head];
    c->head=(c->head+1)%ZARC_CAMPAIGN_CAPACITY; --c->count;
    return true;
}
static inline struct zarc_campaign_status zarc_campaign_status_get(const struct zarc_campaign_capture *c)
{
    return (struct zarc_campaign_status){c->released,c->completed,c->lost,
        c->count,c->high_water,c->active,c->fault};
}
#endif
