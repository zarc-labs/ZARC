/* SPDX-License-Identifier: MIT */
#ifndef ZARC_PERIODIC_SUPERVISION_H
#define ZARC_PERIODIC_SUPERVISION_H
#include <stdbool.h>
#include <stdint.h>
#include "zarc/core.h"

/* Candidate, fixed-size monitor, externally serialized by its designated
 * owner. Feed samples from a monotonic 32-bit tick source, never wall time.
 * Samples must be less than 2^31 ticks apart; larger or ambiguous steps
 * invalidate the clock. An independent owner must poll even if work stalls. */
struct zarc_periodic {
    uint64_t elapsed, due;
    uint32_t last_tick, period, release_slack, deadline;
    uint32_t epoch, completed, fed;
    bool configured, active, clock_fault, liveness_fault, deadline_fault,
         logical_fault, counter_fault;
};

static inline bool zarc_periodic_healthy(const struct zarc_periodic *m)
{
    return m && m->configured && !m->clock_fault && !m->liveness_fault &&
        !m->deadline_fault && !m->logical_fault && !m->counter_fault;
}

/* Zero-initialize first. Restart requires a strictly increasing epoch.
 * The first activation is due one period after initialization.
 * Deadlines are relative to the nominal release, not delayed actual start. */
static inline enum zarc_result zarc_periodic_init(struct zarc_periodic *m,
    uint32_t epoch, uint32_t tick, uint32_t period, uint32_t slack,
    uint32_t deadline)
{
    if (!m || !epoch || !period || period >= UINT32_C(0x80000000) ||
        !deadline || deadline > period || slack >= deadline)
        return ZARC_INVALID;
    if (m->configured && epoch <= m->epoch) return ZARC_CONFLICT;
    struct zarc_periodic next = {0};
    next.configured = true; next.epoch = epoch; next.last_tick = tick;
    next.period = period; next.release_slack = slack;
    next.deadline = deadline; next.due = period;
    *m = next;
    return ZARC_OK;
}

/* Exact deadline/slack boundaries are inclusive. No silent catch-up or
 * deadline reset. Faults latch until an explicit new epoch. */
static inline enum zarc_result zarc_periodic_poll(struct zarc_periodic *m,
    uint32_t tick)
{
    if (!m || !m->configured) return ZARC_INVALID;
    if (m->clock_fault || m->counter_fault) return ZARC_UNAVAILABLE;
    uint32_t delta = tick - m->last_tick;
    if (delta >= UINT32_C(0x80000000) || UINT64_MAX - m->elapsed < delta) {
        m->clock_fault = true;
        return ZARC_UNAVAILABLE;
    }
    m->last_tick = tick; m->elapsed += delta;
    if (m->elapsed >= m->due) {
        uint64_t age = m->elapsed - m->due;
        if (!m->active && age > m->release_slack) m->liveness_fault = true;
        if (age > m->deadline) m->deadline_fault = true;
    }
    return zarc_periodic_healthy(m) ? ZARC_OK : ZARC_UNAVAILABLE;
}

static inline enum zarc_result zarc_periodic_begin(struct zarc_periodic *m,
    uint32_t epoch, uint32_t tick)
{
    if (!m || !m->configured) return ZARC_INVALID;
    if (epoch != m->epoch) return ZARC_UNAVAILABLE;
    enum zarc_result s = zarc_periodic_poll(m, tick);
    if (s != ZARC_OK) return s;
    if (m->active || m->elapsed < m->due) return ZARC_CONFLICT;
    m->active = true;
    return ZARC_OK;
}

static inline enum zarc_result zarc_periodic_complete(struct zarc_periodic *m,
    uint32_t epoch, uint32_t tick, bool logical_ok)
{
    if (!m || !m->configured) return ZARC_INVALID;
    if (epoch != m->epoch) return ZARC_UNAVAILABLE;
    enum zarc_result s = zarc_periodic_poll(m, tick);
    if (!m->active) return ZARC_CONFLICT;
    if (!logical_ok) m->logical_fault = true;
    if (s != ZARC_OK || !logical_ok) return ZARC_UNAVAILABLE;
    if (m->completed == UINT32_MAX || UINT64_MAX - m->due < m->period) {
        m->counter_fault = true;
        return ZARC_UNAVAILABLE;
    }
    m->active = false; ++m->completed; m->due += m->period;
    return ZARC_OK;
}

/* Candidate watchdog permission: each required context must have made fresh
 * healthy progress since the last permission. Check all before consuming
 * any. Permission is consumed at this boundary, not after hardware feed.
 * Caller owns hardware policy, feed execution, result recording and independence. */
 * any. Caller owns hardware policy, feed execution and independence.
 * The returned permission is not evidence that a watchdog was fed: it only
 * means the monitored contexts had progressed when the check ran. Hardware
 * feeding, and any claim that feeding happened, is a separate caller step
 * that this module never observes or records. */
static inline enum zarc_result zarc_periodic_watchdog(
    struct zarc_periodic *const *required, size_t count, uint32_t tick)
{
    if (!required || !count || count > ZARC_MAX_SERVICES) return ZARC_INVALID;
    for (size_t i = 0; i < count; ++i) {
        if (!required[i] || !required[i]->configured) return ZARC_INVALID;
        for (size_t j = 0; j < i; ++j)
            if (required[i] == required[j]) return ZARC_INVALID;
    }
    bool ready = true;
    for (size_t i = 0; i < count; ++i) {
        struct zarc_periodic *m = required[i];
        if (zarc_periodic_poll(m, tick) != ZARC_OK || m->completed == m->fed)
            ready = false;
    }
    if (!ready) return ZARC_UNAVAILABLE;
    for (size_t i = 0; i < count; ++i) required[i]->fed = required[i]->completed;
    return ZARC_OK;
}
/* Independent owner invokes this even if the monitored task never runs.
 * Callback must be bounded and must not reenter the monitor; actual reaction
 * policy remains with the caller. The callback receives the monitor's current
 * fault classification set. It is invoked once when an epoch first reports a
 * fault and again whenever that set gains a classification it has not yet
 * reported for the same epoch, so later faults are notified separately. */
enum zarc_periodic_fault {
    ZARC_PERIODIC_LIVENESS=1u, ZARC_PERIODIC_DEADLINE=2u,
    ZARC_PERIODIC_LOGICAL=4u, ZARC_PERIODIC_CLOCK=8u, ZARC_PERIODIC_COUNTER=16u
};
static inline uint32_t zarc_periodic_faults(const struct zarc_periodic *m)
{
    if (!m || !m->configured) return 0;
    return (m->liveness_fault?ZARC_PERIODIC_LIVENESS:0u) |
           (m->deadline_fault?ZARC_PERIODIC_DEADLINE:0u) |
           (m->logical_fault?ZARC_PERIODIC_LOGICAL:0u) |
           (m->clock_fault?ZARC_PERIODIC_CLOCK:0u) |
           (m->counter_fault?ZARC_PERIODIC_COUNTER:0u);
}
typedef void (*zarc_periodic_reaction)(void *, uint32_t, uint32_t);
/* One supervisor belongs to exactly one monitor for its lifetime.
 * Zero-initialize before first supervision. The first supervision binds this
 * supervisor storage to that monitor address; any other monitor is refused so
 * a supervisor can never report another context's epoch. A monitor must not be
 * moved while its supervisor is in use. Replacing the monitored context
 * requires retiring the supervisor and starting from a fresh zero-initialized
 * instance; there is no in-place rebind. */
struct zarc_periodic_supervisor {
    const struct zarc_periodic *monitor;
    uint32_t reported_epoch, reported_faults;
};
static inline enum zarc_result zarc_periodic_supervise(
    struct zarc_periodic_supervisor *s, struct zarc_periodic *m,
    uint32_t tick, zarc_periodic_reaction reaction, void *context)
{
    if (!s || !m || !m->configured || !reaction) return ZARC_INVALID;
    if (s->monitor && s->monitor != m) return ZARC_CONFLICT;
    s->monitor = m;
    enum zarc_result result = zarc_periodic_poll(m, tick);
    if (result == ZARC_OK) return result;
    const uint32_t faults = zarc_periodic_faults(m);
    if (s->reported_epoch != m->epoch || (faults & ~s->reported_faults) != 0) {
        s->reported_epoch = m->epoch;
        s->reported_faults = faults;
        reaction(context, m->epoch, faults);
    }
    return result;
}
#endif
