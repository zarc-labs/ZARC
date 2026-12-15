/* SPDX-License-Identifier: MIT */
#include "zarc/service_descriptor.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_service_descriptor descriptor(uint16_t id, const char *name,
    uint32_t version)
{
    struct zarc_service_descriptor service;
    memset(&service, 0, sizeof(service));
    service.id = id;
    service.version = version;
    service.health = ZARC_HEALTH_UNAVAILABLE;
    service.access = ZARC_ACCESS_PUBLIC;
    service.on_failure = ZARC_ON_FAILURE_STOP;
    service.transition_deadline_ms = 100u;
    service.cpu_budget_us = 500u;
    service.memory_budget_bytes = 4096u;
    service.bandwidth_budget_bps = 1000u;
    memcpy(service.name, name, strlen(name) + 1u);
    return service;
}

static void test_registration(void)
{
    struct zarc_registry registry;
    struct zarc_service_descriptor service;
    const struct zarc_service_descriptor *resolved = NULL;
    memset(&registry, 0, sizeof(registry));

    service = descriptor(1u, "vehicle", 3u);
    CHECK(zarc_registry_add(&registry, &service) == ZARC_INVALID);
    CHECK(zarc_registry_declare(&registry, 0u) == ZARC_INVALID);
    CHECK(zarc_registry_declare(&registry, 3u) == ZARC_OK);
    CHECK(registry.version == 3u);

    service = descriptor(0u, "vehicle", 3u);
    CHECK(zarc_registry_add(&registry, &service) == ZARC_INVALID);
    service = descriptor(1u, "", 3u);
    CHECK(zarc_registry_add(&registry, &service) == ZARC_INVALID);
    service = descriptor(1u, "vehicle", 3u);
    service.transition_deadline_ms = 0u;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_INVALID);
    service = descriptor(1u, "vehicle", 3u);
    service.memory_budget_bytes = 0u;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_INVALID);
    service = descriptor(1u, "vehicle", 3u);
    service.dependency_count = 1u;
    service.dependencies[0] = 1u;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_INVALID);
    service = descriptor(1u, "vehicle", 3u);
    service.dependency_count = 1u;
    service.dependencies[0] = 0u;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_INVALID);
    /* A descriptor for another registry version is a version mismatch. */
    service = descriptor(1u, "vehicle", 2u);
    CHECK(zarc_registry_add(&registry, &service) == ZARC_INCOMPATIBLE);
    CHECK(registry.refusals == 1u);

    service = descriptor(1u, "vehicle", 3u);
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);
    CHECK(zarc_registry_add(&registry, &service) == ZARC_CONFLICT);
    CHECK(zarc_registry_resolve(&registry, 1u, &resolved) == ZARC_OK);
    CHECK(resolved != NULL);
    CHECK(strcmp(resolved->name, "vehicle") == 0);
    CHECK(zarc_registry_resolve(&registry, 9u, &resolved) == ZARC_UNAVAILABLE);
}

static void test_readiness(void)
{
    struct zarc_registry registry;
    struct zarc_service_descriptor service;
    bool ready = true;
    memset(&registry, 0, sizeof(registry));
    CHECK(zarc_registry_declare(&registry, 1u) == ZARC_OK);

    service = descriptor(1u, "sensor", 1u);
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);
    service = descriptor(2u, "fusion", 1u);
    service.dependency_count = 1u;
    service.dependencies[0] = 1u;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);
    /* A declared dependency that is not resolved blocks readiness. */
    service = descriptor(3u, "orphan", 1u);
    service.dependency_count = 1u;
    service.dependencies[0] = 42u;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);

    CHECK(zarc_registry_ready(&registry, 1u, &ready) == ZARC_OK);
    CHECK(ready == false);
    CHECK(zarc_registry_ready(&registry, 3u, &ready) == ZARC_OK);
    CHECK(ready == false);
    CHECK(zarc_registry_ready(&registry, 9u, &ready) == ZARC_UNAVAILABLE);
    CHECK(ready == false);

    /* Bring the leaf ready, then the dependent becomes ready too. */
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_READY, true, 1000u,
        1010u) == ZARC_OK);
    CHECK(zarc_registry_ready(&registry, 1u, &ready) == ZARC_OK);
    CHECK(ready == true);
    CHECK(zarc_service_transition(&registry, 2u, ZARC_HEALTH_READY, true, 1000u,
        1010u) == ZARC_OK);
    CHECK(zarc_registry_ready(&registry, 2u, &ready) == ZARC_OK);
    CHECK(ready == true);
    /* Stopping the leaf degrades the dependent's readiness. */
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_STOPPED, true,
        2000u, 2010u) == ZARC_OK);
    CHECK(zarc_registry_ready(&registry, 2u, &ready) == ZARC_OK);
    CHECK(ready == false);
}

static void test_transitions(void)
{
    struct zarc_registry registry;
    struct zarc_service_descriptor service;
    const struct zarc_service_descriptor *resolved = NULL;
    memset(&registry, 0, sizeof(registry));
    CHECK(zarc_registry_declare(&registry, 5u) == ZARC_OK);
    service = descriptor(1u, "actuator", 5u);
    service.transition_deadline_ms = 50u;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);

    CHECK(zarc_service_transition(&registry, 1u, (enum zarc_service_health)9,
        true, 1000u, 1010u) == ZARC_INVALID);
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_UNAVAILABLE, true,
        1000u, 1010u) == ZARC_CONFLICT);
    /* Preconditions are mandatory before readiness. */
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_STOPPED, true, 1000u,
        1010u) == ZARC_OK);
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_READY, false, 1000u,
        1010u) == ZARC_DENIED);
    /* A transition that overruns its deadline lands in the declared
     * disposition, not in the requested state. */
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_READY, true, 1000u,
        1060u) == ZARC_EXPIRED);
    CHECK(zarc_registry_resolve(&registry, 1u, &resolved) == ZARC_OK);
    CHECK(resolved->health == ZARC_HEALTH_STOPPED);
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_READY, true, 1000u,
        1050u) == ZARC_OK);
    CHECK(zarc_registry_resolve(&registry, 1u, &resolved) == ZARC_OK);
    CHECK(resolved->health == ZARC_HEALTH_READY);
    /* Degraded and unavailable stay distinguishable from ready. */
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_DEGRADED, true,
        1100u, 1110u) == ZARC_OK);
    CHECK(resolved->health == ZARC_HEALTH_DEGRADED);
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_UNAVAILABLE, true,
        1100u, 1110u) == ZARC_OK);
    CHECK(resolved->health == ZARC_HEALTH_UNAVAILABLE);
    CHECK(zarc_service_transition(&registry, 7u, ZARC_HEALTH_READY, true, 1000u,
        1010u) == ZARC_UNAVAILABLE);
}

static void test_failure_disposition(void)
{
    struct zarc_registry registry;
    struct zarc_service_descriptor service;
    const struct zarc_service_descriptor *resolved = NULL;
    memset(&registry, 0, sizeof(registry));
    CHECK(zarc_registry_declare(&registry, 1u) == ZARC_OK);
    service = descriptor(1u, "hold", 1u);
    service.transition_deadline_ms = 10u;
    service.on_failure = ZARC_ON_FAILURE_HOLD;
    service.health = ZARC_HEALTH_READY;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);
    /* An expiry that holds simply leaves the current state untouched. */
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_DEGRADED, true,
        1000u, 1100u) == ZARC_EXPIRED);
    CHECK(zarc_registry_resolve(&registry, 1u, &resolved) == ZARC_OK);
    CHECK(resolved->health == ZARC_HEALTH_READY);

    memset(&registry, 0, sizeof(registry));
    CHECK(zarc_registry_declare(&registry, 1u) == ZARC_OK);
    service = descriptor(1u, "restart", 1u);
    service.transition_deadline_ms = 10u;
    service.on_failure = ZARC_ON_FAILURE_RESTART;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_READY, true, 1000u,
        1100u) == ZARC_EXPIRED);
    CHECK(zarc_registry_resolve(&registry, 1u, &resolved) == ZARC_OK);
    CHECK(resolved->health == ZARC_HEALTH_STOPPED);
    CHECK(resolved->restarts == 1u);
}

static void test_visibility(void)
{
    struct zarc_registry registry;
    struct zarc_service_descriptor service;
    struct zarc_visibility view;
    memset(&registry, 0, sizeof(registry));
    CHECK(zarc_registry_declare(&registry, 1u) == ZARC_OK);
    service = descriptor(1u, "public", 1u);
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);
    service = descriptor(2u, "engineering", 1u);
    service.access = ZARC_ACCESS_ENGINEERING;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);
    service = descriptor(3u, "restricted", 1u);
    service.access = ZARC_ACCESS_RESTRICTED;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);

    CHECK(zarc_registry_visibility(&registry, 1u, ZARC_ACCESS_PUBLIC, &view) ==
        ZARC_OK);
    CHECK(view.visible == true);
    CHECK(view.limited == false);
    /* An unauthorized detail is an explicit limit, never hidden state. */
    CHECK(zarc_registry_visibility(&registry, 2u, ZARC_ACCESS_PUBLIC, &view) ==
        ZARC_DENIED);
    CHECK(view.visible == false);
    CHECK(view.limited == true);
    CHECK(view.required == ZARC_ACCESS_ENGINEERING);
    CHECK(zarc_registry_visibility(&registry, 2u, ZARC_ACCESS_ENGINEERING,
        &view) == ZARC_OK);
    CHECK(view.visible == true);
    CHECK(zarc_registry_visibility(&registry, 3u, ZARC_ACCESS_ENGINEERING,
        &view) == ZARC_DENIED);
    CHECK(view.required == ZARC_ACCESS_RESTRICTED);
    CHECK(zarc_registry_visibility(&registry, 3u, ZARC_ACCESS_RESTRICTED,
        &view) == ZARC_OK);
    CHECK(view.visible == true);
    /* An unknown object is limited and unauthorizable by default. */
    CHECK(zarc_registry_visibility(&registry, 9u, ZARC_ACCESS_RESTRICTED,
        &view) == ZARC_UNAVAILABLE);
    CHECK(view.visible == false);
    CHECK(view.limited == true);
}

static void test_capacity(void)
{
    struct zarc_registry registry;
    struct zarc_service_descriptor service;
    uint16_t id;
    memset(&registry, 0, sizeof(registry));
    CHECK(zarc_registry_declare(&registry, 1u) == ZARC_OK);
    for (id = 1u; id <= ZARC_DESCRIPTOR_MAX; id++) {
        service = descriptor(id, "service", 1u);
        CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);
    }
    service = descriptor((uint16_t)(ZARC_DESCRIPTOR_MAX + 1u), "overflow", 1u);
    CHECK(zarc_registry_add(&registry, &service) == ZARC_FULL);
    CHECK(registry.count == ZARC_DESCRIPTOR_MAX);
}

/* Characterization, not a normative mapping: OAIF's governed-service
 * DEADLINE preserves state, whereas this ZARC API applies local policy. */
static void test_oaif_lifecycle_boundaries(void)
{
    struct zarc_registry registry;
    struct zarc_service_descriptor service;
    const struct zarc_service_descriptor *resolved = NULL;
    const enum zarc_failure_disposition policy[] = {
        ZARC_ON_FAILURE_STOP, ZARC_ON_FAILURE_HOLD, ZARC_ON_FAILURE_RESTART
    };
    for (size_t i = 0; i < sizeof(policy)/sizeof(policy[0]); ++i) {
        CHECK(zarc_registry_declare(&registry, 1u) == ZARC_OK);
        service = descriptor(1u, "sensor", 1u);
        service.health = ZARC_HEALTH_READY;
        service.on_failure = policy[i];
        service.transition_deadline_ms = 10u;
        CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);
        CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_DEGRADED,
                                      true, 100u, 111u) == ZARC_EXPIRED);
        CHECK(zarc_registry_resolve(&registry, 1u, &resolved) == ZARC_OK);
        if (resolved != NULL) {
            CHECK(resolved->health == (policy[i] == ZARC_ON_FAILURE_HOLD
                   ? ZARC_HEALTH_READY : ZARC_HEALTH_STOPPED));
            CHECK(resolved->restarts == (policy[i] == ZARC_ON_FAILURE_RESTART ? 1u : 0u));
        }
        CHECK(registry.refusals == 1u);
    }
    /* A denied READY transition preserves health, but counts the refusal. */
    CHECK(zarc_registry_declare(&registry, 1u) == ZARC_OK);
    service = descriptor(1u, "sensor", 1u);
    service.health = ZARC_HEALTH_STOPPED;
    CHECK(zarc_registry_add(&registry, &service) == ZARC_OK);
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_READY,
                                  false, 100u, 110u) == ZARC_DENIED);
    CHECK(registry.services[0].health == ZARC_HEALTH_STOPPED);
    CHECK(registry.refusals == 1u);
    /* Non-READY preconditions differ from OAIF's all-transition check. */
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_DEGRADED,
                                  false, 100u, 110u) == ZARC_OK);
    CHECK(registry.services[0].health == ZARC_HEALTH_DEGRADED);
    CHECK(zarc_service_transition(&registry, 1u, ZARC_HEALTH_READY,
                                  true, 100u, 200u) == ZARC_OK);
    CHECK(registry.services[0].health == ZARC_HEALTH_READY);
}

int main(void)
{
    test_oaif_lifecycle_boundaries();
    test_registration();
    test_readiness();
    test_transitions();
    test_failure_disposition();
    test_visibility();
    test_capacity();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-SERVICE-DESCRIPTOR PASS\n");
    return 0;
}
