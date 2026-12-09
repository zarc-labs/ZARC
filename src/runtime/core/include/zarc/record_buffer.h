/* SPDX-License-Identifier: MIT */
#ifndef ZARC_RECORD_BUFFER_H
#define ZARC_RECORD_BUFFER_H
#include "zarc/native_records.h"

/* Static record-buffer fixture. It shares the wire-visible class codes and the
 * ZARC_RECORD_CLASSES/ZARC_RECORD_SLOTS bounds of zarc/native_records.h, but
 * not its policies or lanes, which are named apart so both headers can be
 * included in one translation unit.
 * Single serialized owner; no allocation, lock, callback, or I/O on offer.
 * Distinct fault/trace/log/telemetry partitions. Consumer owns returned copy.
 * Platform must allocate producer execution and any synchronization. */
#define ZARC_RECORD_BYTES 32u
enum zarc_record_status { ZARC_RECORD_OK = 0, ZARC_RECORD_FULL = 1, ZARC_RECORD_SAMPLED = 2,
    ZARC_RECORD_EMPTY = 3, ZARC_RECORD_INVALID = 4, ZARC_RECORD_EXHAUSTED = 5 };
_Static_assert(ZARC_RECORD_OK == 0 && ZARC_RECORD_FULL == 1 && ZARC_RECORD_SAMPLED == 2 &&
    ZARC_RECORD_EMPTY == 3 && ZARC_RECORD_INVALID == 4 && ZARC_RECORD_EXHAUSTED == 5,
    "record status codes are caller-visible and must not shift");
struct zarc_record_buffer_policy { uint8_t capacity; uint32_t sample_ticks, retention_ticks; };
struct zarc_record_item { uint64_t tick, sequence; uint8_t size; uint8_t data[ZARC_RECORD_BYTES]; };
struct zarc_record_buffer_lane {
    struct zarc_record_buffer_policy policy;
    struct zarc_record_item items[ZARC_RECORD_SLOTS];
    uint8_t head, count, peak;
    uint64_t offered, accepted, full, sampled, expired, taken, last_sample;
    bool has_sample;
};
struct zarc_record_buffer {
    struct zarc_record_buffer_lane lane[ZARC_RECORD_CLASSES];
    uint64_t tick, sequence;
    bool initialized;
};
/* Initialization resets the entire buffer, so it is only legal on storage
 * that holds no evidence. Before reinitializing, the owner must shut down its
 * producers, drain every lane, copy out the pending records together with all
 * offered, accepted, full, sampled, expired, taken and peak accounting, and
 * record that evidence where it can be reviewed. Reinitialization then
 * discards those records, sequence identities and counters without a trace;
 * an inherited buffer is never proof of what an earlier run captured. */
static inline bool zarc_record_init(struct zarc_record_buffer *b,
    const struct zarc_record_buffer_policy p[ZARC_RECORD_CLASSES])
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
static inline void zarc_record_pop(struct zarc_record_buffer_lane *l)
{
    l->head=(uint8_t)((l->head+1u)%l->policy.capacity);
    --l->count;
}
static inline bool zarc_record_advance(struct zarc_record_buffer *b,uint64_t tick)
{
    if (!b || !b->initialized || tick<b->tick) return false;
    b->tick=tick;
    for (size_t i=0;i<ZARC_RECORD_CLASSES;i++) {
        struct zarc_record_buffer_lane *l=&b->lane[i];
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
    struct zarc_record_buffer_lane *l=&b->lane[type];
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
/* Strict class priority: class 0 is drained before class 1 and so on. There
 * is no fairness or maximum-wait guarantee for lower-priority classes, so a
 * persistent higher-priority load delays or expires them. That loss is
 * counted as expired, not silently dropped, but the retention consequence is
 * a workload property: the selected combination of capacity, retention_ticks
 * and per-class rates must be evaluated against the expected fault and trace
 * load before the buffer is treated as sufficient. */
static inline enum zarc_record_status zarc_record_take(struct zarc_record_buffer *b,
    struct zarc_record_item *out,enum zarc_record_class *type,uint64_t tick)
{
    if(!b || !b->initialized || !out || !type || !zarc_record_advance(b,tick))
        return ZARC_RECORD_INVALID;
    for(size_t i=0;i<ZARC_RECORD_CLASSES;i++) {
        struct zarc_record_buffer_lane *l=&b->lane[i];
        if(l->count) {
            *out=l->items[l->head]; *type=(enum zarc_record_class)i;
            zarc_record_pop(l); ++l->taken;
            return ZARC_RECORD_OK;
        }
    }
    return ZARC_RECORD_EMPTY;
}
#endif
