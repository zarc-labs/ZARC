/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/guest_lifecycle.h"

#include <string.h>

static struct zarc_guest_node *find_node(struct zarc_guest_set *set, uint32_t id)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_GUESTS; i++)
        if (set->nodes[i].id == id) return &set->nodes[i];
    return NULL;
}

static const struct zarc_guest_node *find_host(const struct zarc_guest_set *set)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_GUESTS; i++)
        if (set->nodes[i].host) return &set->nodes[i];
    return NULL;
}

enum zarc_result zarc_guest_window(struct zarc_guest_set *set, uint16_t window_ms)
{
    if (set == NULL) return ZARC_INVALID;
    if (window_ms == 0u) return ZARC_INVALID;
    /* The cooperation deadline is fixed once; widening it later would turn a
     * bounded coordination into an open wait. */
    if (set->window_ms != 0u) {
        if (set->window_ms == window_ms) return ZARC_OK;
        set->conflicts++;
        return ZARC_CONFLICT;
    }
    set->window_ms = window_ms;
    return ZARC_OK;
}

enum zarc_result zarc_guest_declare(struct zarc_guest_set *set, uint32_t id,
    uint32_t recovery_rank, uint32_t availability, bool host)
{
    struct zarc_guest_node *slot;
    size_t i;
    if (set == NULL) return ZARC_INVALID;
    if (id == 0u || recovery_rank == 0u) return ZARC_INVALID;
    if (availability == 0u || (availability & ~ZARC_AVAIL_ALL) != 0u)
        return ZARC_INVALID;
    if (find_node(set, id) != NULL) {
        set->conflicts++;
        return ZARC_CONFLICT;
    }
    for (i = 0; i < set->count && i < ZARC_GUESTS; i++) {
        if (set->nodes[i].recovery_rank == recovery_rank) {
            set->conflicts++;
            return ZARC_CONFLICT;
        }
        /* There is exactly one controller. */
        if (host && set->nodes[i].host) {
            set->conflicts++;
            return ZARC_CONFLICT;
        }
    }
    if (set->count >= ZARC_GUESTS) return ZARC_FULL;
    slot = &set->nodes[set->count];
    memset(slot, 0, sizeof(*slot));
    slot->id = id;
    slot->recovery_rank = recovery_rank;
    slot->availability = availability;
    slot->host = host;
    set->count++;
    return ZARC_OK;
}

enum zarc_result zarc_guest_start(struct zarc_guest_set *set, uint32_t id,
    uint32_t epoch)
{
    struct zarc_guest_node *node;
    if (set == NULL) return ZARC_INVALID;
    /* The first generation is 1; anything else is a restart. */
    if (epoch != 1u) return ZARC_INVALID;
    node = find_node(set, id);
    if (node == NULL) {
        set->refusals++;
        return ZARC_UNKNOWN;
    }
    if (node->started) {
        set->conflicts++;
        return ZARC_CONFLICT;
    }
    node->started = true;
    node->epoch = epoch;
    node->shutdown_ready = false;
    node->fallback = false;
    return ZARC_OK;
}

enum zarc_result zarc_guest_restart(struct zarc_guest_set *set, uint32_t id,
    uint32_t epoch)
{
    struct zarc_guest_node *node;
    if (set == NULL) return ZARC_INVALID;
    if (epoch == 0u) return ZARC_INVALID;
    node = find_node(set, id);
    if (node == NULL) {
        set->refusals++;
        return ZARC_UNKNOWN;
    }
    if (!node->started) {
        set->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* A generation only ever advances. */
    if (epoch <= node->epoch) {
        set->conflicts++;
        return ZARC_CONFLICT;
    }
    node->epoch = epoch;
    node->shutdown_ready = false;
    node->fallback = false;
    set->restarts++;
    /* Host-side validity and outstanding assumptions belonged to the previous
     * generation: a new session and a fresh snapshot are required. */
    set->session = false;
    set->snapshot = false;
    set->session_epoch = 0u;
    set->snapshot_epoch = 0u;
    set->shutdown_complete = false;
    set->coordinator_ms = 0u;
    return ZARC_OK;
}

enum zarc_result zarc_guest_session(struct zarc_guest_set *set)
{
    const struct zarc_guest_node *host;
    if (set == NULL) return ZARC_INVALID;
    host = find_host(set);
    if (host == NULL || !host->started) {
        set->refusals++;
        return ZARC_UNAVAILABLE;
    }
    if (set->session) {
        set->conflicts++;
        return ZARC_CONFLICT;
    }
    set->session = true;
    set->session_epoch = host->epoch;
    set->sessions++;
    return ZARC_OK;
}

enum zarc_result zarc_guest_snapshot(struct zarc_guest_set *set)
{
    if (set == NULL) return ZARC_INVALID;
    if (!set->session) {
        set->refusals++;
        return ZARC_UNAVAILABLE;
    }
    set->snapshot = true;
    set->snapshot_epoch = set->session_epoch;
    return ZARC_OK;
}

enum zarc_result zarc_guest_ready(struct zarc_guest_set *set, uint32_t id)
{
    struct zarc_guest_node *node;
    if (set == NULL) return ZARC_INVALID;
    node = find_node(set, id);
    if (node == NULL) {
        set->refusals++;
        return ZARC_UNKNOWN;
    }
    if (!node->started) {
        set->refusals++;
        return ZARC_UNAVAILABLE;
    }
    if (node->shutdown_ready) {
        set->conflicts++;
        return ZARC_CONFLICT;
    }
    node->shutdown_ready = true;
    return ZARC_OK;
}

enum zarc_result zarc_guest_aggregate(struct zarc_guest_set *set, uint32_t now_ms)
{
    size_t i;
    unsigned missing = 0u;
    if (set == NULL) return ZARC_INVALID;
    if (now_ms == 0u) return ZARC_INVALID;
    if (set->window_ms == 0u) {
        set->refusals++;
        return ZARC_INVALID;
    }
    if (!set->session) {
        set->refusals++;
        return ZARC_UNAVAILABLE;
    }
    for (i = 0; i < set->count && i < ZARC_GUESTS; i++)
        if (set->nodes[i].started && !set->nodes[i].shutdown_ready) missing++;
    if (missing == 0u) {
        set->shutdown_complete = true;
        set->coordinator_ms = 0u;
        return ZARC_OK;
    }
    /* The window opens at the first request and is never restarted, so a node
     * cannot extend its own cooperation deadline by asking again. */
    if (set->coordinator_ms == 0u) {
        set->coordinator_ms = now_ms;
        return ZARC_UNAVAILABLE;
    }
    if (now_ms < set->coordinator_ms) {
        set->refusals++;
        return ZARC_INVALID;
    }
    if ((uint32_t)(now_ms - set->coordinator_ms) <= (uint32_t)set->window_ms)
        return ZARC_UNAVAILABLE;
    /* Missing readiness follows the approved fallback status and stays counted,
     * never assumed. */
    for (i = 0; i < set->count && i < ZARC_GUESTS; i++) {
        if (set->nodes[i].started && !set->nodes[i].shutdown_ready) {
            set->nodes[i].fallback = true;
            set->fallbacks++;
        }
    }
    set->shutdown_complete = true;
    set->coordinator_ms = 0u;
    return ZARC_OK;
}

uint32_t zarc_guest_available(const struct zarc_guest_set *set)
{
    const struct zarc_guest_node *host;
    uint32_t mask = 0u;
    size_t i;
    if (set == NULL) return 0u;
    host = find_host(set);
    /* Nothing is served while the controller itself is down. */
    if (host == NULL || !host->started) return 0u;
    for (i = 0; i < set->count && i < ZARC_GUESTS; i++)
        if (set->nodes[i].started) mask |= set->nodes[i].availability;
    return mask;
}

enum zarc_result zarc_guest_recovery_next(const struct zarc_guest_set *set,
    uint32_t *id)
{
    const struct zarc_guest_node *next = NULL;
    size_t i;
    if (set == NULL || id == NULL) return ZARC_INVALID;
    for (i = 0; i < set->count && i < ZARC_GUESTS; i++) {
        const struct zarc_guest_node *node = &set->nodes[i];
        if (node->started) continue;
        if (next == NULL || node->recovery_rank < next->recovery_rank)
            next = node;
    }
    if (next == NULL) return ZARC_UNAVAILABLE;
    *id = next->id;
    return ZARC_OK;
}
