/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_RT_MEMORY_MAP_H
#define ZARC_RT_MEMORY_MAP_H
#include "zarc/rt_measurement.h"

#define ZARC_RT_MEMORY_REGIONS 64u
enum zarc_rt_memory_space { ZARC_RT_FLASH,ZARC_RT_RAM,ZARC_RT_MEMORY_SPACES };
enum zarc_rt_memory_kind { ZARC_RT_SECTION,ZARC_RT_RESERVED,ZARC_RT_STACK_REGION,
    ZARC_RT_POOL_REGION,ZARC_RT_HEAP_REGION };
/* The approved linker/map inventory partitions occupied physical bytes.
 * Represent a pool or stack either as its own region or by partitioning
 * the containing section, never as a duplicate overlapping reservation.
 * For a flash load image and its RAM destination use distinct spaces.
 * Addresses are byte addresses in the declared physical budget. */
struct zarc_rt_memory_region {
    uint32_t id;
    enum zarc_rt_memory_space space;
    enum zarc_rt_memory_kind kind;
    uint64_t address,bytes;
};
struct zarc_rt_memory_plan {
    uint32_t configuration,image;
    uint64_t map_evidence,inventory_evidence;
    uint64_t budget[ZARC_RT_MEMORY_SPACES];
    size_t count;
    struct zarc_rt_memory_region regions[ZARC_RT_MEMORY_REGIONS];
};
struct zarc_rt_memory_watermark {
    uint32_t region;
    uint64_t reserved,peak,evidence;
};
struct zarc_rt_memory_report {
    uint64_t budget[ZARC_RT_MEMORY_SPACES],used[ZARC_RT_MEMORY_SPACES],
        free_bytes[ZARC_RT_MEMORY_SPACES];
    size_t required_watermarks,observed_watermarks;
    bool complete,headroom_met;
};
static inline enum zarc_result zarc_rt_memory_reconcile(const struct zarc_rt_memory_plan *p,
    const struct zarc_rt_memory_watermark *watermarks,size_t count,
    bool exact_inventory_approved,struct zarc_rt_memory_report *out)
{
    if (!p || !out || !p->configuration || !p->image || !p->map_evidence ||
        !p->inventory_evidence || !p->count || p->count>ZARC_RT_MEMORY_REGIONS ||
        count>ZARC_RT_MEMORY_REGIONS || (count && !watermarks) ||
        !p->budget[ZARC_RT_FLASH] || !p->budget[ZARC_RT_RAM]) return ZARC_INVALID;
    if (!exact_inventory_approved) return ZARC_DENIED;
    struct zarc_rt_memory_report r={0};
    for (unsigned s=0;s<ZARC_RT_MEMORY_SPACES;++s) r.budget[s]=p->budget[s];
    uint64_t seen=0;
    bool exceeded=false;
    for (size_t i=0;i<p->count;++i) {
        const struct zarc_rt_memory_region *a=&p->regions[i];
        if (!a->id || (unsigned)a->space>=ZARC_RT_MEMORY_SPACES ||
            (unsigned)a->kind>ZARC_RT_HEAP_REGION || !a->bytes ||
            a->bytes>UINT64_MAX-a->address ||
            (a->kind>=ZARC_RT_STACK_REGION && a->space!=ZARC_RT_RAM))
            return ZARC_INVALID;
        for (size_t j=0;j<i;++j) {
            const struct zarc_rt_memory_region *b=&p->regions[j];
            if (a->id==b->id || (a->space==b->space &&
                a->address<b->address+b->bytes && b->address<a->address+a->bytes))
                return ZARC_CONFLICT;
        }
        if (a->bytes>UINT64_MAX-r.used[a->space]) return ZARC_FULL;
        r.used[a->space]+=a->bytes;
        if (a->kind<ZARC_RT_STACK_REGION) continue;
        ++r.required_watermarks;
        size_t j=0;
        while (j<count && watermarks[j].region!=a->id) ++j;
        if (j==count) continue;
        const struct zarc_rt_memory_watermark *w=&watermarks[j];
        if ((seen&(UINT64_C(1)<<j)) || !w->evidence || w->reserved!=a->bytes)
            return ZARC_INVALID;
        seen|=UINT64_C(1)<<j;
        ++r.observed_watermarks;
        if (w->peak>w->reserved) exceeded=true;
    }
    if (r.observed_watermarks!=count) return ZARC_CONFLICT;
    r.complete=r.required_watermarks==r.observed_watermarks;
    r.headroom_met=!exceeded;
    for (unsigned s=0;s<ZARC_RT_MEMORY_SPACES;++s) {
        if (r.used[s]>r.budget[s]) { r.headroom_met=false; continue; }
        r.free_bytes[s]=r.budget[s]-r.used[s];
        if (zarc_rt_headroom(r.budget[s],r.used[s])!=ZARC_OK) r.headroom_met=false;
    }
    *out=r;
    return r.complete && r.headroom_met?ZARC_OK:ZARC_UNAVAILABLE;
}
#endif
