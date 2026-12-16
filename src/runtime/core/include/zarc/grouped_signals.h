/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_GROUPED_SIGNALS_H
#define ZARC_GROUPED_SIGNALS_H
#include "zarc/core.h"

#define ZARC_GROUP_MAX_MEMBERS 16u
/* Fixed-size, single-owner staging area. Producers/consumers must serialize
 * calls using the selected native execution boundary. Zero-initialize the
 * staging area before first initialization. No mixed generations
 * are published, even if a newer generation interrupts an incomplete one. */
struct zarc_signal_group {
    uint32_t epoch, generation;
    uint16_t required, received;
    int32_t values[ZARC_GROUP_MAX_MEMBERS];
    bool configured, active, sealed;
};
struct zarc_group_snapshot {
    uint32_t epoch, generation;
    uint16_t required, received;
    int32_t values[ZARC_GROUP_MAX_MEMBERS];
    bool complete;
};

static inline enum zarc_result zarc_group_init(struct zarc_signal_group *g,
                                               uint32_t epoch, uint16_t required)
{
    if (!g || !epoch || !required) return ZARC_INVALID;
    if (g->configured && epoch <= g->epoch) return ZARC_CONFLICT;
    struct zarc_signal_group next = {0};
    next.epoch = epoch; next.required = required; next.configured = true;
    *g = next;
    return ZARC_OK;
}
static inline enum zarc_result zarc_group_begin(struct zarc_signal_group *g,
                                                uint32_t epoch, uint32_t generation)
{
    if (!g || !g->configured || !generation) return ZARC_INVALID;
    if (epoch != g->epoch) return ZARC_UNAVAILABLE;
    /* The terminal generation can be opened once. A new epoch is required
     * afterwards; retain the established duplicate/stale refusal contract. */
    if (generation <= g->generation) return ZARC_CONFLICT;
    g->generation = generation; g->received = 0; g->sealed = false; g->active = true;
    for (size_t i = 0; i < ZARC_GROUP_MAX_MEMBERS; ++i) g->values[i] = 0;
    return ZARC_OK;
}
static inline enum zarc_result zarc_group_put(struct zarc_signal_group *g,
                                              uint32_t epoch, uint32_t generation,
                                              uint8_t member, int32_t value)
{
    if (!g || !g->configured || member >= ZARC_GROUP_MAX_MEMBERS) return ZARC_INVALID;
    if (epoch != g->epoch || generation != g->generation || !g->active) return ZARC_UNAVAILABLE;
    uint16_t bit = (uint16_t)(UINT32_C(1) << member);
    if (!(g->required & bit)) return ZARC_INVALID;
    if (g->sealed) return ZARC_CONFLICT;
    if (g->received & bit) return g->values[member] == value ? ZARC_OK : ZARC_CONFLICT;
    g->values[member] = value; g->received |= bit;
    return ZARC_OK;
}
/* Publishing an incomplete generation is explicit and seals it. Missing
 * values remain zero but are never valid; check complete and received.
 * Publication is a repeatable snapshot read, not a delivery event. A sealed
 * generation cannot be modified; a newer generation or epoch replaces it.
 * Consumers distinguish snapshots by epoch and generation; delivery and
 * acknowledgement remain caller responsibilities. */
static inline enum zarc_result zarc_group_publish(struct zarc_signal_group *g,
                                                  struct zarc_group_snapshot *out)
{
    if (!g || !out || !g->configured) return ZARC_INVALID;
    if (!g->active) return ZARC_UNAVAILABLE;
    struct zarc_group_snapshot next = {0};
    next.epoch = g->epoch; next.generation = g->generation;
    next.required = g->required; next.received = g->received;
    next.complete = g->received == g->required;
    for (size_t i = 0; i < ZARC_GROUP_MAX_MEMBERS; ++i)
        if (g->received & (UINT32_C(1) << i)) next.values[i] = g->values[i];
    g->sealed = true;
    *out = next;
    return next.complete ? ZARC_OK : ZARC_UNAVAILABLE;
}
#endif
