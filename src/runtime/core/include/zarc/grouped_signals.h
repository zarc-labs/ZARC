/* SPDX-License-Identifier: MIT */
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

/* Zero initialize before the first initialization: the stored configured
 * epoch is read, so uninitialized storage is not a supported starting point.
 * Reinitialization must follow a completed review of the previous epoch; it
 * deliberately discards the staged values and received mask. */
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
    /* UINT32_MAX is the terminal generation. It can be opened once and can
     * never be followed, so the group must be reinitialized with a greater
     * epoch rather than wrapped. */
    if (g->generation == UINT32_MAX) return ZARC_FULL;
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
 * Publication is a repeatable snapshot read, not a delivery event: calling it
 * again for the same sealed generation returns the identical snapshot and
 * never consumes or advances anything. Delivery, acknowledgement and any
 * "already handled" decision belong to the caller; a consumer must compare
 * epoch and generation rather than count publications. */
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
