/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_RANKED_LOCK_H
#define ZARC_ZEPHYR_RANKED_LOCK_H
#include <zephyr/kernel.h>
#include "zarc/core.h"

/* Stable storage, selected thread-context shared-memory operations only.
 * Zephyr's mutex priority inheritance is required without a configured
 * priority ceiling. All clients must use this wrapper and one scope per
 * thread; do not change priorities or acquire raw locks behind it.
 * No remote, device I/O, persistence or unallocated wait while held.
 * Observations cannot preempt a stalled lock owner. Independent timing
 * supervision and the approved contention analysis remain necessary. */
#define ZARC_LOCK_DEPTH 8u
struct zarc_ranked_lock {
    struct k_mutex mutex;
    uint32_t rank, wait_ticks, hold_ticks;
    uint64_t acquisitions, refusals, max_wait, max_hold;
    bool bound,fault;
};
struct zarc_lock_scope {
    k_tid_t owner;
    unsigned depth;
    struct zarc_ranked_lock *held[ZARC_LOCK_DEPTH];
    uint64_t acquired[ZARC_LOCK_DEPTH];
};
static inline enum zarc_result zarc_ranked_lock_init(struct zarc_ranked_lock *l,
    uint32_t rank,uint32_t wait_ticks,uint32_t hold_ticks)
{
    if (!l || !rank || !hold_ticks || wait_ticks>=INT32_MAX ||
        hold_ticks>=INT32_MAX || k_is_in_isr()) return ZARC_INVALID;
    if (l->bound) return ZARC_CONFLICT;
/* Zephyr uses smaller numeric priorities for higher urgency. A ceiling
 * at or above the highest supported thread priority does not limit inheritance. */
#if defined(CONFIG_PRIORITY_CEILING) && CONFIG_PRIORITY_CEILING > K_HIGHEST_THREAD_PRIO
    return ZARC_UNAVAILABLE;
#else
    if (k_mutex_init(&l->mutex)) return ZARC_UNAVAILABLE;
    l->rank=rank; l->wait_ticks=wait_ticks; l->hold_ticks=hold_ticks;
    l->bound=true; return ZARC_OK;
#endif
}
static inline enum zarc_result zarc_lock_scope_init(struct zarc_lock_scope *s)
{
    if (!s || k_is_in_isr()) return ZARC_INVALID;
    if (s->owner) return ZARC_CONFLICT;
    s->owner=k_current_get(); return ZARC_OK;
}
static inline enum zarc_result zarc_ranked_lock_take(struct zarc_lock_scope *s,
    struct zarc_ranked_lock *l)
{
    if (!s || !l || !l->bound || k_is_in_isr() || s->owner!=k_current_get())
        return ZARC_DENIED;
    if (s->depth>=ZARC_LOCK_DEPTH) return ZARC_FULL;
    if (s->depth && s->held[s->depth-1u]->rank>=l->rank) return ZARC_CONFLICT;
    const uint64_t begin=(uint64_t)k_uptime_ticks();
    const int status=k_mutex_lock(&l->mutex,K_TICKS(l->wait_ticks));
    if (status) return ZARC_UNAVAILABLE;
    const uint64_t end=(uint64_t)k_uptime_ticks();
    if (end<begin || end-begin>l->wait_ticks || l->fault ||
        l->acquisitions==UINT64_MAX) {
        l->fault=true;
        if (l->refusals!=UINT64_MAX) ++l->refusals;
        (void)k_mutex_unlock(&l->mutex);
        return ZARC_UNAVAILABLE;
    }
    const uint64_t wait=end-begin;
    if (wait>l->max_wait) l->max_wait=wait;
    ++l->acquisitions;
    s->held[s->depth]=l; s->acquired[s->depth++]=end;
    return ZARC_OK;
}
static inline enum zarc_result zarc_ranked_lock_release(struct zarc_lock_scope *s,
    struct zarc_ranked_lock *l)
{
    if (!s || !l || k_is_in_isr() || s->owner!=k_current_get()) return ZARC_DENIED;
    if (!s->depth || s->held[s->depth-1u]!=l) return ZARC_CONFLICT;
    const uint64_t now=(uint64_t)k_uptime_ticks(),begin=s->acquired[s->depth-1u];
    if (now<begin) l->fault=true;
    else {
        const uint64_t held=now-begin;
        if (held>l->max_hold) l->max_hold=held;
        if (held>l->hold_ticks) l->fault=true;
    }
    const bool fault=l->fault;
    /* Always release even on measured overrun. Retain the fault under the
     * native mutex and refuse future acquisitions of this lock. */
    if (k_mutex_unlock(&l->mutex)) return ZARC_UNAVAILABLE;
    --s->depth; s->held[s->depth]=NULL;
    return fault?ZARC_EXPIRED:ZARC_OK;
}
static inline bool zarc_ranked_external_wait_allowed(const struct zarc_lock_scope *s)
{
    return s && !k_is_in_isr() && s->owner==k_current_get() && !s->depth;
}
#endif
