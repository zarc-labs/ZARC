/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_ZBUS_OBSERVATION_H
#define ZARC_ZEPHYR_ZBUS_OBSERVATION_H
#include <zephyr/kernel.h>
#include <zephyr/zbus/zbus.h>
#include "zarc/core.h"

/* A selected local channel exclusively owned by one publisher. Every
 * registered observer and its synchronous/asynchronous execution context
 * must be independently reviewed. A finite zbus timeout does not preempt
 * a synchronous listener that fails to return. No remote or persistent I/O. */
struct zarc_zbus_binding {
    const struct zbus_channel *channel;
    k_tid_t publisher;
    size_t message_size;
    uint32_t wait_ticks;
    uint64_t max_execution_ticks,attempted,published,failed,max_elapsed;
    int last_status;
    bool bound,fault;
    struct k_spinlock lock;
    uint64_t active_since;
    bool active;
};
static inline enum zarc_result zarc_zbus_bind(struct zarc_zbus_binding *b,
    const struct zbus_channel *channel,size_t message_size,uint32_t wait_ticks,
    uint64_t max_execution_ticks,bool all_observers_admitted)
{
    if (!b || !channel || !message_size || message_size!=zbus_chan_msg_size(channel) ||
        wait_ticks>=INT32_MAX || !max_execution_ticks || k_is_in_isr()) return ZARC_INVALID;
    if (!all_observers_admitted) return ZARC_DENIED;
    if (b->bound) return ZARC_CONFLICT;
    b->channel=channel; b->publisher=k_current_get(); b->message_size=message_size;
    b->wait_ticks=wait_ticks; b->max_execution_ticks=max_execution_ticks;
    b->bound=true; return ZARC_OK;
}
static inline enum zarc_result zarc_zbus_publish(struct zarc_zbus_binding *b,
    const void *message,size_t size)
{
    if (!b || !b->bound || !message || size!=b->message_size ||
        k_is_in_isr() || k_current_get()!=b->publisher) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&b->lock);
    if (b->fault || b->active || b->attempted==UINT64_MAX) {
        k_spin_unlock(&b->lock,key); return ZARC_UNAVAILABLE;
    }
    ++b->attempted;
    const uint64_t begin=(uint64_t)k_uptime_ticks();
    b->active=true; b->active_since=begin;
    k_spin_unlock(&b->lock,key);
    const int status=zbus_chan_pub(b->channel,message,K_TICKS(b->wait_ticks));
    const uint64_t end=(uint64_t)k_uptime_ticks();
    key=k_spin_lock(&b->lock);
    b->active=false; b->last_status=status;
    if (b->last_status) ++b->failed; else ++b->published;
    if (end<begin) b->fault=true;
    else {
        const uint64_t elapsed=end-begin;
        if (elapsed>b->max_elapsed) b->max_elapsed=elapsed;
        if (elapsed>b->max_execution_ticks) b->fault=true;
    }
    /* Even a failed notification may follow a channel update or a partial
     * observer delivery. Never automatically retry a publication. */
    enum zarc_result result=b->fault?ZARC_UNKNOWN:b->last_status?ZARC_UNAVAILABLE:ZARC_OK;
    k_spin_unlock(&b->lock,key); return result;
}
/* Independent native monitor, not the publishing thread. Detect an active
 * publish that has exceeded its allocation even if its listener never
 * returns. Fault stays latched; no unsafe retry or callback preemption. */
static inline enum zarc_result zarc_zbus_supervise(struct zarc_zbus_binding *b)
{
    if (!b || !b->bound || (!k_is_in_isr() && k_current_get()==b->publisher))
        return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&b->lock);
    const uint64_t now=(uint64_t)k_uptime_ticks();
    if (b->active && (now<b->active_since || now-b->active_since>b->max_execution_ticks))
        b->fault=true;
    const bool fault=b->fault;
    k_spin_unlock(&b->lock,key);
    return fault?ZARC_UNAVAILABLE:ZARC_OK;
}
struct zarc_zbus_observer_probe {
    struct k_spinlock lock;
    uint64_t begin,max_ticks,budget,completed;
    k_tid_t expected_thread;
    bool expected_isr,active,fault;
};
static inline enum zarc_result zarc_zbus_observer_begin(struct zarc_zbus_observer_probe *p)
{
    if (!p || !p->budget || (!p->expected_isr && !p->expected_thread)) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    if (p->active || p->fault || k_is_in_isr()!=p->expected_isr ||
        (!p->expected_isr && k_current_get()!=p->expected_thread)) {
        p->fault=true; k_spin_unlock(&p->lock,key); return ZARC_DENIED;
    }
    p->begin=(uint64_t)k_uptime_ticks(); p->active=true;
    k_spin_unlock(&p->lock,key); return ZARC_OK;
}
static inline enum zarc_result zarc_zbus_observer_end(struct zarc_zbus_observer_probe *p)
{
    if (!p) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    if (!p->active || k_is_in_isr()!=p->expected_isr ||
        (!p->expected_isr && k_current_get()!=p->expected_thread)) {
        p->fault=true; k_spin_unlock(&p->lock,key); return ZARC_DENIED;
    }
    const uint64_t now=(uint64_t)k_uptime_ticks();
    p->active=false;
    if (now<p->begin || p->completed==UINT64_MAX) p->fault=true;
    else {
        ++p->completed;
        const uint64_t elapsed=now-p->begin;
        if (elapsed>p->max_ticks) p->max_ticks=elapsed;
        if (elapsed>p->budget) p->fault=true;
    }
    const bool fault=p->fault;
    k_spin_unlock(&p->lock,key); return fault?ZARC_UNAVAILABLE:ZARC_OK;
}
/* Independent observer supervision. The selected supervisor must run at
 * an allocated priority and interval even when the observer stalls. */
static inline enum zarc_result zarc_zbus_observer_supervise(struct zarc_zbus_observer_probe *p)
{
    if (!p || !p->budget || (!k_is_in_isr() &&
        !p->expected_isr && p->expected_thread==k_current_get())) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    const uint64_t now=(uint64_t)k_uptime_ticks();
    if (p->active && (now<p->begin || now-p->begin>p->budget)) p->fault=true;
    const bool fault=p->fault;
    k_spin_unlock(&p->lock,key);
    return fault?ZARC_UNAVAILABLE:ZARC_OK;
}
#endif
