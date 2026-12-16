/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_EVENT_WORK_H
#define ZARC_ZEPHYR_EVENT_WORK_H
#include <zephyr/kernel.h>
#include "zarc/event_count.h"

/* Stable storage, initialized before ISR registration and retained until the
 * producer is disabled and the work queue has been synchronously drained.
 * Callback executes on the selected native work queue, never under the lock.
 * A notification is not an occurrence; counts survive coalesced submissions.
 * Consumers must treat overflow or submission failure as a latched fault:
 * submission_fault stays set once raised, so every later handler call reports
 * the fault, and only zarc_zephyr_event_init clears it. */
struct zarc_zephyr_event_work {
    struct k_work work;
    struct k_work_q *queue;
    struct k_spinlock lock;
    struct zarc_event_count count;
    bool submission_fault;
    void (*consume)(void *, enum zarc_result, uint32_t);
    void *context;
};

static inline enum zarc_result zarc_zephyr_event_submit(
    struct zarc_zephyr_event_work *event)
{
    if (!event || !event->queue) return ZARC_INVALID;
    if (k_work_submit_to_queue(event->queue, &event->work) >= 0)
        return ZARC_OK;
    k_spinlock_key_t key = k_spin_lock(&event->lock);
    event->submission_fault = true;
    k_spin_unlock(&event->lock, key);
    return ZARC_UNAVAILABLE;
}

static inline void zarc_zephyr_event_handler(struct k_work *work)
{
    struct zarc_zephyr_event_work *event =
        CONTAINER_OF(work, struct zarc_zephyr_event_work, work);
    uint32_t taken = 0;
    k_spinlock_key_t key = k_spin_lock(&event->lock);
    enum zarc_result result = event->submission_fault ? ZARC_UNKNOWN :
        zarc_event_count_take(&event->count, UINT32_MAX, &taken);
    k_spin_unlock(&event->lock, key);
    if (result != ZARC_UNAVAILABLE && event->consume)
        event->consume(event->context, result, taken);
}

static inline void zarc_zephyr_event_init(struct zarc_zephyr_event_work *event,
    struct k_work_q *queue, void (*consume)(void *, enum zarc_result, uint32_t),
    void *context)
{
    /* Caller supplies zero-initialized, previously unused storage and a
     * running queue; no reset while a producer or handler can access it.
     * This is where the latched submission_fault clears: an earlier failed
     * submission must not outlive a re-initialized producer. */
    event->submission_fault = false;
    event->queue = queue;
    event->consume = consume;
    event->context = context;
    k_work_init(&event->work, zarc_zephyr_event_handler);
}

/* Safe from ISR and thread contexts; never waits for the executor. */
static inline enum zarc_result zarc_zephyr_event_record(
    struct zarc_zephyr_event_work *event, uint32_t occurrences)
{
    if (!event || !occurrences) return ZARC_INVALID;
    k_spinlock_key_t key = k_spin_lock(&event->lock);
    enum zarc_result result = zarc_event_count_record(&event->count, occurrences);
    k_spin_unlock(&event->lock, key);
    enum zarc_result submitted = zarc_zephyr_event_submit(event);
    return submitted != ZARC_OK ? submitted : result;
}

/* Retain the accounting even when a failed notification prevents delivery.
 * This is a read-only coherent snapshot; pending is exact only when overflow
 * is false. A submission fault prevents consumption, not occurrence counting.
 * The owner must disable producers and drain the queue before disposing of
 * retained occurrences and retiring the object. No live reset is supported. */
static inline enum zarc_result zarc_zephyr_event_snapshot(
    struct zarc_zephyr_event_work *event, struct zarc_event_count *out,
    bool *submission_fault)
{
    if (!event || !out || !submission_fault) return ZARC_INVALID;
    k_spinlock_key_t key = k_spin_lock(&event->lock);
    *out = event->count;
    *submission_fault = event->submission_fault;
    k_spin_unlock(&event->lock, key);
    return ZARC_OK;
}

/* Query faults independently of successful work notification. */
static inline bool zarc_zephyr_event_fault(struct zarc_zephyr_event_work *event)
{
    k_spinlock_key_t key = k_spin_lock(&event->lock);
    bool fault = event->count.overflow || event->submission_fault;
    k_spin_unlock(&event->lock, key);
    return fault;
}
#endif
