/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_OAIF_COMPATIBILITY_PREVIEW_H
#define ZARC_OAIF_COMPATIBILITY_PREVIEW_H
/* Test/engineering review only. No public runtime API or authority. */
#include "zarc/service_descriptor.h"
#include "zarc/interop_profile.h"

enum review_status {
    REVIEW_PREVIEW_ONLY, REVIEW_INVALID, REVIEW_UNSUPPORTED,
    REVIEW_PRECONDITION, REVIEW_DEADLINE, REVIEW_DEPENDENCY,
    REVIEW_IDENTITY, REVIEW_ROLE, REVIEW_DIRECTION, REVIEW_FEATURES,
    REVIEW_NATIVE_REFUSED
};

struct review_result {
    enum review_status status;
    bool native_called;
    enum zarc_result native_status;
    uint32_t value; /* Only PREVIEW_ONLY: requested health or native limit. */
};

static inline struct review_result review_refusal(enum review_status status)
{
    struct review_result r = {status, false, ZARC_INVALID, 0u};
    return r;
}

static inline bool review_health(enum zarc_service_health health)
{
    return health == ZARC_HEALTH_STOPPED || health == ZARC_HEALTH_READY ||
        health == ZARC_HEALTH_DEGRADED;
}

static inline int review_service_index(const struct zarc_registry *registry, uint16_t id)
{
    for (unsigned i = 0u; i < registry->count; ++i)
        if (registry->services[i].id == id) return (int)i;
    return -1;
}

static inline bool review_registry(const struct zarc_registry *registry)
{
    if (registry == NULL || !registry->declared || !registry->version ||
        !registry->count || registry->count > ZARC_DESCRIPTOR_MAX) return false;
    for (unsigned i = 0u; i < registry->count; ++i) {
        const struct zarc_service_descriptor *s = &registry->services[i];
        if (!s->id || s->version != registry->version ||
            review_service_index(registry, s->id) != (int)i ||
            s->dependency_count > ZARC_SERVICE_DEPS || !review_health(s->health) ||
            !s->transition_deadline_ms ||
            (unsigned)s->on_failure > (unsigned)ZARC_ON_FAILURE_RESTART) return false;
        for (unsigned j = 0u; j < s->dependency_count; ++j) {
            uint16_t d = s->dependencies[j];
            if (d == s->id || review_service_index(registry, d) < 0) return false;
            for (unsigned k = 0u; k < j; ++k)
                if (d == s->dependencies[k]) return false;
        }
    }
    /* Resolve the finite graph before invoking the recursive native reader. */
    unsigned done = 0u, all = (1u << registry->count) - 1u;
    while (done != all) {
        unsigned next = done;
        for (unsigned i = 0u; i < registry->count; ++i) {
            const struct zarc_service_descriptor *s = &registry->services[i];
            bool resolved = true;
            for (unsigned j = 0u; j < s->dependency_count; ++j) {
                unsigned d = (unsigned)review_service_index(registry, s->dependencies[j]);
                if (!(done & (1u << d))) resolved = false;
            }
            if (resolved) next |= 1u << i;
        }
        if (next == done) return false;
        done = next;
    }
    return true;
}

static inline bool review_effective_readiness(const struct zarc_registry *registry)
{
    for (unsigned i = 0u; i < registry->count; ++i) {
        bool ready = false;
        const struct zarc_service_descriptor *s = &registry->services[i];
        if (s->health == ZARC_HEALTH_READY &&
            (zarc_registry_ready(registry, s->id, &ready) != ZARC_OK || !ready))
            return false;
    }
    return true;
}

/* The version and timestamps refer to a caller-declared local snapshot.
 * This is not a governed configuration identity or calibrated clock. */
struct review_lifecycle_request {
    uint32_t version;
    uint16_t id;
    enum zarc_service_health target;
    uint64_t start_ms, completion_ms, previous_completion_ms;
    bool previous_completion_known, preconditions;
};

static inline struct review_result review_lifecycle_preview(
    const struct zarc_registry *registry, const struct review_lifecycle_request *request)
{
    if (!review_registry(registry) || request == NULL || !request->version ||
        !request->id || request->start_ms > UINT32_MAX ||
        request->completion_ms > UINT32_MAX ||
        request->completion_ms < request->start_ms ||
        (request->previous_completion_known &&
         (request->previous_completion_ms > UINT32_MAX ||
          request->completion_ms < request->previous_completion_ms)))
        return review_refusal(REVIEW_INVALID);
    if (request->version != registry->version)
        return review_refusal(REVIEW_IDENTITY);
    int index = review_service_index(registry, request->id);
    if (index < 0) return review_refusal(REVIEW_IDENTITY);
    const struct zarc_service_descriptor *s = &registry->services[index];
    if (!request->preconditions) return review_refusal(REVIEW_PRECONDITION);
    if (request->completion_ms - request->start_ms > s->transition_deadline_ms)
        return review_refusal(REVIEW_DEADLINE);
    /* Only these explicit edges are shared by the two vocabularies.
     * STARTING and FAILED do not have a native descriptor equivalent. */
    bool edge = (s->health == ZARC_HEALTH_READY &&
                 (request->target == ZARC_HEALTH_STOPPED ||
                  request->target == ZARC_HEALTH_DEGRADED)) ||
                (s->health == ZARC_HEALTH_DEGRADED &&
                 (request->target == ZARC_HEALTH_STOPPED ||
                  request->target == ZARC_HEALTH_READY));
    if (!edge) return review_refusal(REVIEW_UNSUPPORTED);
    if (!review_effective_readiness(registry))
        return review_refusal(REVIEW_DEPENDENCY);
    /* Predict whether a cascade would be required. Refuse rather than
     * silently changing additional services or claiming state equivalence. */
    struct zarc_registry proposed = *registry;
    proposed.services[index].health = request->target;
    if (!review_effective_readiness(&proposed))
        return review_refusal(REVIEW_DEPENDENCY);
    struct zarc_registry local = *registry;
    enum zarc_result native = zarc_service_transition(&local, request->id,
        request->target, true, (uint32_t)request->start_ms,
        (uint32_t)request->completion_ms);
    struct review_result r = {REVIEW_NATIVE_REFUSED, true, native, 0u};
    if (native != ZARC_OK || local.refusals != registry->refusals ||
        local.count != registry->count || local.version != registry->version ||
        local.declared != registry->declared) return r;
    for (unsigned i = 0u; i < local.count; ++i)
        if (local.services[i].health != proposed.services[i].health ||
            local.services[i].restarts != registry->services[i].restarts) return r;
    r.status = REVIEW_PREVIEW_ONLY;
    r.value = (uint32_t)request->target;
    return r;
}

/* An explicitly selected LOCAL profile must be identical to the expected
 * snapshot. A numeric semantics ID is NOT an OAIF artifact digest.
 * This preview is a separate native gate, not endpoint negotiation. */
struct review_provider_request {
    struct zarc_interop_profile expected;
    uint32_t roles;
    enum zarc_interop_direction direction;
};

static inline bool review_profile_equal(const struct zarc_interop_profile *a,
    const struct zarc_interop_profile *b)
{
    return a->peer == b->peer && a->version == b->version &&
        a->direction == b->direction && a->role_mask == b->role_mask &&
        a->mandatory == b->mandatory && a->realized == b->realized &&
        a->limit == b->limit && a->semantics == b->semantics;
}

static inline struct review_result review_provider_preview(
    const struct zarc_interop_binding *binding, const struct review_provider_request *request)
{
    if (binding == NULL || request == NULL || !binding->count ||
        binding->count > ZARC_INTEROP_PROFILES ||
        (binding->linked && (binding->lost || binding->active >= binding->count ||
         binding->active_peer != binding->profiles[binding->active].peer)) ||
        !request->roles || request->expected.peer > (uint16_t)ZARC_PEER_NETWORK ||
        !request->expected.version ||
        (unsigned)request->direction < (unsigned)ZARC_INTEROP_RECEIVE ||
        (unsigned)request->direction > (unsigned)ZARC_INTEROP_EXCHANGE)
        return review_refusal(REVIEW_INVALID);
    const struct zarc_interop_profile *profile = NULL;
    for (unsigned i = 0u; i < binding->count; ++i) {
        const struct zarc_interop_profile *p = &binding->profiles[i];
        if (p->peer > (uint16_t)ZARC_PEER_NETWORK || !p->version ||
            (unsigned)p->direction < (unsigned)ZARC_INTEROP_RECEIVE ||
            (unsigned)p->direction > (unsigned)ZARC_INTEROP_EXCHANGE ||
            !p->role_mask || !p->mandatory || !p->limit || !p->semantics ||
            (p->realized & ~p->mandatory)) return review_refusal(REVIEW_INVALID);
        for (unsigned j = 0u; j < i; ++j)
            if (p->peer == binding->profiles[j].peer &&
                p->version == binding->profiles[j].version)
                return review_refusal(REVIEW_INVALID);
        if (p->peer == request->expected.peer && p->version == request->expected.version)
            profile = p;
    }
    if (profile == NULL || !review_profile_equal(profile, &request->expected))
        return review_refusal(REVIEW_IDENTITY);
    if (profile->mandatory != profile->realized)
        return review_refusal(REVIEW_FEATURES);
    /* Unlike the legacy native nonzero intersection predicate, the preview
     * requires every requested role bit to be present. */
    if ((profile->role_mask & request->roles) != request->roles)
        return review_refusal(REVIEW_ROLE);
    if (profile->direction != ZARC_INTEROP_EXCHANGE &&
        profile->direction != request->direction)
        return review_refusal(REVIEW_DIRECTION);
    /* No live binding mutation, provider I/O or authorization grant. */
    struct zarc_interop_binding local = *binding;
    uint32_t missing = 0u, limit = 0u;
    enum zarc_result native = zarc_interop_admit(&local,
        (enum zarc_interop_peer)profile->peer, profile->version, request->roles, &missing);
    struct review_result r = {REVIEW_NATIVE_REFUSED, true, native, 0u};
    if (native != ZARC_OK || missing || !local.linked || local.lost ||
        local.active >= local.count ||
        !review_profile_equal(&local.profiles[local.active], profile)) return r;
    native = zarc_interop_exchange(&local, request->direction, &limit);
    r.native_status = native;
    if (native != ZARC_OK || limit != profile->limit) return r;
    r.status = REVIEW_PREVIEW_ONLY;
    r.value = limit;
    return r;
}
#endif
