/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/host_adapter.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0u) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static bool named(const char *text) { return text != NULL && text[0] != '\0'; }

static struct zarc_host_assumption *find_assumption(struct zarc_host_session *session,
    const char *key)
{
    size_t i;
    for (i = 0; i < session->assumption_count && i < ZARC_HOST_ASSUMPTIONS; i++)
        if (strcmp(session->assumptions[i].key, key) == 0)
            return &session->assumptions[i];
    return NULL;
}

enum zarc_result zarc_host_open(struct zarc_host_session *session, uint32_t now_ms)
{
    if (session == NULL) return ZARC_INVALID;
    memset(session, 0, sizeof(*session));
    session->epoch = 1u;
    session->opened_ms = now_ms;
    session->open = true;
    session->snapshot_current = false;
    return ZARC_OK;
}

enum zarc_result zarc_host_snapshot(struct zarc_host_session *session)
{
    if (session == NULL || !session->open) return ZARC_INVALID;
    if (session->epoch == 0u) return ZARC_INVALID;
    session->snapshot_current = true;
    return ZARC_OK;
}

enum zarc_result zarc_host_assume(struct zarc_host_session *session, const char *key)
{
    struct zarc_host_assumption *slot;
    if (session == NULL || !session->open) return ZARC_INVALID;
    if (!named(key) || strlen(key) >= ZARC_HOST_NAME_MAX) return ZARC_INVALID;
    if (!session->snapshot_current) return ZARC_UNAVAILABLE;
    if (find_assumption(session, key) != NULL) return ZARC_CONFLICT;
    if (session->assumption_count >= ZARC_HOST_ASSUMPTIONS) return ZARC_FULL;
    slot = &session->assumptions[session->assumption_count];
    copy_text(slot->key, ZARC_HOST_NAME_MAX, key);
    slot->epoch = session->epoch;
    slot->valid = true;
    session->assumption_count++;
    return ZARC_OK;
}

bool zarc_host_value_valid(const struct zarc_host_session *session, const char *key)
{
    size_t i;
    if (session == NULL || !session->open || !session->snapshot_current) return false;
    if (!named(key)) return false;
    for (i = 0; i < session->assumption_count && i < ZARC_HOST_ASSUMPTIONS; i++)
        if (strcmp(session->assumptions[i].key, key) == 0)
            return session->assumptions[i].valid &&
                session->assumptions[i].epoch == session->epoch;
    return false;
}

enum zarc_result zarc_host_restart(struct zarc_host_session *session, uint32_t now_ms)
{
    size_t i;
    if (session == NULL || !session->open) return ZARC_INVALID;
    for (i = 0; i < session->assumption_count && i < ZARC_HOST_ASSUMPTIONS; i++) {
        if (session->assumptions[i].valid) {
            session->assumptions[i].valid = false;
            session->invalidations++;
        }
    }
    /* The old epoch's assumptions are dropped, not carried into the new one. */
    session->assumption_count = 0;
    session->epoch++;
    session->opened_ms = now_ms;
    session->snapshot_current = false;
    session->restarts++;
    return ZARC_OK;
}

static struct zarc_guest_readiness_report *find_guest(
    struct zarc_shutdown_coordination *coord, const char *guest)
{
    size_t i;
    for (i = 0; i < coord->guest_count && i < ZARC_HOST_GUESTS; i++)
        if (strcmp(coord->guests[i].name, guest) == 0)
            return &coord->guests[i];
    return NULL;
}

enum zarc_result zarc_shutdown_register(struct zarc_shutdown_coordination *coord,
    const char *guest, uint32_t coordination_ms)
{
    struct zarc_guest_readiness_report *slot;
    if (coord == NULL) return ZARC_INVALID;
    if (!named(guest) || strlen(guest) >= ZARC_HOST_NAME_MAX) return ZARC_INVALID;
    if (coordination_ms == 0u) return ZARC_INVALID;
    if (find_guest(coord, guest) != NULL) return ZARC_CONFLICT;
    if (coord->guest_count >= ZARC_HOST_GUESTS) return ZARC_FULL;
    slot = &coord->guests[coord->guest_count];
    memset(slot, 0, sizeof(*slot));
    copy_text(slot->name, ZARC_HOST_NAME_MAX, guest);
    slot->readiness = ZARC_GUEST_UNKNOWN;
    slot->registered = true;
    coord->guest_count++;
    coord->coordination_ms = coordination_ms;
    return ZARC_OK;
}

enum zarc_result zarc_shutdown_report(struct zarc_shutdown_coordination *coord,
    const char *guest, enum zarc_guest_readiness readiness, uint32_t now_ms)
{
    struct zarc_guest_readiness_report *slot;
    if (coord == NULL || !named(guest)) return ZARC_INVALID;
    if (readiness != ZARC_GUEST_READY && readiness != ZARC_GUEST_NOT_READY)
        return ZARC_INVALID;
    slot = find_guest(coord, guest);
    if (slot == NULL) return ZARC_UNAVAILABLE;
    slot->readiness = readiness;
    slot->reported_ms = now_ms;
    return ZARC_OK;
}

enum zarc_result zarc_shutdown_begin(struct zarc_shutdown_coordination *coord,
    uint32_t now_ms)
{
    if (coord == NULL) return ZARC_INVALID;
    if (coord->guest_count == 0u || coord->coordination_ms == 0u) return ZARC_INVALID;
    if (coord->began) return ZARC_CONFLICT;
    coord->began = true;
    coord->began_ms = now_ms;
    return ZARC_OK;
}

enum zarc_result zarc_shutdown_poll(struct zarc_shutdown_coordination *coord,
    uint32_t now_ms, char *status, size_t capacity)
{
    size_t i;
    bool all_ready = true;
    if (coord == NULL || status == NULL || capacity == 0u) return ZARC_INVALID;
    if (!coord->began) return ZARC_INVALID;
    for (i = 0; i < coord->guest_count && i < ZARC_HOST_GUESTS; i++) {
        const struct zarc_guest_readiness_report *slot = &coord->guests[i];
        if (!slot->registered) continue;
        if (slot->readiness != ZARC_GUEST_READY) { all_ready = false; continue; }
        if (now_ms - slot->reported_ms > coord->coordination_ms) all_ready = false;
    }
    if (all_ready) {
        copy_text(status, capacity, "ready");
        coord->began = false;
        return ZARC_OK;
    }
    if (now_ms - coord->began_ms > coord->coordination_ms) {
        coord->began = false;
        coord->fallbacks++;
        copy_text(status, capacity, "fallback:unready");
        return ZARC_EXPIRED;
    }
    copy_text(status, capacity, "pending");
    return ZARC_UNAVAILABLE;
}

static struct zarc_host_node *find_node(struct zarc_host_topology *topology,
    const char *node)
{
    size_t i;
    for (i = 0; i < topology->node_count && i < ZARC_HOST_NODES; i++)
        if (strcmp(topology->nodes[i].name, node) == 0)
            return &topology->nodes[i];
    return NULL;
}

enum zarc_result zarc_host_node_add(struct zarc_host_topology *topology,
    const char *node, uint32_t recovery_rank)
{
    size_t i;
    struct zarc_host_node *slot;
    if (topology == NULL) return ZARC_INVALID;
    if (!named(node) || strlen(node) >= ZARC_HOST_NAME_MAX) return ZARC_INVALID;
    if (recovery_rank == 0u) return ZARC_INVALID;
    if (find_node(topology, node) != NULL) return ZARC_CONFLICT;
    for (i = 0; i < topology->node_count && i < ZARC_HOST_NODES; i++)
        if (topology->nodes[i].recovery_rank == recovery_rank) return ZARC_INVALID;
    if (topology->node_count >= ZARC_HOST_NODES) return ZARC_FULL;
    slot = &topology->nodes[topology->node_count];
    memset(slot, 0, sizeof(*slot));
    copy_text(slot->name, ZARC_HOST_NAME_MAX, node);
    slot->recovery_rank = recovery_rank;
    topology->node_count++;
    return ZARC_OK;
}

enum zarc_result zarc_host_node_available(struct zarc_host_topology *topology,
    const char *node, enum zarc_host_phase phase, bool available)
{
    struct zarc_host_node *slot;
    if (topology == NULL || !named(node)) return ZARC_INVALID;
    if ((unsigned)phase >= ZARC_HOST_PHASES) return ZARC_INVALID;
    slot = find_node(topology, node);
    if (slot == NULL) return ZARC_UNAVAILABLE;
    if (available)
        slot->available_mask |= 1u << (unsigned)phase;
    else
        slot->available_mask &= ~(1u << (unsigned)phase);
    return ZARC_OK;
}

bool zarc_host_phase_available(const struct zarc_host_topology *topology,
    enum zarc_host_phase phase)
{
    size_t i;
    if (topology == NULL || (unsigned)phase >= ZARC_HOST_PHASES) return false;
    if (topology->node_count == 0u) return false;
    for (i = 0; i < topology->node_count && i < ZARC_HOST_NODES; i++)
        if ((topology->nodes[i].available_mask & (1u << (unsigned)phase)) == 0u)
            return false;
    return true;
}

enum zarc_result zarc_host_recovery_order(const struct zarc_host_topology *topology,
    char (*names)[ZARC_HOST_NAME_MAX], size_t capacity, size_t *count)
{
    size_t i;
    uint32_t rank;
    size_t written = 0;
    if (topology == NULL || names == NULL || count == NULL) return ZARC_INVALID;
    if (topology->node_count == 0u) return ZARC_UNAVAILABLE;
    if (capacity < topology->node_count) return ZARC_FULL;
    for (rank = 1u; written < topology->node_count; rank++) {
        bool found = false;
        for (i = 0; i < topology->node_count && i < ZARC_HOST_NODES; i++) {
            if (topology->nodes[i].recovery_rank != rank) continue;
            copy_text(names[written], ZARC_HOST_NAME_MAX, topology->nodes[i].name);
            written++;
            found = true;
        }
        if (!found) break;
    }
    if (written != topology->node_count) return ZARC_INCOMPATIBLE;
    *count = written;
    return ZARC_OK;
}
