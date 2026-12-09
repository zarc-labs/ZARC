/* SPDX-License-Identifier: MIT */
#ifndef ZARC_EVENT_COUNT_H
#define ZARC_EVENT_COUNT_H
#include "zarc/core.h"

/* Fixed-size single-owner occurrence accounting. The producer counts every
 * occurrence, regardless of whether a separate work notification coalesces.
 * External synchronization is required between ISR and consumer contexts.
 * On overflow the exact pending count is unknown until explicit reinit. */
struct zarc_event_count {
    uint32_t pending;
    bool overflow;
};

/* Explicit recovery only after the owner has stopped occurrence production
 * and retained or disposed of the old accounting. Never reset a live count. */
static inline enum zarc_result zarc_event_count_reinitialize(struct zarc_event_count *c)
{
    if (!c) return ZARC_INVALID;
    c->pending=0; c->overflow=false;
    return ZARC_OK;
}

static inline enum zarc_result zarc_event_count_record(struct zarc_event_count *c,
                                                     uint32_t occurrences)
{
    if (!c || !occurrences) return ZARC_INVALID;
    if (c->overflow || UINT32_MAX - c->pending < occurrences) {
        c->pending = UINT32_MAX;
        c->overflow = true;
        return ZARC_FULL;
    }
    c->pending += occurrences;
    return ZARC_OK;
}

/* Consume only a known count, never silently clear a lost-occurrence fault. */
static inline enum zarc_result zarc_event_count_take(struct zarc_event_count *c,
                                                   uint32_t limit, uint32_t *taken)
{
    if (!c || !taken || !limit) return ZARC_INVALID;
    if (c->overflow) return ZARC_UNKNOWN;
    if (!c->pending) return ZARC_UNAVAILABLE;
    uint32_t n = c->pending < limit ? c->pending : limit;
    c->pending -= n;
    *taken = n;
    return ZARC_OK;
}

/* Explicit recovery after overflow. A latched overflow is only cleared when the
 * caller acknowledges that the lost occurrences have been dispositioned; this
 * is the only supported way to return the counter to a known-empty state. */
static inline enum zarc_result zarc_event_count_reset(struct zarc_event_count *c,
                                                     bool acknowledge_loss)
{
    if (!c) return ZARC_INVALID;
    if (c->overflow && !acknowledge_loss) return ZARC_CONFLICT;
    c->pending = 0;
    c->overflow = false;
    return ZARC_OK;
}
#endif
