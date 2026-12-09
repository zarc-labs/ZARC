/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_INDICATOR_SAMPLER_H
#define ZARC_NATIVE_INDICATOR_SAMPLER_H
#include "zarc/core.h"

#define ZARC_INDICATOR_LIMIT 16u
#define ZARC_INDICATOR_RECORDS 32u
enum zarc_indicator_domain {
    ZARC_METRIC_CPU=1,ZARC_METRIC_MEMORY,ZARC_METRIC_TASK,ZARC_METRIC_COMMUNICATION,
    ZARC_METRIC_IO,ZARC_METRIC_POWER,ZARC_METRIC_STORAGE,ZARC_METRIC_UPDATE,ZARC_METRIC_HEALTH
};
enum zarc_indicator_reason {
    ZARC_METRIC_VALID=0,ZARC_METRIC_UNAVAILABLE,ZARC_METRIC_PROVIDER_FAULT,
    ZARC_METRIC_STALE,ZARC_METRIC_CLOCK
};
struct zarc_indicator_value {
    uint64_t value,tick;
    enum zarc_indicator_reason reason;
};
struct zarc_indicator_allocation {
    uint32_t id,owner,unit,source;
    enum zarc_indicator_domain domain;
    uint64_t interval;
    struct zarc_indicator_value (*read)(void *);
    void *context;
};
struct zarc_indicator_record {
    uint32_t id,owner,unit,source,epoch;
    enum zarc_indicator_domain domain;
    uint64_t sequence,tick,value;
    enum zarc_indicator_reason reason;
};
struct zarc_indicator_sampler {
    struct zarc_indicator_allocation allocations[ZARC_INDICATOR_LIMIT];
    uint64_t next[ZARC_INDICATOR_LIMIT];
    struct zarc_indicator_record records[ZARC_INDICATOR_RECORDS];
    uint64_t start,last_tick,offered,retained,consumed,dropped,missed,invalid;
    uint32_t epoch;
    unsigned count,head,pending,peak;
    bool fault;
};
/* Single designated observation owner, stable zero-initialized storage.
 * Providers must be admitted, bounded and nonblocking. No calls from a
 * critical control task; no concurrent producer, consumer or reentry.
 * Source/owner/unit IDs refer to the reviewed configuration dictionary. */
static inline enum zarc_result zarc_indicator_init(struct zarc_indicator_sampler *s,
    const struct zarc_indicator_allocation *a,unsigned count,uint32_t epoch,uint64_t start)
{
    if (!s || s->count || !a || !count || count>ZARC_INDICATOR_LIMIT || !epoch)
        return ZARC_INVALID;
    for (unsigned i=0;i<count;++i) {
        if (!a[i].id || !a[i].owner || !a[i].unit || !a[i].source ||
            a[i].domain<ZARC_METRIC_CPU || a[i].domain>ZARC_METRIC_HEALTH ||
            !a[i].interval || !a[i].read) return ZARC_INVALID;
        for (unsigned j=0;j<i;++j)
            if (a[i].id==a[j].id) return ZARC_CONFLICT;
    }
    for (unsigned i=0;i<count;++i) { s->allocations[i]=a[i]; s->next[i]=0; }
    s->count=count; s->epoch=epoch; s->start=start; s->last_tick=start;
    return ZARC_OK;
}
static inline void zarc_indicator_add(struct zarc_indicator_sampler *s,uint64_t *field,uint64_t n)
{
    if (UINT64_MAX-*field<n) { *field=UINT64_MAX; s->fault=true; }
    else *field+=n;
}
/* At most one read per allocated metric per poll. Delayed polls account
 * for missed slots instead of backfilling fictitious readings.
 * A latched fault is terminal for this sampler instance: later polls sample
 * nothing and only repeat ZARC_UNAVAILABLE. Records captured before the fault
 * stay readable through zarc_indicator_take with their individual reason
 * codes, but a series that ends at a fault is not admissible measurement
 * evidence; consumers must pair it with the fault state and exclude it from
 * calibration or verification. There is no in-place reset: recovery requires
 * a fresh zero-initialized sampler with a strictly greater epoch. */
static inline enum zarc_result zarc_indicator_poll(struct zarc_indicator_sampler *s,uint64_t now)
{
    if (!s || !s->count) return ZARC_INVALID;
    if (s->fault) return ZARC_UNAVAILABLE;
    if (now<s->last_tick || now<s->start) { s->fault=true; return ZARC_UNAVAILABLE; }
    s->last_tick=now;
    for (unsigned i=0;i<s->count;++i) {
        const struct zarc_indicator_allocation *a=&s->allocations[i];
        uint64_t slot=(now-s->start)/a->interval;
        if (slot<s->next[i]) continue;
        if (slot==UINT64_MAX) { s->fault=true; return ZARC_UNAVAILABLE; }
        zarc_indicator_add(s,&s->missed,slot-s->next[i]);
        s->next[i]=slot+1;
        zarc_indicator_add(s,&s->offered,1);
        if (s->pending==ZARC_INDICATOR_RECORDS) {
            zarc_indicator_add(s,&s->dropped,1);
            continue;
        }
        struct zarc_indicator_value v=a->read(a->context);
        if (v.reason<ZARC_METRIC_VALID || v.reason>ZARC_METRIC_CLOCK)
            v.reason=ZARC_METRIC_PROVIDER_FAULT;
        if (v.tick<now || v.tick<s->start || (v.tick-s->start)/a->interval!=slot) {
            v.reason=ZARC_METRIC_STALE;
            v.tick=now;
        }
        if (v.reason!=ZARC_METRIC_VALID) {
            v.value=0; zarc_indicator_add(s,&s->invalid,1);
        }
        unsigned index=(s->head+s->pending)%ZARC_INDICATOR_RECORDS;
        s->records[index]=(struct zarc_indicator_record){
            a->id,a->owner,a->unit,a->source,s->epoch,a->domain,slot,v.tick,v.value,v.reason};
        ++s->pending;
        zarc_indicator_add(s,&s->retained,1);
        if (s->pending>s->peak) s->peak=s->pending;
    }
    return s->fault ? ZARC_UNAVAILABLE : ZARC_OK;
}
static inline enum zarc_result zarc_indicator_take(struct zarc_indicator_sampler *s,
    struct zarc_indicator_record *out)
{
    if (!s || !s->count || !out) return ZARC_INVALID;
    if (!s->pending) return ZARC_UNAVAILABLE;
    *out=s->records[s->head];
    s->head=(s->head+1)%ZARC_INDICATOR_RECORDS; --s->pending;
    zarc_indicator_add(s,&s->consumed,1);
    return ZARC_OK;
}
#endif
