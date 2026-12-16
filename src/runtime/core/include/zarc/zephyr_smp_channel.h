/* SPDX-License-Identifier: Apache-2.0 */
/* ZARC-SURFACE: candidate (ZARC-RT-022)
 * No translation unit includes this header and it is not in the installed
 * native SDK set. Held SMP affinity and message-channel adapter awaiting the
 * target configuration, AMP provider and interference campaign; obligations
 * are recorded in
 * docs/design/engineering-services/candidate-implementation-links.json. */
#ifndef ZARC_ZEPHYR_SMP_CHANNEL_H
#define ZARC_ZEPHYR_SMP_CHANNEL_H
#include <zephyr/kernel.h>
#include "zarc/core.h"

/* Selected SMP only. IRQ routing and shared cache/interconnect interference
 * must be independently admitted for the exact board; AMP transport needs
 * its own native provider. The caller owns not-yet-runnable thread storage
 * and must not start any participant until all pins are successful. */
struct zarc_smp_assignment { k_tid_t thread; unsigned cpu; };
static inline enum zarc_result zarc_smp_pin(const struct zarc_smp_assignment *a,
    size_t count,bool irq_and_interference_admitted)
{
    if (!a || !count || count>ZARC_MAX_SERVICES || k_is_in_isr()) return ZARC_INVALID;
    if (!irq_and_interference_admitted) return ZARC_DENIED;
#if defined(CONFIG_SMP) && defined(CONFIG_SCHED_CPU_MASK)
    for (size_t i=0;i<count;++i) {
        if (!a[i].thread || a[i].cpu>=CONFIG_MP_MAX_NUM_CPUS) return ZARC_INVALID;
        for (size_t j=0;j<i;++j) if (a[i].thread==a[j].thread) return ZARC_CONFLICT;
    }
    for (size_t i=0;i<count;++i)
        if (k_thread_cpu_pin(a[i].thread,(int)a[i].cpu)) {
            /* Partial affinity change is possible; refuse the configuration.
             * Never start these threads or infer rollback. */
            return ZARC_UNKNOWN;
        }
    return ZARC_OK;
#else
    return ZARC_UNAVAILABLE;
#endif
}
#define ZARC_SMP_PAYLOAD 32u
struct zarc_smp_message {
    uint64_t sequence;
    uint32_t length;
    uint8_t bytes[ZARC_SMP_PAYLOAD];
};
struct zarc_smp_channel {
    struct k_msgq *queue;
    k_tid_t producer,consumer;
    uint64_t offered,accepted,refused,last_received;
    bool bound;
};
/* A native SMP queue copies fixed-size messages. One producer and one
 * consumer; no shared pointer, blocking send, or implicit remote waits.
 * Cross-CPU synchronization is provided by the native kernel queue. */
static inline enum zarc_result zarc_smp_channel_bind(struct zarc_smp_channel *c,
    struct k_msgq *queue,k_tid_t producer,k_tid_t consumer,bool admitted)
{
    if (!c || !queue || !producer || !consumer || producer==consumer || k_is_in_isr())
        return ZARC_INVALID;
    if (!admitted) return ZARC_DENIED;
    if (c->bound) return ZARC_CONFLICT;
#if !defined(CONFIG_SMP)
    return ZARC_UNAVAILABLE;
#else
    struct k_msgq_attrs attrs;
    k_msgq_get_attrs(queue,&attrs);
    if (!attrs.max_msgs || attrs.used_msgs || attrs.msg_size!=sizeof(struct zarc_smp_message))
        return ZARC_INVALID;
    c->queue=queue; c->producer=producer; c->consumer=consumer; c->bound=true;
    return ZARC_OK;
#endif
}
static inline enum zarc_result zarc_smp_send(struct zarc_smp_channel *c,
    const void *bytes,uint32_t length)
{
    if (!c || !c->bound || !bytes || !length || length>ZARC_SMP_PAYLOAD ||
        k_is_in_isr() || k_current_get()!=c->producer) return ZARC_DENIED;
    if (c->offered==UINT64_MAX) return ZARC_FULL;
    struct zarc_smp_message message={.sequence=++c->offered,.length=length};
    const uint8_t *p=bytes;
    for (uint32_t i=0;i<length;++i) message.bytes[i]=p[i];
    if (k_msgq_put(c->queue,&message,K_NO_WAIT)) { ++c->refused; return ZARC_FULL; }
    ++c->accepted; return ZARC_OK;
}
static inline enum zarc_result zarc_smp_receive(struct zarc_smp_channel *c,
    struct zarc_smp_message *out,uint64_t *missing)
{
    if (!c || !c->bound || !out || !missing || k_is_in_isr() ||
        k_current_get()!=c->consumer) return ZARC_DENIED;
    struct zarc_smp_message message;
    if (k_msgq_get(c->queue,&message,K_NO_WAIT)) return ZARC_UNAVAILABLE;
    if (message.sequence<=c->last_received || !message.length ||
        message.length>ZARC_SMP_PAYLOAD) return ZARC_UNKNOWN;
    *missing=message.sequence-c->last_received-1u;
    c->last_received=message.sequence; *out=message; return ZARC_OK;
}
#endif
