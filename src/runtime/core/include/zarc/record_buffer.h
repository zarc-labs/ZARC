/* SPDX-License-Identifier: MIT */
#ifndef ZARC_RECORD_BUFFER_H
#define ZARC_RECORD_BUFFER_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

/* Single serialized owner; no allocation, lock, callback, or I/O on offer.
 * Distinct fault/trace/log/telemetry partitions. Consumer owns returned copy.
 * Platform must allocate producer execution and any synchronization. */
#define ZARC_RECORD_CLASSES 4u
#define ZARC_RECORD_SLOTS 8u
#define ZARC_RECORD_BYTES 32u
/* Explicit codes: the class value is wire-visible in the diagnostic journal
 * kind byte and must stay aligned with zarc/native_records.h. */
enum zarc_record_class { ZARC_RECORD_FAULT = 0, ZARC_RECORD_LOG = 1,
    ZARC_RECORD_TELEMETRY = 2, ZARC_RECORD_TRACE = 3 };
enum zarc_record_status { ZARC_RECORD_OK = 0, ZARC_RECORD_FULL = 1, ZARC_RECORD_SAMPLED = 2,
    ZARC_RECORD_EMPTY = 3, ZARC_RECORD_INVALID = 4, ZARC_RECORD_EXHAUSTED = 5 };
_Static_assert(ZARC_RECORD_FAULT == 0 && ZARC_RECORD_LOG == 1 &&
    ZARC_RECORD_TELEMETRY == 2 && ZARC_RECORD_TRACE == 3,
    "record class codes are wire-visible and must not shift");
_Static_assert(ZARC_RECORD_OK == 0 && ZARC_RECORD_FULL == 1 && ZARC_RECORD_SAMPLED == 2 &&
    ZARC_RECORD_EMPTY == 3 && ZARC_RECORD_INVALID == 4 && ZARC_RECORD_EXHAUSTED == 5,
    "record status codes are caller-visible and must not shift");
struct zarc_record_policy { uint8_t capacity; uint32_t sample_ticks, retention_ticks; };
struct zarc_record_item { uint64_t tick, sequence; uint8_t size; uint8_t data[ZARC_RECORD_BYTES]; };
struct zarc_record_lane {
    struct zarc_record_policy policy;
    struct zarc_record_item items[ZARC_RECORD_SLOTS];
    uint8_t head, count, peak;
    uint64_t offered, accepted, full, sampled, expired, taken, last_sample;
    bool has_sample;
};
struct zarc_record_buffer {
    struct zarc_record_lane lane[ZARC_RECORD_CLASSES];
    uint64_t tick, sequence;
    bool initialized;
};
/* Destructive initialization: caller must stop producers, drain or
 * disposition pending records, and retain prior accounting before reuse. */
static inline bool zarc_record_init(struct zarc_record_buffer *b,
    const struct zarc_record_policy p[ZARC_RECORD_CLASSES])
{
    if (!b || !p) return false;
    for (size_t i=0;i<ZARC_RECORD_CLASSES;i++)
        if (!p[i].capacity || p[i].capacity>ZARC_RECORD_SLOTS ||
            !p[i].sample_ticks || !p[i].retention_ticks) return false;
    memset(b,0,sizeof *b);
    for (size_t i=0;i<ZARC_RECORD_CLASSES;i++) b->lane[i].policy=p[i];
    b->initialized=true;
    return true;
}
static inline void zarc_record_pop(struct zarc_record_lane *l)
{
    l->head=(uint8_t)((l->head+1u)%l->policy.capacity);
    --l->count;
}
static inline bool zarc_record_advance(struct zarc_record_buffer *b,uint64_t tick)
{
    if (!b || !b->initialized || tick<b->tick) return false;
    b->tick=tick;
    for (size_t i=0;i<ZARC_RECORD_CLASSES;i++) {
        struct zarc_record_lane *l=&b->lane[i];
        while(l->count && tick-l->items[l->head].tick>=l->policy.retention_ticks) {
            zarc_record_pop(l);
            ++l->expired;
        }
    }
    return true;
}
static inline enum zarc_record_status zarc_record_offer(struct zarc_record_buffer *b,
    enum zarc_record_class type,const uint8_t *data,size_t size,uint64_t tick)
{
    if (!b || !b->initialized || (unsigned)type>=ZARC_RECORD_CLASSES ||
        !data || !size || size>ZARC_RECORD_BYTES || tick<b->tick) return ZARC_RECORD_INVALID;
    struct zarc_record_lane *l=&b->lane[type];
    if(l->offered==UINT64_MAX || b->sequence==UINT64_MAX) return ZARC_RECORD_EXHAUSTED;
    (void)zarc_record_advance(b,tick);
    ++l->offered;
    if(l->has_sample && tick-l->last_sample<l->policy.sample_ticks) {
        ++l->sampled; return ZARC_RECORD_SAMPLED;
    }
    if(l->count==l->policy.capacity) { ++l->full; return ZARC_RECORD_FULL; }
    struct zarc_record_item *item=&l->items[(l->head+l->count)%l->policy.capacity];
    memset(item,0,sizeof *item);
    item->tick=tick; item->sequence=++b->sequence; item->size=(uint8_t)size;
    memcpy(item->data,data,size);
    l->last_sample=tick; l->has_sample=true;
    ++l->count; ++l->accepted;
    if(l->count>l->peak) l->peak=l->count;
    return ZARC_RECORD_OK;
}
/* Strict priority may starve lower classes. Product owner allocates a
 * sufficient drain budget; expiration is independent of draining. */
static inline enum zarc_record_status zarc_record_take(struct zarc_record_buffer *b,
    struct zarc_record_item *out,enum zarc_record_class *type,uint64_t tick)
{
    if(!b || !b->initialized || !out || !type || !zarc_record_advance(b,tick))
        return ZARC_RECORD_INVALID;
    for(size_t i=0;i<ZARC_RECORD_CLASSES;i++) {
        struct zarc_record_lane *l=&b->lane[i];
        if(l->count) {
            *out=l->items[l->head]; *type=(enum zarc_record_class)i;
            zarc_record_pop(l); ++l->taken;
            return ZARC_RECORD_OK;
        }
    }
    return ZARC_RECORD_EMPTY;
}
#endif
