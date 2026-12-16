/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_WORK_BUFFER_H
#define ZARC_ZEPHYR_WORK_BUFFER_H
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include "zarc/work_buffer.h"

/* Stable storage, single designated owner thread, native asynchronous
 * executor. The executor must not retain the pointer beyond its callback.
 * Only the owner may acquire, submit, reap or cancel; the worker never
 * mutates pool ownership. All storage remains reserved until native
 * completion or synchronous cancellation has returned. These operations
 * wait for the worker and have no timeout; admit only bounded callbacks
 * with a separately established execution and owner-wait budget. */
struct zarc_zephyr_buffer_job {
    struct k_work work;
    struct k_work_sync sync;
    uint8_t *bytes;
    atomic_t executed;
    void (*execute)(void *, uint8_t *, size_t);
    void *context;
};
struct zarc_zephyr_buffer_executor {
    struct zarc_work_buffer_pool pool;
    struct zarc_zephyr_buffer_job jobs[ZARC_WORK_BUFFER_COUNT];
    struct k_work_q *queue;
    k_tid_t owner;
};
static inline void zarc_zephyr_buffer_handler(struct k_work *work)
{
    struct zarc_zephyr_buffer_job *job =
        CONTAINER_OF(work,struct zarc_zephyr_buffer_job,work);
    job->execute(job->context,job->bytes,ZARC_WORK_BUFFER_SIZE);
    atomic_set(&job->executed,1);
}
static inline enum zarc_result zarc_zephyr_buffer_init(struct zarc_zephyr_buffer_executor *e,
    struct k_work_q *queue)
{
    /* Zero-initialized, unused static storage; running native queue. */
    if (!e || !queue || k_is_in_isr()) return ZARC_INVALID;
    if (e->queue) return ZARC_CONFLICT;
    if (k_current_get()==k_work_queue_thread_get(queue)) return ZARC_DENIED;
    e->queue=queue;
    e->owner=k_current_get();
    for (size_t i=0;i<ZARC_WORK_BUFFER_COUNT;++i)
        k_work_init(&e->jobs[i].work,zarc_zephyr_buffer_handler);
    return ZARC_OK;
}
static inline bool zarc_zephyr_buffer_owner(struct zarc_zephyr_buffer_executor *e)
{
    return e && e->queue && !k_is_in_isr() && e->owner==k_current_get() &&
        k_current_get()!=k_work_queue_thread_get(e->queue);
}
static inline enum zarc_result zarc_zephyr_buffer_acquire(
    struct zarc_zephyr_buffer_executor *e,struct zarc_buffer_ticket *ticket,
    uint8_t **bytes)
{
    if (!zarc_zephyr_buffer_owner(e)) return ZARC_DENIED;
    return zarc_buffer_acquire(&e->pool,ticket,bytes);
}
static inline enum zarc_result zarc_zephyr_buffer_submit(
    struct zarc_zephyr_buffer_executor *e,struct zarc_buffer_ticket ticket,
    void (*execute)(void *,uint8_t *,size_t),void *context)
{
    if (!zarc_zephyr_buffer_owner(e)) return ZARC_DENIED;
    if (!execute) return ZARC_INVALID;
    enum zarc_result result=zarc_buffer_submit(&e->pool,ticket);
    if (result!=ZARC_OK) return result;
    struct zarc_zephyr_buffer_job *job=&e->jobs[ticket.slot];
    job->bytes=e->pool.slots[ticket.slot].bytes;
    job->execute=execute;
    job->context=context;
    atomic_set(&job->executed,0);
    if (k_work_submit_to_queue(e->queue,&job->work)<0) {
        /* No earlier work survives a successful terminal owner operation.
         * Still synchronize defensively before releasing storage. */
        (void)zarc_buffer_cancel(&e->pool,ticket);
        (void)k_work_cancel_sync(&job->work,&job->sync);
        (void)zarc_buffer_ack(&e->pool,ticket);
        return ZARC_UNAVAILABLE;
    }
    return ZARC_OK;
}
static inline enum zarc_result zarc_zephyr_buffer_finish(
    struct zarc_zephyr_buffer_executor *e,struct zarc_buffer_ticket ticket,
    bool cancel,struct zarc_buffer_completion *completion)
{
    if (!zarc_zephyr_buffer_owner(e)) return ZARC_DENIED;
    if (!completion) return ZARC_INVALID;
    const struct zarc_work_buffer_slot *slot=zarc_buffer_lookup(&e->pool,ticket);
    if (!slot) return ZARC_UNKNOWN;
    if (slot->state!=ZARC_BUFFER_PENDING &&
        slot->state!=ZARC_BUFFER_CANCEL_PENDING) return ZARC_CONFLICT;
    struct zarc_zephyr_buffer_job *job=&e->jobs[ticket.slot];
    if (cancel) {
        enum zarc_result result=zarc_buffer_cancel(&e->pool,ticket);
        if (result!=ZARC_OK) return result;
        (void)k_work_cancel_sync(&job->work,&job->sync);
    } else {
        (void)k_work_flush(&job->work,&job->sync);
    }
    enum zarc_buffer_outcome outcome=atomic_get(&job->executed) ?
        ZARC_WORK_COMPLETED : (cancel ? ZARC_WORK_CANCELLED : ZARC_WORK_OUTCOME_UNKNOWN);
    return zarc_buffer_ack_outcome(&e->pool,ticket,outcome,completion);
}
static inline enum zarc_result zarc_zephyr_buffer_release_reserved(
    struct zarc_zephyr_buffer_executor *e,struct zarc_buffer_ticket ticket)
{
    if (!zarc_zephyr_buffer_owner(e)) return ZARC_DENIED;
    const struct zarc_work_buffer_slot *slot=zarc_buffer_lookup(&e->pool,ticket);
    if (!slot) return ZARC_UNKNOWN;
    if (slot->state!=ZARC_BUFFER_RESERVED) return ZARC_CONFLICT;
    return zarc_buffer_cancel(&e->pool,ticket);
}
#endif
