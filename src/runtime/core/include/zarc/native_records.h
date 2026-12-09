/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_RECORDS_H
#define ZARC_NATIVE_RECORDS_H
#include "zarc/core.h"
#include <string.h>

/* Fixed memory, single serialized runtime owner; no I/O, allocation, wait,
 * lock, callback or user formatting on the producer path. A consumer drains
 * on the same owner or through a separately synchronized handoff. */
#define ZARC_RECORD_CLASSES 4u
#define ZARC_RECORD_SLOTS 8u
/* Numeric identities are also used by the diagnostic journal kind byte. */
enum zarc_record_class { ZARC_RECORD_FAULT=0, ZARC_RECORD_LOG=1,
    ZARC_RECORD_TELEMETRY=2, ZARC_RECORD_TRACE=3 };
struct zarc_record_policy { uint8_t capacity; uint32_t sample_every; bool keep_latest; };
struct zarc_record {
    uint32_t epoch, tick, service, code, value;
    uint64_t sequence;
    enum zarc_record_class kind;
};
struct zarc_record_lane {
    struct zarc_record_policy policy;
    struct zarc_record items[ZARC_RECORD_SLOTS];
    uint64_t offered, sampled_out, admitted, dropped, evicted, drained;
    uint8_t head, count, high_water;
    bool counter_exhausted;
};
struct zarc_records { struct zarc_record_lane lanes[ZARC_RECORD_CLASSES]; bool configured; };
/* Zero-initialize before first use. Sequence is per class, not a global
 * persistent journal identity. Consumers reconcile those identities. */
static inline enum zarc_result zarc_records_init(struct zarc_records *r,
    const struct zarc_record_policy *policies,size_t count)
{
    if (!r || !policies || count!=ZARC_RECORD_CLASSES) return ZARC_INVALID;
    if (r->configured) return ZARC_CONFLICT;
    for (size_t i=0;i<count;++i)
        if (!policies[i].capacity || policies[i].capacity>ZARC_RECORD_SLOTS ||
            !policies[i].sample_every || (i==ZARC_RECORD_FAULT && policies[i].sample_every!=1))
            return ZARC_INVALID;
    memset(r,0,sizeof *r);
    for (size_t i=0;i<count;++i) r->lanes[i].policy=policies[i];
    r->configured=true; return ZARC_OK;
}
static inline enum zarc_result zarc_records_offer(struct zarc_records *r,
    enum zarc_record_class kind,uint32_t epoch,uint32_t tick,uint32_t service,
    uint32_t code,uint32_t value)
{
    if (!r || !r->configured || (unsigned)kind>=ZARC_RECORD_CLASSES || !epoch || !service)
        return ZARC_INVALID;
    struct zarc_record_lane *l=&r->lanes[kind];
    if (l->offered==UINT64_MAX) { l->counter_exhausted=true; return ZARC_FULL; }
    uint64_t seq=++l->offered;
    if ((seq-1u)%l->policy.sample_every) { ++l->sampled_out; return ZARC_OK; }
    if (l->count==l->policy.capacity) {
        if (!l->policy.keep_latest) { ++l->dropped; return ZARC_FULL; }
        l->head=(uint8_t)((l->head+1u)%l->policy.capacity); --l->count; ++l->evicted;
    }
    uint8_t index=(uint8_t)((l->head+l->count)%l->policy.capacity);
    struct zarc_record *item=&l->items[index];
    item->epoch=epoch; item->tick=tick; item->service=service;
    item->code=code; item->value=value; item->sequence=seq; item->kind=kind;
    ++l->count; ++l->admitted;
    if (l->count>l->high_water) l->high_water=l->count;
    return ZARC_OK;
}
/* Strict priority; FIFO within each independently reserved class. Draining
 * does not claim delivery to any external consumer. Bulk may starve under
 * sustained higher-priority load; the product must allocate a drain budget. */
static inline enum zarc_result zarc_records_take(struct zarc_records *r,struct zarc_record *out)
{
    if (!r || !r->configured || !out) return ZARC_INVALID;
    for (size_t i=0;i<ZARC_RECORD_CLASSES;++i) {
        struct zarc_record_lane *l=&r->lanes[i];
        if (!l->count) continue;
        *out=l->items[l->head]; l->head=(uint8_t)((l->head+1u)%l->policy.capacity);
        --l->count; ++l->drained; return ZARC_OK;
    }
    return ZARC_UNAVAILABLE;
}
#endif
