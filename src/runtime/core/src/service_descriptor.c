/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/service_descriptor.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0u) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static struct zarc_service_descriptor *find(struct zarc_registry *registry,
    uint16_t id)
{
    size_t i;
    for (i = 0; i < registry->count && i < ZARC_DESCRIPTOR_MAX; i++)
        if (registry->services[i].id == id) return &registry->services[i];
    return NULL;
}

static bool terminated(const char *text, size_t cap)
{
    size_t i;
    for (i = 0; i < cap; i++)
        if (text[i] == '\0') return true;
    return false;
}

static const struct zarc_service_descriptor *find_const(
    const struct zarc_registry *registry, uint16_t id)
{
    size_t i;
    for (i = 0; i < registry->count && i < ZARC_DESCRIPTOR_MAX; i++)
        if (registry->services[i].id == id) return &registry->services[i];
    return NULL;
}

static bool node_ready(const struct zarc_registry *registry,
    const struct zarc_service_descriptor *service, unsigned depth);

/* Dependencies are checked recursively, so a ready chain cannot hide a
 * not-ready dependency further down. */
static bool dependencies_ready(const struct zarc_registry *registry,
    const struct zarc_service_descriptor *service, unsigned depth)
{
    size_t i;
    if (depth > ZARC_DESCRIPTOR_MAX) return false;
    for (i = 0; i < service->dependency_count && i < ZARC_SERVICE_DEPS; i++) {
        const struct zarc_service_descriptor *dependency =
            find_const(registry, service->dependencies[i]);
        if (dependency == NULL) return false;
        if (!node_ready(registry, dependency, depth + 1u)) return false;
    }
    return true;
}

static bool node_ready(const struct zarc_registry *registry,
    const struct zarc_service_descriptor *service, unsigned depth)
{
    if (service->health != ZARC_HEALTH_READY) return false;
    return dependencies_ready(registry, service, depth);
}

static size_t index_of(const struct zarc_registry *registry, uint16_t id)
{
    size_t i;
    for (i = 0; i < registry->count && i < ZARC_DESCRIPTOR_MAX; i++)
        if (registry->services[i].id == id) return i;
    return ZARC_DESCRIPTOR_MAX;
}

/* Bounded reachability over the registered graph, entered at start_id, looking
 * for a path back to the descriptor being added. A registered node that already
 * names candidate_id in its dependency list closes the loop even though
 * candidate_id is not registered yet -- declaring that forward dependency is
 * precisely how a cycle comes into existence. Each descriptor index is enqueued
 * at most once, so a graph that already holds a cycle from outside this API
 * still terminates. */
static bool reaches_candidate(const struct zarc_registry *registry,
    uint16_t start_id, uint16_t candidate_id)
{
    size_t queue[ZARC_DESCRIPTOR_MAX];
    bool enqueued[ZARC_DESCRIPTOR_MAX];
    size_t head = 0, tail = 0, start;
    memset(enqueued, 0, sizeof(enqueued));
    start = index_of(registry, start_id);
    if (start >= ZARC_DESCRIPTOR_MAX) return false;
    queue[tail++] = start;
    enqueued[start] = true;
    while (head < tail) {
        const struct zarc_service_descriptor *node =
            &registry->services[queue[head++]];
        size_t i;
        for (i = 0; i < node->dependency_count && i < ZARC_SERVICE_DEPS; i++) {
            size_t next;
            if (node->dependencies[i] == candidate_id) return true;
            next = index_of(registry, node->dependencies[i]);
            if (next >= ZARC_DESCRIPTOR_MAX || enqueued[next]) continue;
            enqueued[next] = true;
            queue[tail++] = next;
        }
    }
    return false;
}

static bool closes_cycle(const struct zarc_registry *registry,
    const struct zarc_service_descriptor *service)
{
    size_t i;
    for (i = 0; i < service->dependency_count && i < ZARC_SERVICE_DEPS; i++) {
        if (reaches_candidate(registry, service->dependencies[i], service->id))
            return true;
    }
    return false;
}

enum zarc_result zarc_registry_declare(struct zarc_registry *registry,
    uint32_t version)
{
    if (registry == NULL) return ZARC_INVALID;
    if (version == 0u) return ZARC_INVALID;
    memset(registry, 0, sizeof(*registry));
    registry->version = version;
    registry->declared = true;
    return ZARC_OK;
}

enum zarc_result zarc_registry_add(struct zarc_registry *registry,
    const struct zarc_service_descriptor *service)
{
    struct zarc_service_descriptor *slot;
    size_t i;
    if (registry == NULL || service == NULL || !registry->declared)
        return ZARC_INVALID;
    if (service->id == 0u) return ZARC_INVALID;
    if (service->name[0] == '\0') return ZARC_INVALID;
    if (!terminated(service->name, ZARC_SERVICE_NAME_MAX)) return ZARC_INVALID;
    if (service->dependency_count > ZARC_SERVICE_DEPS) return ZARC_INVALID;
    if (service->transition_deadline_ms == 0u) return ZARC_INVALID;
    if (service->cpu_budget_us == 0u || service->memory_budget_bytes == 0u)
        return ZARC_INVALID;
    for (i = 0; i < service->dependency_count; i++) {
        if (service->dependencies[i] == 0u) return ZARC_INVALID;
        if (service->dependencies[i] == service->id) return ZARC_INVALID;
    }
    /* A descriptor generated for another registry version does not belong. */
    if (service->version != registry->version) {
        registry->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    if (find(registry, service->id) != NULL) return ZARC_CONFLICT;
    if (registry->count >= ZARC_DESCRIPTOR_MAX) return ZARC_FULL;
    /* A dependency graph that closes on the descriptor being registered is
     * refused where it is created. The readiness depth guard would otherwise
     * only report the whole chain as not-ready, with no cause an operator can
     * distinguish from a missing dependency. Forward declarations of ids that
     * are not registered yet stay admissible. */
    if (closes_cycle(registry, service)) {
        registry->cycles++;
        return ZARC_CONFLICT;
    }
    slot = &registry->services[registry->count];
    *slot = *service;
    copy_text(slot->name, ZARC_SERVICE_NAME_MAX, service->name);
    registry->count++;
    return ZARC_OK;
}

enum zarc_result zarc_registry_resolve(const struct zarc_registry *registry,
    uint16_t id, const struct zarc_service_descriptor **service)
{
    if (registry == NULL || service == NULL || !registry->declared)
        return ZARC_INVALID;
    *service = find_const(registry, id);
    return *service == NULL ? ZARC_UNAVAILABLE : ZARC_OK;
}

enum zarc_result zarc_registry_ready(const struct zarc_registry *registry,
    uint16_t id, bool *ready)
{
    const struct zarc_service_descriptor *service;
    if (registry == NULL || ready == NULL) return ZARC_INVALID;
    service = find_const(registry, id);
    if (service == NULL) { *ready = false; return ZARC_UNAVAILABLE; }
    *ready = node_ready(registry, service, 0u);
    return ZARC_OK;
}

enum zarc_result zarc_service_transition(struct zarc_registry *registry,
    uint16_t id, enum zarc_service_health target, bool preconditions_met,
    uint32_t started_ms, uint32_t now_ms)
{
    struct zarc_service_descriptor *service;
    if (registry == NULL || !registry->declared) return ZARC_INVALID;
    if ((unsigned)target > (unsigned)ZARC_HEALTH_READY) return ZARC_INVALID;
    service = find(registry, id);
    if (service == NULL) { registry->refusals++; return ZARC_UNAVAILABLE; }
    if (service->health == target) return ZARC_CONFLICT;
    if (now_ms - started_ms > service->transition_deadline_ms) {
        /* The allocated failure disposition decides where an expired
         * transition lands; it never reports the intended target. */
        switch (service->on_failure) {
        case ZARC_ON_FAILURE_HOLD:
            break;
        case ZARC_ON_FAILURE_RESTART:
            service->health = ZARC_HEALTH_STOPPED;
            service->restarts++;
            break;
        case ZARC_ON_FAILURE_STOP:
        default:
            service->health = ZARC_HEALTH_STOPPED;
            break;
        }
        registry->refusals++;
        return ZARC_EXPIRED;
    }
    if (target == ZARC_HEALTH_READY) {
        if (!preconditions_met) { registry->refusals++; return ZARC_DENIED; }
        /* Readiness of the target depends on the dependencies, whatever the
         * caller believes about its own preconditions. */
        if (!dependencies_ready(registry, service, 0u)) {
            registry->refusals++;
            return ZARC_UNAVAILABLE;
        }
    }
    service->health = target;
    return ZARC_OK;
}

enum zarc_result zarc_registry_visibility(const struct zarc_registry *registry,
    uint16_t id, enum zarc_access_class granted, struct zarc_visibility *view)
{
    const struct zarc_service_descriptor *service;
    if (registry == NULL || view == NULL) return ZARC_INVALID;
    memset(view, 0, sizeof(*view));
    service = find_const(registry, id);
    if (service == NULL) {
        view->limited = true;
        view->required = ZARC_ACCESS_RESTRICTED;
        return ZARC_UNAVAILABLE;
    }
    view->required = service->access;
    if (granted < service->access) {
        /* The detail is explicitly limited, never silently healthy. */
        view->visible = false;
        view->limited = true;
        return ZARC_DENIED;
    }
    view->visible = true;
    view->limited = false;
    return ZARC_OK;
}
