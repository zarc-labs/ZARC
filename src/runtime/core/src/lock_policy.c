/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/lock_policy.h"

#include <string.h>

static struct zarc_lock *find(struct zarc_lock_set *set, uint16_t id)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_LOCKS; i++)
        if (set->locks[i].id == id) return &set->locks[i];
    return NULL;
}

static const struct zarc_lock *find_const(const struct zarc_lock_set *set,
    uint16_t id)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_LOCKS; i++)
        if (set->locks[i].id == id) return &set->locks[i];
    return NULL;
}

enum zarc_result zarc_lock_declare(struct zarc_lock_set *set, uint16_t id,
    uint32_t rank, uint32_t max_hold_ms, uint8_t ceiling_priority)
{
    struct zarc_lock *slot;
    size_t i;
    if (set == NULL) return ZARC_INVALID;
    if (id == 0u || rank == 0u || max_hold_ms == 0u) return ZARC_INVALID;
    if (ceiling_priority == 0u) return ZARC_INVALID;
    if (find(set, id) != NULL) return ZARC_CONFLICT;
    /* A total acquisition order cannot have two owners of one rank. */
    for (i = 0; i < set->count && i < ZARC_LOCKS; i++)
        if (set->locks[i].rank == rank) {
            set->refusals++;
            return ZARC_CONFLICT;
        }
    if (set->count >= ZARC_LOCKS) return ZARC_FULL;
    slot = &set->locks[set->count];
    memset(slot, 0, sizeof(*slot));
    slot->id = id;
    slot->rank = rank;
    slot->max_hold_ms = max_hold_ms;
    slot->ceiling_priority = ceiling_priority;
    set->count++;
    return ZARC_OK;
}

enum zarc_result zarc_lock_acquire(struct zarc_lock_set *set, uint16_t id)
{
    struct zarc_lock *lock;
    if (set == NULL) return ZARC_INVALID;
    lock = find(set, id);
    if (lock == NULL) { set->refusals++; return ZARC_UNAVAILABLE; }
    if (lock->held) { set->refusals++; return ZARC_CONFLICT; }
    /* Taking a lock at or below the held rank can deadlock against another
     * path that took them in the declared order. */
    if (set->depth > 0u && lock->rank <= set->top_rank) {
        set->violations++;
        set->ordered = false;
        return ZARC_DENIED;
    }
    lock->held = true;
    lock->acquisitions++;
    set->depth++;
    set->top_rank = lock->rank;
    return ZARC_OK;
}

enum zarc_result zarc_lock_release(struct zarc_lock_set *set, uint16_t id,
    uint32_t measured_ms, uint32_t overhead_ms)
{
    struct zarc_lock *lock;
    uint32_t hold;
    size_t i;
    if (set == NULL) return ZARC_INVALID;
    lock = find(set, id);
    if (lock == NULL) { set->refusals++; return ZARC_UNAVAILABLE; }
    if (!lock->held) return ZARC_CONFLICT;
    /* The tracer cost is reported separately and is not part of the hold. */
    hold = measured_ms > overhead_ms ? measured_ms - overhead_ms : 0u;
    if (overhead_ms > lock->worst_overhead_ms) lock->worst_overhead_ms = overhead_ms;
    if (hold > lock->worst_hold_ms) lock->worst_hold_ms = hold;
    lock->held = false;
    if (set->depth > 0u) set->depth--;
    /* The order still matters for the locks that remain held. */
    set->top_rank = 0u;
    for (i = 0; i < set->count && i < ZARC_LOCKS; i++)
        if (set->locks[i].held && set->locks[i].rank > set->top_rank)
            set->top_rank = set->locks[i].rank;
    if (hold > lock->max_hold_ms) {
        set->violations++;
        return ZARC_EXPIRED;
    }
    return ZARC_OK;
}

enum zarc_result zarc_lock_wait_allowed(struct zarc_lock_set *set,
    enum zarc_lock_wait kind, bool *allowed)
{
    if (set == NULL || allowed == NULL) return ZARC_INVALID;
    if ((unsigned)kind > (unsigned)ZARC_WAIT_IO) return ZARC_INVALID;
    *allowed = false;
    /* A remote or I/O wait while holding a shared state lock is prohibited
     * outright; it is not merely discouraged. */
    if (kind != ZARC_WAIT_LOCAL) {
        if (set->depth > 0u) {
            set->violations++;
            return ZARC_DENIED;
        }
        return ZARC_UNAVAILABLE;
    }
    *allowed = true;
    return ZARC_OK;
}

enum zarc_result zarc_lock_priority_ok(const struct zarc_lock_set *set,
    uint16_t id, uint8_t priority, bool *admitted)
{
    const struct zarc_lock *lock;
    if (set == NULL || admitted == NULL) return ZARC_INVALID;
    lock = find_const(set, id);
    if (lock == NULL) { *admitted = false; return ZARC_UNAVAILABLE; }
    if (priority == 0u) { *admitted = false; return ZARC_INVALID; }
    /* Above the ceiling the task cannot be preempted safely, so it is not
     * admitted for that lock. */
    *admitted = priority <= lock->ceiling_priority;
    return ZARC_OK;
}
