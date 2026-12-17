/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_CAMPAIGN_CAPTURE_H
#define ZARC_CAMPAIGN_CAPTURE_H
#include <stdbool.h>
#include <stdint.h>

#define ZARC_CAMPAIGN_CAPACITY 32u
/* Caller serializes access, including ISR writes. Fixed storage, no I/O,
 * no waiting. All counters and the fault latch survive draining. */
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
    /* Ordinal of the release that is currently active, captured at acceptance.
     * A refused release still counts in `released`, so deriving the sample
     * identity from `released-1` at completion time would attribute the sample
     * to a later, refused release (MD-D1-04). */
    uint64_t release_sequence;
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
    if (c->seen && tick<c->last_tick) {
        c->fault=true; return false;
    }
    c->seen=true; c->last_tick=tick; return true;
}
static inline void zarc_campaign_release(struct zarc_campaign_capture *c,uint64_t tick)
{
    if (c->released==UINT64_MAX) { zarc_campaign_loss(c); return; }
    ++c->released;
    if (!zarc_campaign_clock(c,tick) || c->active || c->fault) {
        /* Every refused release has one loss record; an older active
         * release retains its identity until completion is disposed of. */
        zarc_campaign_loss(c); return;
    }
    c->release_tick=tick; c->release_sequence=c->released-1u; c->active=true;
}
static inline void zarc_campaign_complete(struct zarc_campaign_capture *c,uint64_t tick,bool ok)
{
    if (!zarc_campaign_clock(c,tick) || !c->active) {
        c->active=false;
        zarc_campaign_loss(c); return;
    }
    c->active=false;
    if (c->completed==UINT64_MAX) { zarc_campaign_loss(c); return; }
    ++c->completed;
    if (c->fault || c->count==ZARC_CAMPAIGN_CAPACITY) {
        zarc_campaign_loss(c); return;
    }
    unsigned index=(c->head+c->count)%ZARC_CAMPAIGN_CAPACITY;
    /* The sample belongs to the release that was accepted, not to the most
     * recent release call, which may have been refused after counting itself. */
    c->samples[index]=(struct zarc_campaign_sample){
        c->release_sequence,c->release_tick,tick,ok};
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
