/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_BOUNDED_ISR_H
#define ZARC_ZEPHYR_BOUNDED_ISR_H
#include <zephyr/kernel.h>
#include "zarc/core.h"

/* One exclusively bound native interrupt source, one designated receiver.
 * No driver waits, logging, transport, persistence or heap allocation.
 * The ISR supplies an already acquired fixed-size observation. The
 * handler calls this once per observed event, at most max_items times per
 * invocation. Further source work is deferred/disabled by its driver.
 * The selected hardware must expose pending/overflow evidence separately.
 * All ticks are native monotonic uptime ticks; not a WCET guarantee. */
struct zarc_isr_item { uint64_t sequence,tick; uint32_t value; };
struct zarc_isr_ingress {
    struct k_msgq *queue;
    struct k_spinlock lock;
    k_tid_t receiver;
    uint64_t started,deadline_ticks,sequence,offered,accepted,refused,overruns,max_ticks;
    uint32_t max_items,items;
    bool bound,active,fault;
};
static inline enum zarc_result zarc_isr_bind(struct zarc_isr_ingress *s,
    struct k_msgq *queue,k_tid_t receiver,uint32_t max_items,uint64_t deadline_ticks)
{
    if (!s || !queue || !receiver || !max_items || !deadline_ticks || k_is_in_isr())
        return ZARC_INVALID;
    if (s->bound) return ZARC_CONFLICT;
    struct k_msgq_attrs a;
    k_msgq_get_attrs(queue,&a);
    if (!a.max_msgs || a.used_msgs || a.msg_size!=sizeof(struct zarc_isr_item))
        return ZARC_INVALID;
    s->queue=queue; s->receiver=receiver; s->max_items=max_items;
    s->deadline_ticks=deadline_ticks; s->bound=true; return ZARC_OK;
}
static inline enum zarc_result zarc_isr_begin(struct zarc_isr_ingress *s)
{
    if (!s || !s->bound || !k_is_in_isr()) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&s->lock);
    enum zarc_result r=ZARC_UNAVAILABLE;
    if (!s->active && !s->fault) {
        s->active=true; s->items=0; s->started=(uint64_t)k_uptime_ticks(); r=ZARC_OK;
    }
    k_spin_unlock(&s->lock,key); return r;
}
static inline enum zarc_result zarc_isr_offer(struct zarc_isr_ingress *s,uint32_t value)
{
    if (!s || !s->bound || !k_is_in_isr()) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&s->lock);
    if (!s->active || s->fault) { k_spin_unlock(&s->lock,key); return ZARC_UNAVAILABLE; }
    const uint64_t now=(uint64_t)k_uptime_ticks();
    if (s->offered==UINT64_MAX || s->sequence==UINT64_MAX) {
        s->fault=true; k_spin_unlock(&s->lock,key); return ZARC_FULL;
    }
    ++s->offered;
    if (s->items>=s->max_items || now<s->started || now-s->started>s->deadline_ticks) {
        ++s->refused; ++s->overruns; s->fault=true;
        k_spin_unlock(&s->lock,key); return ZARC_EXPIRED;
    }
    ++s->items;
    struct zarc_isr_item item={++s->sequence,now,value};
    /* Exclusive non-reentrant ISR source: no spinlock spans a kernel
     * scheduling call. The receiver can only dequeue copied values. */
    k_spin_unlock(&s->lock,key);
    const int status=k_msgq_put(s->queue,&item,K_NO_WAIT);
    key=k_spin_lock(&s->lock);
    if (status) { ++s->refused; s->fault=true; }
    else ++s->accepted;
    k_spin_unlock(&s->lock,key);
    return status?ZARC_FULL:ZARC_OK;
}
static inline enum zarc_result zarc_isr_end(struct zarc_isr_ingress *s)
{
    if (!s || !s->bound || !k_is_in_isr()) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&s->lock);
    if (!s->active) { k_spin_unlock(&s->lock,key); return ZARC_CONFLICT; }
    const uint64_t now=(uint64_t)k_uptime_ticks();
    if (now<s->started) s->fault=true;
    else {
        const uint64_t elapsed=now-s->started;
        if (elapsed>s->max_ticks) s->max_ticks=elapsed;
        if (elapsed>s->deadline_ticks) {
            if (s->overruns!=UINT64_MAX) ++s->overruns;
            s->fault=true;
        }
    }
    s->active=false;
    const bool fault=s->fault;
    k_spin_unlock(&s->lock,key);
    return fault?ZARC_UNAVAILABLE:ZARC_OK;
}
static inline enum zarc_result zarc_isr_take(struct zarc_isr_ingress *s,struct zarc_isr_item *out)
{
    if (!s || !s->bound || !out || k_is_in_isr() || s->receiver!=k_current_get())
        return ZARC_DENIED;
    return k_msgq_get(s->queue,out,K_NO_WAIT)==0?ZARC_OK:ZARC_UNAVAILABLE;
}
struct zarc_isr_report {
    uint64_t offered,accepted,refused,overruns,max_ticks;
    bool active,fault;
};
static inline enum zarc_result zarc_isr_snapshot(struct zarc_isr_ingress *s,
    struct zarc_isr_report *out)
{
    if (!s || !s->bound || !out) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&s->lock);
    *out=(struct zarc_isr_report){s->offered,s->accepted,s->refused,s->overruns,
        s->max_ticks,s->active,s->fault};
    k_spin_unlock(&s->lock,key);
    return ZARC_OK;
}
#endif
