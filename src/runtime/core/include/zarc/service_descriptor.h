/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_SERVICE_DESCRIPTOR_H
#define ZARC_SERVICE_DESCRIPTOR_H

#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate versioned service registry, lifecycle table and engineering
 * visibility contract (ZARC-SVC-001, ZARC-SVC-011, ZARC-SVC-028).
 *
 * Every selected service publishes one descriptor with stable identity,
 * dependencies, readiness, access classification and resource budget. A
 * lifecycle transition declares its preconditions, deadline and failure
 * disposition, and a service is never reported ready while a mandatory
 * dependency is unavailable. Engineering visibility is denied by default and a
 * missing detail is reported as an explicit limit, never as healthy state.
 * No I/O. */

#define ZARC_DESCRIPTOR_MAX 8u
#define ZARC_SERVICE_NAME_MAX 24u
#define ZARC_SERVICE_DEPS 3u

enum zarc_service_health {
    ZARC_HEALTH_UNAVAILABLE = 0,
    ZARC_HEALTH_STOPPED,
    ZARC_HEALTH_DEGRADED,
    ZARC_HEALTH_READY
};

enum zarc_access_class {
    ZARC_ACCESS_PUBLIC = 0,
    ZARC_ACCESS_ENGINEERING,
    ZARC_ACCESS_RESTRICTED
};

enum zarc_failure_disposition {
    ZARC_ON_FAILURE_STOP = 0,
    ZARC_ON_FAILURE_HOLD,
    ZARC_ON_FAILURE_RESTART
};

struct zarc_service_descriptor {
    uint16_t id;
    uint32_t version;
    char name[ZARC_SERVICE_NAME_MAX];
    uint16_t dependencies[ZARC_SERVICE_DEPS];
    uint8_t dependency_count;
    enum zarc_service_health health;
    enum zarc_access_class access;
    enum zarc_failure_disposition on_failure;
    uint32_t transition_deadline_ms;
    uint32_t cpu_budget_us;
    uint32_t memory_budget_bytes;
    uint32_t bandwidth_budget_bps;
    uint32_t restarts;
};

struct zarc_registry {
    struct zarc_service_descriptor services[ZARC_DESCRIPTOR_MAX];
    uint8_t count;
    uint32_t version;
    uint32_t refusals;
    bool declared;
    /* Add-time dependency-cycle refusals, counted separately from the version
     * and policy refusals in refusals (MD-D1-03). Appended last, so no existing
     * field moves. */
    uint32_t cycles;
};

/* The explicit limit reported when a view is not authorized for a detail. */
struct zarc_visibility {
    bool visible;
    bool limited;
    enum zarc_access_class required;
};

/* A registry is declared with a non-zero version; every descriptor and every
 * dependency has to belong to that same version. */
enum zarc_result zarc_registry_declare(struct zarc_registry *registry,
    uint32_t version);
/* Identifier and name are unique and non-zero; budgets and the transition
 * deadline are mandatory, a service cannot depend on itself, and a dependency
 * graph that closes on this descriptor is refused with ZARC_CONFLICT. Declaring
 * a dependency on an identifier that is not registered yet stays admissible: it
 * blocks readiness instead of being a cycle. */
enum zarc_result zarc_registry_add(struct zarc_registry *registry,
    const struct zarc_service_descriptor *service);
enum zarc_result zarc_registry_resolve(const struct zarc_registry *registry,
    uint16_t id, const struct zarc_service_descriptor **service);
/* READY only when every declared dependency resolves and is READY. A missing
 * or not-ready mandatory dependency blocks readiness (ZARC-SYS-006). */
enum zarc_result zarc_registry_ready(const struct zarc_registry *registry,
    uint16_t id, bool *ready);
/* A transition is refused when its preconditions are not met, when a READY
 * target has a dependency that is not ready, and when its deadline has
 * already passed. On deadline expiry the declared failure disposition is
 * applied and reported with the resulting state. */
enum zarc_result zarc_service_transition(struct zarc_registry *registry,
    uint16_t id, enum zarc_service_health target, bool preconditions_met,
    uint32_t started_ms, uint32_t now_ms);
/* Bounded, provenance-bearing visibility: the required access class is always
 * reported and an unauthorized detail is explicitly limited, not hidden. */
enum zarc_result zarc_registry_visibility(const struct zarc_registry *registry,
    uint16_t id, enum zarc_access_class granted, struct zarc_visibility *view);
#ifdef __cplusplus
}
#endif
#endif
