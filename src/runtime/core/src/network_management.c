/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/network_management.h"

#include <string.h>

static struct zarc_nm_network *find(struct zarc_nm *nm, uint16_t network)
{
    size_t i;
    for (i = 0; i < ZARC_NM_NETWORKS; i++)
        if (nm->networks[i].registered && nm->networks[i].id == network)
            return &nm->networks[i];
    return NULL;
}

static const struct zarc_nm_network *find_const(const struct zarc_nm *nm,
    uint16_t network)
{
    size_t i;
    for (i = 0; i < ZARC_NM_NETWORKS; i++)
        if (nm->networks[i].registered && nm->networks[i].id == network)
            return &nm->networks[i];
    return NULL;
}

static uint32_t reason_bit(uint8_t reason)
{
    return 1u << (reason % ZARC_NM_REASONS);
}

enum zarc_result zarc_nm_register(struct zarc_nm *nm, uint16_t network,
    const struct zarc_nm_policy *policy)
{
    size_t i, slot = ZARC_NM_NETWORKS;
    struct zarc_nm_network *target;
    if (nm == NULL || policy == NULL) return ZARC_INVALID;
    if (network == 0u) return ZARC_INVALID;
    /* An unbounded wake window leaves wake-event handling unbounded. */
    if (policy->wake_window_ms == 0u) return ZARC_INVALID;
    if (find(nm, network) != NULL) return ZARC_CONFLICT;
    for (i = 0; i < ZARC_NM_NETWORKS; i++) {
        if (!nm->networks[i].registered) { slot = i; break; }
    }
    if (slot >= ZARC_NM_NETWORKS) return ZARC_FULL;
    target = &nm->networks[slot];
    memset(target, 0, sizeof(*target));
    target->id = network;
    target->policy = *policy;
    target->state = ZARC_NM_SLEEP;
    target->registered = true;
    return ZARC_OK;
}

static enum zarc_result wake_one(struct zarc_nm *nm, struct zarc_nm_network *net,
    uint8_t reason, uint32_t now_ms, bool *repeat)
{
    if (reason >= ZARC_NM_REASONS) return ZARC_INVALID;
    if (net->lost) { nm->refusals++; return ZARC_UNAVAILABLE; }
    switch (net->state) {
    case ZARC_NM_AWAKE:
    case ZARC_NM_WAKE_REQUEST:
        /* A repeated or additional reason is coalesced into the pending
         * event, so duplicate wake traffic cannot accumulate. */
        net->reasons |= reason_bit(reason);
        net->repeated++;
        if (repeat != NULL) *repeat = true;
        return ZARC_OK;
    case ZARC_NM_SHUTDOWN:
        nm->refusals++;
        return ZARC_DENIED;
    case ZARC_NM_SLEEP:
    default:
        net->reasons = reason_bit(reason);
        net->wake_requested_ms = now_ms;
        net->state = ZARC_NM_WAKE_REQUEST;
        if (repeat != NULL) *repeat = false;
        return ZARC_OK;
    }
}

enum zarc_result zarc_nm_wake(struct zarc_nm *nm, uint16_t network,
    uint8_t reason, uint32_t now_ms, bool *repeat)
{
    struct zarc_nm_network *net;
    if (nm == NULL) return ZARC_INVALID;
    if (repeat != NULL) *repeat = false;
    net = find(nm, network);
    if (net == NULL) { nm->refusals++; return ZARC_UNAVAILABLE; }
    return wake_one(nm, net, reason, now_ms, repeat);
}

enum zarc_result zarc_nm_wake_selective(struct zarc_nm *nm,
    const uint16_t *networks, size_t count, uint8_t reason, uint32_t now_ms,
    size_t *woken)
{
    size_t i;
    if (nm == NULL || networks == NULL || count == 0u) return ZARC_INVALID;
    if (reason >= ZARC_NM_REASONS) return ZARC_INVALID;
    if (woken != NULL) *woken = 0u;
    /* Validate the complete set first: a selective wake either applies to
     * every listed network or to none, never partially. */
    for (i = 0; i < count; i++) {
        const struct zarc_nm_network *net = find_const(nm, networks[i]);
        if (net == NULL) { nm->refusals++; return ZARC_UNAVAILABLE; }
        if (!net->policy.allow_selective_wake) {
            nm->refusals++;
            return ZARC_DENIED;
        }
        if (net->lost) { nm->refusals++; return ZARC_UNAVAILABLE; }
        if (net->state == ZARC_NM_SHUTDOWN) { nm->refusals++; return ZARC_DENIED; }
    }
    for (i = 0; i < count; i++) {
        struct zarc_nm_network *net = find(nm, networks[i]);
        bool duplicate = false;
        size_t j;
        for (j = 0; j < i; j++)
            if (networks[j] == networks[i]) duplicate = true;
        if (duplicate) continue;
        if (wake_one(nm, net, reason, now_ms, NULL) != ZARC_OK) return ZARC_CONFLICT;
        if (woken != NULL) (*woken)++;
    }
    return ZARC_OK;
}

enum zarc_result zarc_nm_awake(struct zarc_nm *nm, uint16_t network,
    uint32_t now_ms)
{
    struct zarc_nm_network *net;
    uint32_t elapsed;
    if (nm == NULL) return ZARC_INVALID;
    net = find(nm, network);
    if (net == NULL || net->lost) { nm->refusals++; return ZARC_UNAVAILABLE; }
    if (net->state != ZARC_NM_WAKE_REQUEST) return ZARC_CONFLICT;
    elapsed = now_ms - net->wake_requested_ms;
    net->wake_latency_ms = elapsed;
    net->state = ZARC_NM_AWAKE;
    if (elapsed > net->policy.wake_window_ms) {
        /* The wake did happen, but outside the admitted window: report it as
         * bounded-event expiry so a late wake is not counted as on time. */
        nm->expiries++;
        return ZARC_EXPIRED;
    }
    return ZARC_OK;
}

enum zarc_result zarc_nm_supervise(struct zarc_nm *nm, uint16_t network,
    uint32_t now_ms)
{
    struct zarc_nm_network *net;
    if (nm == NULL) return ZARC_INVALID;
    net = find(nm, network);
    if (net == NULL) { nm->refusals++; return ZARC_UNAVAILABLE; }
    if (net->state != ZARC_NM_WAKE_REQUEST) return ZARC_OK;
    if (now_ms - net->wake_requested_ms >= net->policy.wake_window_ms) {
        net->state = ZARC_NM_SLEEP;
        net->reasons = 0u;
        nm->expiries++;
        return ZARC_EXPIRED;
    }
    return ZARC_OK;
}

enum zarc_result zarc_nm_sleep(struct zarc_nm *nm, uint16_t network,
    uint32_t now_ms)
{
    struct zarc_nm_network *net;
    (void)now_ms;
    if (nm == NULL) return ZARC_INVALID;
    net = find(nm, network);
    if (net == NULL) { nm->refusals++; return ZARC_UNAVAILABLE; }
    if (net->state != ZARC_NM_AWAKE) return ZARC_CONFLICT;
    net->state = ZARC_NM_SLEEP;
    net->reasons = 0u;
    return ZARC_OK;
}

enum zarc_result zarc_nm_shutdown(struct zarc_nm *nm, uint16_t network)
{
    struct zarc_nm_network *net;
    if (nm == NULL) return ZARC_INVALID;
    net = find(nm, network);
    if (net == NULL) { nm->refusals++; return ZARC_UNAVAILABLE; }
    if (!net->policy.allow_shutdown) { nm->refusals++; return ZARC_DENIED; }
    net->state = ZARC_NM_SHUTDOWN;
    net->reasons = 0u;
    return ZARC_OK;
}

enum zarc_result zarc_nm_lost(struct zarc_nm *nm, uint16_t network)
{
    struct zarc_nm_network *net;
    if (nm == NULL) return ZARC_INVALID;
    net = find(nm, network);
    if (net == NULL) { nm->refusals++; return ZARC_UNAVAILABLE; }
    /* Only this network is affected; every other network keeps its state. */
    net->lost = true;
    net->state = ZARC_NM_SLEEP;
    net->reasons = 0u;
    return ZARC_OK;
}

enum zarc_result zarc_nm_restore(struct zarc_nm *nm, uint16_t network)
{
    struct zarc_nm_network *net;
    if (nm == NULL) return ZARC_INVALID;
    net = find(nm, network);
    if (net == NULL) { nm->refusals++; return ZARC_UNAVAILABLE; }
    if (!net->lost && net->state != ZARC_NM_SHUTDOWN) return ZARC_CONFLICT;
    net->lost = false;
    net->state = ZARC_NM_SLEEP;
    net->reasons = 0u;
    return ZARC_OK;
}

bool zarc_nm_available(const struct zarc_nm *nm, uint16_t network)
{
    const struct zarc_nm_network *net;
    if (nm == NULL) return false;
    net = find_const(nm, network);
    if (net == NULL || net->lost) return false;
    return net->state == ZARC_NM_AWAKE;
}

enum zarc_result zarc_nm_state_of(const struct zarc_nm *nm, uint16_t network,
    enum zarc_nm_state *state)
{
    const struct zarc_nm_network *net;
    if (nm == NULL || state == NULL) return ZARC_INVALID;
    net = find_const(nm, network);
    if (net == NULL) return ZARC_UNAVAILABLE;
    *state = net->state;
    return ZARC_OK;
}
