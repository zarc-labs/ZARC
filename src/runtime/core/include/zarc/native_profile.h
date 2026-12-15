/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_PROFILE_H
#define ZARC_NATIVE_PROFILE_H
#include "zarc/core.h"

/* Independently select the instrumentation at compilation with
 * -DZARC_PROFILE_ENABLED=1. The disabled macros do not evaluate their
 * arguments, allocate trace storage, or call a clock/collection provider.
 * Functional workload is unchanged. Single serialized producer; call
 * drain outside the critical path. No dynamic allocation or I/O in probes. */
#ifndef ZARC_PROFILE_ENABLED
#define ZARC_PROFILE_ENABLED 0
#endif
#if ZARC_PROFILE_ENABLED != 0 && ZARC_PROFILE_ENABLED != 1
#error "ZARC_PROFILE_ENABLED must be 0 or 1"
#endif
#define ZARC_PROFILE_CAPACITY 32u
struct zarc_profile_event { uint64_t ordinal,begin,end; uint32_t tag; };
struct zarc_native_profile {
    struct zarc_profile_event rows[ZARC_PROFILE_CAPACITY];
    uint64_t last,begin,offered,recorded,dropped,collected,bytes,max_elapsed;
    uint32_t tag;
    unsigned head,count,high_water;
    bool active,fault;
};
static inline enum zarc_result zarc_profile_begin(struct zarc_native_profile *p,
    uint32_t tag,uint64_t tick)
{
    if (!p || !tag) return ZARC_INVALID;
    if (p->active || tick<p->last || p->offered==UINT64_MAX) {
        p->fault=true; return ZARC_UNAVAILABLE;
    }
    ++p->offered; p->active=true; p->begin=tick; p->last=tick; p->tag=tag;
    return ZARC_OK;
}
static inline enum zarc_result zarc_profile_end(struct zarc_native_profile *p,uint64_t tick)
{
    if (!p) return ZARC_INVALID;
    if (!p->active) { p->fault=true; return ZARC_CONFLICT; }
    p->active=false;
    if (tick<p->begin) { ++p->dropped; p->fault=true; return ZARC_UNAVAILABLE; }
    p->last=tick;
    if (tick-p->begin>p->max_elapsed) p->max_elapsed=tick-p->begin;
    if (p->count==ZARC_PROFILE_CAPACITY) {
        ++p->dropped; p->fault=true; return ZARC_FULL;
    }
    unsigned index=(p->head+p->count)%ZARC_PROFILE_CAPACITY;
    const struct zarc_profile_event row={p->offered,p->begin,tick,p->tag};
    p->rows[index]=row;
    ++p->recorded;
    if (++p->count>p->high_water) p->high_water=p->count;
    return ZARC_OK;
}
/* Collector receives exact native row, then records actual serialized
 * bytes accepted by its sink via commit. A refused sink retains the row.
 * Native storage size is not assumed to be wire bandwidth. */
static inline const struct zarc_profile_event *zarc_profile_peek(const struct zarc_native_profile *p)
{
    return p && p->count?&p->rows[p->head]:NULL;
}
static inline enum zarc_result zarc_profile_commit(struct zarc_native_profile *p,
    uint64_t ordinal,uint64_t actual_bytes)
{
    const struct zarc_profile_event *row=zarc_profile_peek(p);
    if (!row || row->ordinal!=ordinal || !actual_bytes) return ZARC_INVALID;
    if (actual_bytes>UINT64_MAX-p->bytes) { p->fault=true; return ZARC_FULL; }
    p->bytes+=actual_bytes; ++p->collected;
    p->head=(p->head+1u)%ZARC_PROFILE_CAPACITY; --p->count;
    return ZARC_OK;
}
#if ZARC_PROFILE_ENABLED
#define ZARC_PROFILE_DECLARE(name) struct zarc_native_profile name={0}
#define ZARC_PROFILE_BEGIN(p,tag,tick) zarc_profile_begin(&(p),(tag),(tick))
#define ZARC_PROFILE_END(p,tick) zarc_profile_end(&(p),(tick))
#else
#define ZARC_PROFILE_DECLARE(name) enum { name##_disabled=1 }
#define ZARC_PROFILE_BEGIN(p,tag,tick) ZARC_OK
#define ZARC_PROFILE_END(p,tick) ZARC_OK
#endif
#endif
