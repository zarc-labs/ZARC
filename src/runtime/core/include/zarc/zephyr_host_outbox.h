/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_HOST_OUTBOX_H
#define ZARC_ZEPHYR_HOST_OUTBOX_H
#include <zephyr/kernel.h>
#include "zarc/native_observation.h"

/* Producer is the serialized local runtime owner. Host transport code runs
 * in another context and receives only copied observations; it must never
 * execute on the producer's call stack or own the local control resources.
 * Storage is preallocated by the selected native message-queue binding.
 * The outbox must be zero-initialized, with an empty queue, before first
 * initialization. Reinitialization of an already bound outbox is refused. */
struct zarc_host_outbox {
    struct k_msgq *queue;
    /* offered counts accounted offer calls, accepted counts observations handed
     * to the queue, dropped counts observations the outbox did not hand to the
     * queue. A queue-full offer and an offer refused at the offered limit are
     * both drops, so dropped is accounted on each; dropped saturates because
     * the refused case cannot also raise offered, and after
     * counter_exhausted is set, accepted + dropped may exceed offered. */
    uint32_t offered, accepted, dropped;
    bool counter_exhausted;
};
static inline enum zarc_result zarc_host_outbox_init(struct zarc_host_outbox *o,struct k_msgq *q)
{
    if (!o || !q) return ZARC_INVALID;
    if (o->queue) return ZARC_CONFLICT;
    struct k_msgq_attrs attrs;
    k_msgq_get_attrs(q,&attrs);
    if (attrs.msg_size!=sizeof(struct zarc_native_observation) || !attrs.max_msgs || attrs.used_msgs)
        return ZARC_INVALID;
    o->queue=q; return ZARC_OK;
}
static inline enum zarc_result zarc_host_outbox_offer(struct zarc_host_outbox *o,
    const struct zarc_native_observation *observation)
{
    if (!o || !o->queue || !observation || zarc_native_observation_validate(observation)!=ZARC_OK)
        return ZARC_INVALID;
    if (o->offered==UINT32_MAX) {
        /* The observation is not delivered, so it is accounted as a drop even
         * though the offered counter has no room left for the offer itself. */
        o->counter_exhausted=true;
        if (o->dropped!=UINT32_MAX) ++o->dropped;
        return ZARC_FULL;
    }
    ++o->offered;
    if (k_msgq_put(o->queue,observation,K_NO_WAIT)!=0) {
        ++o->dropped; return ZARC_FULL;
    }
    ++o->accepted; return ZARC_OK;
}
/* May block only in the separately allocated transport owner. This is
 * dequeue, not remote delivery, acknowledgement or physical-effect proof. */
static inline enum zarc_result zarc_host_outbox_take(const struct zarc_host_outbox *o,
    struct zarc_native_observation *out,k_timeout_t timeout)
{
    if (!o || !o->queue || !out) return ZARC_INVALID;
    return k_msgq_get(o->queue,out,timeout)==0?ZARC_OK:ZARC_UNAVAILABLE;
}
#endif
