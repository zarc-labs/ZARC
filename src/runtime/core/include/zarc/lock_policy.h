/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_LOCK_POLICY_H
#define ZARC_LOCK_POLICY_H

#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate shared-lock policy contract (ZARC-RT-007).
 *
 * Every shared lock declares a total acquisition rank, a maximum hold time and
 * a priority ceiling. Locks are acquired in strictly increasing rank order, a
 * hold longer than the declared maximum is reported and counted, and a wait for
 * a remote operation or for I/O while holding a shared state lock is refused.
 * Hold and tracer overhead are tracked separately so a measurement is never
 * inflated by the tracer. No I/O. */

#define ZARC_LOCKS 6u

enum zarc_lock_wait {
    ZARC_WAIT_LOCAL = 0,
    ZARC_WAIT_REMOTE,
    ZARC_WAIT_IO
};

struct zarc_lock {
    uint16_t id;
    uint32_t rank;
    uint32_t max_hold_ms;
    uint8_t ceiling_priority;
    uint32_t acquisitions;
    uint32_t worst_hold_ms;
    uint32_t worst_overhead_ms;
    bool held;
};

struct zarc_lock_set {
    struct zarc_lock locks[ZARC_LOCKS];
    uint8_t count;
    uint8_t depth;
    uint32_t top_rank;
    uint32_t refusals;
    uint32_t violations;
    bool ordered;
};

/* Rank and hold limit are mandatory and a rank may have one owner, because a
 * total acquisition order has no ties. */
enum zarc_result zarc_lock_declare(struct zarc_lock_set *set, uint16_t id,
    uint32_t rank, uint32_t max_hold_ms, uint8_t ceiling_priority);
/* Acquisition must follow increasing rank; taking a lock at or below the
 * currently held rank is an order violation and is refused. */
enum zarc_result zarc_lock_acquire(struct zarc_lock_set *set, uint16_t id);
/* Releasing without holding is a conflict. A hold beyond the declared maximum
 * is reported as expired, still released, and counted as a violation. The
 * reported hold excludes tracer overhead. */
enum zarc_result zarc_lock_release(struct zarc_lock_set *set, uint16_t id,
    uint32_t measured_ms, uint32_t overhead_ms);
/* Local waits are allowed while holding a lock; a remote or I/O wait is not,
 * and attempting one is counted. */
enum zarc_result zarc_lock_wait_allowed(struct zarc_lock_set *set,
    enum zarc_lock_wait kind, bool *allowed);
/* Priority-inversion control: a task priority above the lock ceiling is not
 * admitted for that lock. */
enum zarc_result zarc_lock_priority_ok(const struct zarc_lock_set *set,
    uint16_t id, uint8_t priority, bool *admitted);
#ifdef __cplusplus
}
#endif
#endif
