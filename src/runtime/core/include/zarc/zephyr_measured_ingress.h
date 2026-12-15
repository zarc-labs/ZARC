/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_MEASURED_INGRESS_H
#define ZARC_ZEPHYR_MEASURED_INGRESS_H
#include <zephyr/sys/atomic.h>
#include "zarc/zephyr_bounded_ingress.h"

/* Opt-in laboratory thread-context ingress. All queue and slab access
 * must go through this binding after admission; no direct access, purge,
 * blocking receiver, ISR producer or alternate binding may share it.
 * A nonwaiting mutex serializes native operations and snapshots without
 * holding an application spinlock across kernel scheduling operations.
 * Contention invalidates the campaign rather than hiding a lost sample.
 * Submit/take return the native queue outcome even if subsequent evidence
 * reconciliation fails. Never retry a successful native operation solely
 * because the independently read occupancy evidence is invalid.
 * Storage and mutex overhead require explicit target allocation. */
struct zarc_measured_ingress {
    const struct zarc_zephyr_ingress *ingress;
    struct k_mutex lock;
    atomic_t fault;
    uint32_t epoch,capacity,current,peak;
    uint64_t accepted,consumed,refused;
};
struct zarc_ingress_occupancy {
    uint64_t tick,accepted,consumed,refused;
    uint32_t epoch,capacity,current,peak;
    bool valid;
};
static inline enum zarc_result zarc_measured_ingress_init(
    struct zarc_measured_ingress *m,const struct zarc_zephyr_ingress *ingress,uint32_t epoch)
{
    if (!m || !ingress || !ingress->queue || !ingress->slab || !epoch ||
        k_is_in_isr() || m->ingress) return ZARC_INVALID;
    struct k_msgq_attrs attrs;
    k_msgq_get_attrs(ingress->queue,&attrs);
    if (!attrs.max_msgs || attrs.msg_size!=sizeof(void *) || attrs.used_msgs ||
        k_mem_slab_num_used_get(ingress->slab)!=0) return ZARC_INVALID;
    if (k_mutex_init(&m->lock)!=0) return ZARC_UNAVAILABLE;
    m->epoch=epoch; m->capacity=attrs.max_msgs;
    m->current=0; m->peak=0; m->accepted=0; m->consumed=0; m->refused=0;
    atomic_clear(&m->fault);
    m->ingress=ingress;
    return ZARC_OK;
}
static inline bool zarc_measured_ingress_lock(struct zarc_measured_ingress *m)
{
    if (k_is_in_isr() || k_mutex_lock(&m->lock,K_NO_WAIT)!=0) {
        atomic_set(&m->fault,1);
        return false;
    }
    return true;
}
static inline bool zarc_measured_ingress_matches(struct zarc_measured_ingress *m)
{
    struct k_msgq_attrs attrs;
    k_msgq_get_attrs(m->ingress->queue,&attrs);
    if (attrs.max_msgs!=m->capacity || attrs.used_msgs!=m->current ||
        k_mem_slab_num_used_get(m->ingress->slab)!=m->current) {
        atomic_set(&m->fault,1);
        return false;
    }
    return true;
}
static inline void zarc_measured_ingress_increment(struct zarc_measured_ingress *m,uint64_t *counter)
{
    if (*counter==UINT64_MAX) atomic_set(&m->fault,1);
    else ++*counter;
}
static inline enum zarc_result zarc_measured_ingress_submit(
    struct zarc_measured_ingress *m,uint32_t sequence,const void *bytes,size_t length)
{
    if (!m || !m->ingress || !sequence || !bytes || !length || length>ZARC_INGRESS_BYTES)
        return ZARC_INVALID;
    if (!zarc_measured_ingress_lock(m)) return ZARC_UNAVAILABLE;
    enum zarc_result result=ZARC_UNAVAILABLE;
    if (zarc_measured_ingress_matches(m)) {
        result=zarc_zephyr_ingress_submit(m->ingress,sequence,bytes,length);
        if (result==ZARC_OK) {
            if (m->current>=m->capacity) atomic_set(&m->fault,1);
            else ++m->current;
            if (m->current>m->peak) m->peak=m->current;
            zarc_measured_ingress_increment(m,&m->accepted);
        } else if (result==ZARC_FULL) zarc_measured_ingress_increment(m,&m->refused);
        else atomic_set(&m->fault,1);
        (void)zarc_measured_ingress_matches(m);
    }
    (void)k_mutex_unlock(&m->lock);
    return result;
}
static inline enum zarc_result zarc_measured_ingress_take(
    struct zarc_measured_ingress *m,struct zarc_ingress_message *out)
{
    if (!m || !m->ingress || !out) return ZARC_INVALID;
    if (!zarc_measured_ingress_lock(m)) return ZARC_UNAVAILABLE;
    enum zarc_result result=ZARC_UNAVAILABLE;
    if (zarc_measured_ingress_matches(m)) {
        result=zarc_zephyr_ingress_take(m->ingress,out);
        if (result==ZARC_OK) {
            if (!m->current) atomic_set(&m->fault,1);
            else --m->current;
            zarc_measured_ingress_increment(m,&m->consumed);
        } else if (result!=ZARC_UNAVAILABLE || m->current) atomic_set(&m->fault,1);
        (void)zarc_measured_ingress_matches(m);
    }
    (void)k_mutex_unlock(&m->lock);
    return result;
}
/* A returned snapshot is coherent under the same mutex. A refused lock
 * acquisition leaves the output untouched. Invalid counters are explicit. */
static inline enum zarc_result zarc_measured_ingress_read(
    struct zarc_measured_ingress *m,struct zarc_ingress_occupancy *out)
{
    if (!m || !m->ingress || !out) return ZARC_INVALID;
    if (!zarc_measured_ingress_lock(m)) return ZARC_UNAVAILABLE;
    bool matches=zarc_measured_ingress_matches(m);
    bool valid=matches && !atomic_get(&m->fault);
    *out=(struct zarc_ingress_occupancy){(uint64_t)k_uptime_ticks(),
        m->accepted,m->consumed,m->refused,m->epoch,m->capacity,m->current,m->peak,valid};
    (void)k_mutex_unlock(&m->lock);
    return valid ? ZARC_OK : ZARC_UNAVAILABLE;
}
#endif
