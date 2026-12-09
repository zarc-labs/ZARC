/* SPDX-License-Identifier: MIT */
#ifndef ZARC_TRIGGER_OBSERVATION_H
#define ZARC_TRIGGER_OBSERVATION_H
#include "zarc/core.h"

#define ZARC_TRIGGER_CAPACITY 4u
/* All times use the same selected monotonic clock, in nanoseconds.
 * Source provides hardware-captured sequence and uncertainty; this module
 * cannot prove their accuracy. One serialized owner; no hardware commands. */
struct zarc_trigger_sample {
    uint32_t epoch, clock_id, sequence;
    uint64_t expected_ns, actual_ns, uncertainty_ns;
};
struct zarc_trigger_reading {
    struct zarc_trigger_sample sample;
    uint64_t age_ns, absolute_error_ns;
    uint32_t missed, dropped;
    bool late, within_error_bound, overrun;
    bool missed_saturated, dropped_saturated;
};
struct zarc_trigger_queue {
    struct zarc_trigger_sample items[ZARC_TRIGGER_CAPACITY];
    uint64_t last_actual_ns, last_read_ns, error_bound_ns;
    uint32_t epoch, clock_id, last_sequence, missed, dropped;
    uint8_t head, count;
    bool configured, clock_fault, read_seen, missed_saturated, dropped_saturated;
};
/* Accounts b into a without wrapping. A capped counter is separately flagged,
 * so a consumer can tell an exact maximum from "at least the maximum". */
static inline uint32_t zarc_trigger_saturating_add(uint32_t a, uint32_t b,
    bool *saturated)
{
    if (UINT32_MAX - a < b) { *saturated = true; return UINT32_MAX; }
    return a + b;
}
/* Zero initialize once. Explicitly start a greater epoch after any clock
 * discontinuity; pending samples must be drained before reconfiguration. */
static inline enum zarc_result zarc_trigger_init(struct zarc_trigger_queue *q,
    uint32_t epoch, uint32_t clock_id, uint64_t error_bound_ns)
{
    if (!q || !epoch || !clock_id || !error_bound_ns) return ZARC_INVALID;
    if (q->configured && (epoch <= q->epoch || q->count)) return ZARC_CONFLICT;
    struct zarc_trigger_queue next = {0};
    next.epoch = epoch; next.clock_id = clock_id;
    next.error_bound_ns = error_bound_ns; next.configured = true;
    *q = next;
    return ZARC_OK;
}
static inline enum zarc_result zarc_trigger_capture(struct zarc_trigger_queue *q,
    const struct zarc_trigger_sample *sample)
{
    if (!q || !q->configured || !sample || !sample->sequence) return ZARC_INVALID;
    if (sample->epoch != q->epoch || sample->clock_id != q->clock_id || q->clock_fault)
        return ZARC_UNAVAILABLE;
    if (sample->sequence <= q->last_sequence) return ZARC_CONFLICT;
    if (q->last_sequence && sample->actual_ns < q->last_actual_ns) {
        q->clock_fault = true;
        return ZARC_UNAVAILABLE;
    }
    q->missed = zarc_trigger_saturating_add(q->missed,
        sample->sequence - q->last_sequence - 1u, &q->missed_saturated);
    q->last_sequence = sample->sequence; q->last_actual_ns = sample->actual_ns;
    if (q->count == ZARC_TRIGGER_CAPACITY) {
        q->dropped = zarc_trigger_saturating_add(q->dropped, 1u, &q->dropped_saturated);
        return ZARC_FULL;
    }
    q->items[(q->head + q->count) % ZARC_TRIGGER_CAPACITY] = *sample;
    ++q->count;
    return ZARC_OK;
}
static inline enum zarc_result zarc_trigger_read(struct zarc_trigger_queue *q,
    uint32_t epoch, uint32_t clock_id, uint64_t now_ns, struct zarc_trigger_reading *out)
{
    if (!q || !q->configured || !out) return ZARC_INVALID;
    if (epoch != q->epoch || clock_id != q->clock_id) return ZARC_UNAVAILABLE;
    if (!q->count) return ZARC_UNAVAILABLE;
    const struct zarc_trigger_sample *sample = &q->items[q->head];
    if (q->clock_fault || (q->read_seen && now_ns < q->last_read_ns) ||
        now_ns < sample->actual_ns) {
        q->clock_fault = true;
        return ZARC_UNAVAILABLE;
    }
    struct zarc_trigger_reading next = {0};
    next.sample = *sample;
    next.age_ns = now_ns - sample->actual_ns;
    next.late = sample->actual_ns > sample->expected_ns;
    next.absolute_error_ns = next.late ? sample->actual_ns - sample->expected_ns :
        sample->expected_ns - sample->actual_ns;
    /* Compare error plus uncertainty without overflowing. */
    next.within_error_bound = next.absolute_error_ns <= q->error_bound_ns &&
        sample->uncertainty_ns <= q->error_bound_ns - next.absolute_error_ns;
    /* Cumulative queue accounting at read time, not at capture time. */
    next.missed = q->missed; next.dropped = q->dropped;
    next.missed_saturated = q->missed_saturated;
    next.dropped_saturated = q->dropped_saturated;
    /* These are the queue's cumulative counters at read time, not the loss
     * state of this particular sample. A reading therefore reports later
     * losses too; pair it with sample.sequence to attribute loss intervals. */
    next.overrun = q->missed != 0 || q->dropped != 0;
    q->last_read_ns = now_ns; q->read_seen = true;
    q->head = (uint8_t)((q->head + 1u) % ZARC_TRIGGER_CAPACITY);
    --q->count;
    *out = next;
    return ZARC_OK;
}
/* Explicit discard after fault or shutdown. Loss remains accounted until a
 * deliberate new epoch. Caller must retain the old counters as evidence. */
static inline enum zarc_result zarc_trigger_discard(struct zarc_trigger_queue *q)
{
    if (!q || !q->configured) return ZARC_INVALID;
    q->dropped = zarc_trigger_saturating_add(q->dropped, q->count,
        &q->dropped_saturated);
    q->head = 0; q->count = 0;
    return ZARC_OK;
}
#endif
