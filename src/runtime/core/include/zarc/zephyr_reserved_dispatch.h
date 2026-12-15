/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_RESERVED_DISPATCH_H
#define ZARC_ZEPHYR_RESERVED_DISPATCH_H
#include <zephyr/kernel.h>
#include "zarc/core.h"

#define ZARC_RESERVED_PAYLOAD 32u
enum zarc_reserved_class { ZARC_RESERVED_CORE, ZARC_RESERVED_BULK };
struct zarc_reserved_packet {
    uint32_t sequence,length;
    uint8_t bytes[ZARC_RESERVED_PAYLOAD];
};
struct zarc_reserved_channel {
    struct k_msgq *ingress,*egress;
    k_tid_t producer,worker,receiver;
    uint32_t max_payload;
};
struct zarc_reserved_dispatch {
    struct zarc_reserved_channel channels[2];
    bool admitted;
};

/* Admission is a trusted composition operation before starting the workers.
 * The native preemptible core worker must have strictly higher priority than
 * the bulk worker. Four distinct native queues protect ingress and egress;
 * they must not alias a shared driver buffer. No additional scheduler. */
static inline enum zarc_result zarc_reserved_admit(
    struct zarc_reserved_dispatch *dispatch,const struct zarc_reserved_channel *core,
    const struct zarc_reserved_channel *bulk)
{
    if (!dispatch || !core || !bulk || dispatch->admitted ||
        !core->worker || !bulk->worker || core->worker==bulk->worker ||
        !core->producer || !bulk->producer || core->producer==bulk->producer ||
        !core->receiver || !bulk->receiver || core->receiver==bulk->receiver)
        return ZARC_INVALID;
    int cp=k_thread_priority_get(core->worker),bp=k_thread_priority_get(bulk->worker);
    if (cp<0 || bp<0 || cp>=bp) return ZARC_DENIED;
    struct k_msgq *queues[]={core->ingress,core->egress,bulk->ingress,bulk->egress};
    for (size_t i=0;i<4;++i) {
        if (!queues[i]) return ZARC_INVALID;
        struct k_msgq_attrs attrs;
        k_msgq_get_attrs(queues[i],&attrs);
        if (!attrs.max_msgs || attrs.msg_size!=sizeof(struct zarc_reserved_packet))
            return ZARC_INVALID;
        if (attrs.used_msgs) return ZARC_CONFLICT;
        for (size_t j=0;j<i;++j)
            if (queues[i]==queues[j]) return ZARC_CONFLICT;
    }
    if (!core->max_payload || core->max_payload>ZARC_RESERVED_PAYLOAD ||
        !bulk->max_payload || bulk->max_payload>ZARC_RESERVED_PAYLOAD)
        return ZARC_INVALID;
    dispatch->channels[0]=*core;
    dispatch->channels[1]=*bulk;
    dispatch->admitted=true;
    return ZARC_OK;
}
static inline const struct zarc_reserved_channel *zarc_reserved_channel_get(
    const struct zarc_reserved_dispatch *dispatch,enum zarc_reserved_class cls)
{
    if (!dispatch || !dispatch->admitted ||
        (cls!=ZARC_RESERVED_CORE && cls!=ZARC_RESERVED_BULK)) return NULL;
    return &dispatch->channels[(unsigned)cls];
}
static inline enum zarc_result zarc_reserved_submit(
    const struct zarc_reserved_dispatch *dispatch,enum zarc_reserved_class cls,
    const struct zarc_reserved_packet *packet)
{
    const struct zarc_reserved_channel *channel=zarc_reserved_channel_get(dispatch,cls);
    if (!channel || !packet || !packet->sequence || !packet->length ||
        packet->length>channel->max_payload) return ZARC_INVALID;
    if (k_is_in_isr() || k_current_get()!=channel->producer) return ZARC_DENIED;
    return k_msgq_put(channel->ingress,packet,K_NO_WAIT)==0 ? ZARC_OK : ZARC_FULL;
}
static inline enum zarc_result zarc_reserved_take(
    const struct zarc_reserved_dispatch *dispatch,enum zarc_reserved_class cls,
    struct zarc_reserved_packet *packet,k_timeout_t timeout)
{
    const struct zarc_reserved_channel *channel=zarc_reserved_channel_get(dispatch,cls);
    if (!channel || !packet) return ZARC_INVALID;
    if (k_is_in_isr() || k_current_get()!=channel->worker) return ZARC_DENIED;
    /* Refuse a changed native priority allocation. Trusted configuration
     * must prohibit unreviewed changes and account for other preemptors. */
    if (k_thread_priority_get(dispatch->channels[0].worker)<0 ||
        k_thread_priority_get(dispatch->channels[0].worker)>=
            k_thread_priority_get(dispatch->channels[1].worker)) return ZARC_UNAVAILABLE;
    return k_msgq_get(channel->ingress,packet,timeout)==0 ? ZARC_OK : ZARC_UNAVAILABLE;
}
static inline enum zarc_result zarc_reserved_publish(
    const struct zarc_reserved_dispatch *dispatch,enum zarc_reserved_class cls,
    const struct zarc_reserved_packet *packet)
{
    const struct zarc_reserved_channel *channel=zarc_reserved_channel_get(dispatch,cls);
    if (!channel || !packet || !packet->sequence || !packet->length ||
        packet->length>channel->max_payload) return ZARC_INVALID;
    if (k_is_in_isr() || k_current_get()!=channel->worker) return ZARC_DENIED;
    /* The worker cannot block on communication backpressure. */
    return k_msgq_put(channel->egress,packet,K_NO_WAIT)==0 ? ZARC_OK : ZARC_FULL;
}
static inline enum zarc_result zarc_reserved_receive(
    const struct zarc_reserved_dispatch *dispatch,enum zarc_reserved_class cls,
    struct zarc_reserved_packet *packet,k_timeout_t timeout)
{
    const struct zarc_reserved_channel *channel=zarc_reserved_channel_get(dispatch,cls);
    if (!channel || !packet) return ZARC_INVALID;
    if (k_is_in_isr() || k_current_get()!=channel->receiver) return ZARC_DENIED;
    return k_msgq_get(channel->egress,packet,timeout)==0 ? ZARC_OK : ZARC_UNAVAILABLE;
}
#endif
