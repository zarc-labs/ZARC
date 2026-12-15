/* SPDX-License-Identifier: Apache-2.0 */
/* ZARC-SURFACE: candidate (ZARC-RT-024)
 * No translation unit includes this header and it is not in the installed
 * native SDK set. Held synchronized capture adapter awaiting the hardware
 * timestamp provider and calibrated timing; obligations are recorded in
 * docs/design/engineering-services/candidate-implementation-links.json. */
#ifndef ZARC_ZEPHYR_TRIGGER_CAPTURE_H
#define ZARC_ZEPHYR_TRIGGER_CAPTURE_H
#include <zephyr/kernel.h>
#include "zarc/trigger_observation.h"

/* Hardware-specific capture/compare driver remains the timestamp provider.
 * Bind before registering the producer ISR; storage remains valid until
 * IRQ and task are synchronized. Never synthesize a hardware timestamp
 * from the callback's entry tick. One selected consumer thread. */
struct zarc_zephyr_trigger {
    struct k_spinlock lock;
    struct zarc_trigger_queue queue;
    k_tid_t consumer;
    bool bound,hardware_overrun;
};
static inline enum zarc_result zarc_zephyr_trigger_bind(struct zarc_zephyr_trigger *t,
    uint32_t epoch,uint32_t clock_id,uint64_t accuracy_ns,bool hardware_admitted)
{
    if (!t || k_is_in_isr()) return ZARC_INVALID;
    if (!hardware_admitted) return ZARC_DENIED;
    if (t->bound) return ZARC_CONFLICT;
    enum zarc_result r=zarc_trigger_init(&t->queue,epoch,clock_id,accuracy_ns);
    if (r==ZARC_OK) { t->consumer=k_current_get(); t->bound=true; }
    return r;
}
static inline enum zarc_result zarc_zephyr_trigger_capture(struct zarc_zephyr_trigger *t,
    const struct zarc_trigger_sample *sample,bool hardware_overrun)
{
    if (!t || !t->bound || !sample || !k_is_in_isr()) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&t->lock);
    if (hardware_overrun) t->hardware_overrun=true;
    enum zarc_result r=zarc_trigger_capture(&t->queue,sample);
    if (r==ZARC_OK && t->hardware_overrun) r=ZARC_UNKNOWN;
    k_spin_unlock(&t->lock,key); return r;
}
static inline enum zarc_result zarc_zephyr_trigger_read(struct zarc_zephyr_trigger *t,
    uint32_t epoch,uint32_t clock_id,uint64_t now_ns,struct zarc_trigger_reading *out)
{
    if (!t || !t->bound || !out || k_is_in_isr() || k_current_get()!=t->consumer)
        return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&t->lock);
    enum zarc_result r=zarc_trigger_read(&t->queue,epoch,clock_id,now_ns,out);
    if (r==ZARC_OK && t->hardware_overrun) { out->overrun=true; r=ZARC_UNKNOWN; }
    k_spin_unlock(&t->lock,key); return r;
}
#endif
