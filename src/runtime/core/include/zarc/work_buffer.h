/* SPDX-License-Identifier: MIT */
#ifndef ZARC_WORK_BUFFER_H
#define ZARC_WORK_BUFFER_H
#include "zarc/core.h"

#define ZARC_WORK_BUFFER_COUNT 4u
#define ZARC_WORK_BUFFER_SIZE 64u
enum zarc_work_buffer_state {
    ZARC_BUFFER_FREE, ZARC_BUFFER_RESERVED, ZARC_BUFFER_PENDING,
    ZARC_BUFFER_CANCEL_PENDING
};
struct zarc_buffer_ticket { uint32_t generation; uint8_t slot; };
struct zarc_work_buffer_slot {
    uint32_t generation;
    enum zarc_work_buffer_state state;
    uint8_t bytes[ZARC_WORK_BUFFER_SIZE];
};
struct zarc_work_buffer_pool {
    struct zarc_work_buffer_slot slots[ZARC_WORK_BUFFER_COUNT];
};
/* Zero initialize once; never reset or move a live pool. All transitions
 * are serialized by its designated owner. No dynamic allocation.
 * Only the selected executor may acknowledge completion/cancellation,
 * after all asynchronous accesses have ceased. A ticket is not authority.
 *
 * ZARC_FULL from acquire is normally temporary (every usable slot is busy).
 * zarc_buffer_exhausted distinguishes the permanent case: every slot has
 * consumed its generation sequence and the pool can never allocate again. */
static inline bool zarc_buffer_exhausted(const struct zarc_work_buffer_pool *p)
{
    if (!p) return false;
    for (uint8_t i = 0; i < ZARC_WORK_BUFFER_COUNT; ++i)
        if (p->slots[i].generation != UINT32_MAX) return false;
    return true;
}
static inline struct zarc_work_buffer_slot *zarc_buffer_lookup(
    struct zarc_work_buffer_pool *p, struct zarc_buffer_ticket t)
{
    if (!p || t.slot >= ZARC_WORK_BUFFER_COUNT || !t.generation) return NULL;
    struct zarc_work_buffer_slot *s = &p->slots[t.slot];
    return s->generation == t.generation && s->state != ZARC_BUFFER_FREE ? s : NULL;
}
static inline enum zarc_result zarc_buffer_acquire(
    struct zarc_work_buffer_pool *p, struct zarc_buffer_ticket *out, uint8_t **bytes)
{
    if (!p || !out || !bytes) return ZARC_INVALID;
    bool reusable=false;
    for (uint8_t i = 0; i < ZARC_WORK_BUFFER_COUNT; ++i) {
        struct zarc_work_buffer_slot *s = &p->slots[i];
        if (s->generation==UINT32_MAX) continue;
        reusable=true;
        if (s->state != ZARC_BUFFER_FREE) continue;
        ++s->generation;
        s->state = ZARC_BUFFER_RESERVED;
        for (size_t j = 0; j < ZARC_WORK_BUFFER_SIZE; ++j) s->bytes[j] = 0;
        *out = (struct zarc_buffer_ticket){s->generation, i};
        *bytes = s->bytes;
        return ZARC_OK;
    }
    /* A temporarily occupied reusable slot is FULL; an entirely exhausted
     * generation space cannot recover by waiting for an existing ticket. */
    return reusable?ZARC_FULL:ZARC_UNAVAILABLE;
}
static inline enum zarc_result zarc_buffer_submit(
    struct zarc_work_buffer_pool *p, struct zarc_buffer_ticket t)
{
    struct zarc_work_buffer_slot *s = zarc_buffer_lookup(p,t);
    if (!s) return ZARC_UNKNOWN;
    if (s->state != ZARC_BUFFER_RESERVED) return ZARC_CONFLICT;
    s->state = ZARC_BUFFER_PENDING;
    return ZARC_OK;
}
/* Cancellation request is not acknowledgement: pending storage stays owned. */
static inline enum zarc_result zarc_buffer_cancel(
    struct zarc_work_buffer_pool *p, struct zarc_buffer_ticket t)
{
    struct zarc_work_buffer_slot *s = zarc_buffer_lookup(p,t);
    if (!s) return ZARC_UNKNOWN;
    if (s->state == ZARC_BUFFER_RESERVED) s->state = ZARC_BUFFER_FREE;
    else if (s->state == ZARC_BUFFER_PENDING) s->state = ZARC_BUFFER_CANCEL_PENDING;
    else if (s->state != ZARC_BUFFER_CANCEL_PENDING) return ZARC_CONFLICT;
    return ZARC_OK;
}
/* Call only after native completion or synchronized cancellation has proved
 * the buffer is no longer accessed. A stale completion cannot release a
 * later allocation. No observation of physical effect is implied. */
static inline enum zarc_result zarc_buffer_ack(
    struct zarc_work_buffer_pool *p, struct zarc_buffer_ticket t)
{
    struct zarc_work_buffer_slot *s = zarc_buffer_lookup(p,t);
    if (!s) return ZARC_UNKNOWN;
    if (s->state != ZARC_BUFFER_PENDING && s->state != ZARC_BUFFER_CANCEL_PENDING)
        return ZARC_CONFLICT;
    s->state = ZARC_BUFFER_FREE;
    return ZARC_OK;
}
/* Terminal executor evidence is separate from measured device feedback.
 * UNKNOWN means storage access ceased but execution outcome is not established.
 * COMPLETED may follow a cancellation request; that request alone never
 * implies cancellation succeeded. A ticket does not authenticate the executor. */
enum zarc_buffer_outcome {
    ZARC_WORK_COMPLETED, ZARC_WORK_CANCELLED, ZARC_WORK_OUTCOME_UNKNOWN
};
struct zarc_buffer_completion {
    struct zarc_buffer_ticket ticket;
    enum zarc_buffer_outcome outcome;
    bool cancellation_requested;
};
/* Same synchronized access-cessation precondition as zarc_buffer_ack.
 * On refusal neither storage nor the caller's completion record is changed.
 * The record describes executor work only, never a physical effect. */
static inline enum zarc_result zarc_buffer_ack_outcome(
    struct zarc_work_buffer_pool *p, struct zarc_buffer_ticket t,
    enum zarc_buffer_outcome outcome, struct zarc_buffer_completion *out)
{
    if (!p || !out || (outcome != ZARC_WORK_COMPLETED &&
        outcome != ZARC_WORK_CANCELLED && outcome != ZARC_WORK_OUTCOME_UNKNOWN))
        return ZARC_INVALID;
    struct zarc_work_buffer_slot *s = zarc_buffer_lookup(p,t);
    if (!s) return ZARC_UNKNOWN;
    if (s->state != ZARC_BUFFER_PENDING && s->state != ZARC_BUFFER_CANCEL_PENDING)
        return ZARC_CONFLICT;
    bool requested = s->state == ZARC_BUFFER_CANCEL_PENDING;
    if (outcome == ZARC_WORK_CANCELLED && !requested) return ZARC_CONFLICT;
    struct zarc_buffer_completion record = {t, outcome, requested};
    s->state = ZARC_BUFFER_FREE;
    *out = record;
    return ZARC_OK;
}
#endif
