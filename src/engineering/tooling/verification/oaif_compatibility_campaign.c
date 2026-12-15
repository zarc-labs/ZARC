/* SPDX-License-Identifier: Apache-2.0 */
/* Offline synthetic characterization; no hardware, transport or authority. */
#include "oaif_compatibility_preview.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned cases;
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "case %u line %d: %s\n", cases, __LINE__, #x); exit(1); } } while (0)

static struct zarc_service_descriptor descriptor(uint16_t id, enum zarc_service_health health)
{
    struct zarc_service_descriptor s;
    memset(&s, 0, sizeof(s));
    s.id = id; s.version = 1u; s.health = health;
    s.name[0] = (char)('a' + id); s.transition_deadline_ms = 10u;
    s.cpu_budget_us = 1u; s.memory_budget_bytes = 1u;
    s.on_failure = ZARC_ON_FAILURE_RESTART;
    return s;
}

static void lifecycle_campaign(void)
{
    for (unsigned initial = 1u; initial <= 3u; ++initial)
    for (unsigned dependent = 1u; dependent <= 3u; ++dependent)
    for (unsigned target = 0u; target <= 3u; ++target)
    for (unsigned id = 1u; id <= 2u; ++id)
    for (unsigned precondition = 0u; precondition <= 1u; ++precondition)
    for (unsigned elapsed = 9u; elapsed <= 11u; ++elapsed)
    for (unsigned version = 1u; version <= 2u; ++version)
    for (unsigned previous = 0u; previous <= 1u; ++previous) {
        struct zarc_registry registry, before;
        struct zarc_service_descriptor a = descriptor(1u, (enum zarc_service_health)initial);
        struct zarc_service_descriptor b = descriptor(2u, (enum zarc_service_health)dependent);
        b.dependency_count = 1u; b.dependencies[0] = 1u;
        CHECK(zarc_registry_declare(&registry, 1u) == ZARC_OK);
        CHECK(zarc_registry_add(&registry, &a) == ZARC_OK);
        CHECK(zarc_registry_add(&registry, &b) == ZARC_OK);
        memcpy(&before, &registry, sizeof(registry));
        struct review_lifecycle_request r = {version, (uint16_t)id,
            (enum zarc_service_health)target, 100u, 100u + elapsed,
            previous ? 112u : 100u, true, precondition != 0u};
        /* Independent finite-case expectation for this two-node graph. */
        unsigned from = id == 1u ? initial : dependent;
        unsigned after_a = id == 1u ? target : initial;
        unsigned after_b = id == 2u ? target : dependent;
        bool edge = (from == 3u && (target == 1u || target == 2u)) ||
                    (from == 2u && (target == 1u || target == 3u));
        enum review_status expected;
        if (previous) expected = REVIEW_INVALID;
        else if (version != 1u) expected = REVIEW_IDENTITY;
        else if (!precondition) expected = REVIEW_PRECONDITION;
        else if (elapsed > 10u) expected = REVIEW_DEADLINE;
        else if (!edge) expected = REVIEW_UNSUPPORTED;
        else if ((dependent == 3u && initial != 3u) ||
                 (after_b == 3u && after_a != 3u)) expected = REVIEW_DEPENDENCY;
        else expected = REVIEW_PREVIEW_ONLY;
        ++cases;
        struct review_result result = review_lifecycle_preview(&registry, &r);
        CHECK(result.status == expected);
        CHECK(result.native_called == (expected == REVIEW_PREVIEW_ONLY));
        CHECK(result.value == (expected == REVIEW_PREVIEW_ONLY ? target : 0u));
        if (result.native_called) CHECK(result.native_status == ZARC_OK);
        CHECK(memcmp(&before, &registry, sizeof(registry)) == 0);
    }
}

static void provider_campaign(void)
{
    for (uint32_t mask = 1u; mask < 16u; ++mask)
    for (uint32_t roles = 0u; roles < 16u; ++roles)
    for (unsigned published = 1u; published <= 3u; ++published)
    for (unsigned requested = 0u; requested <= 3u; ++requested)
    for (unsigned complete = 0u; complete <= 1u; ++complete)
    for (unsigned exact = 0u; exact <= 1u; ++exact) {
        struct zarc_interop_binding binding, before;
        memset(&binding, 0, sizeof(binding));
        CHECK(zarc_interop_publish(&binding, ZARC_PEER_FILE, 1u,
            (enum zarc_interop_direction)published, mask, 3u,
            complete ? 3u : 1u, 16u, 7u) == ZARC_OK);
        memcpy(&before, &binding, sizeof(binding));
        struct review_provider_request r = {binding.profiles[0], roles,
            (enum zarc_interop_direction)requested};
        if (!exact) ++r.expected.semantics;
        enum review_status expected;
        if (!roles || !requested) expected = REVIEW_INVALID;
        else if (!exact) expected = REVIEW_IDENTITY;
        else if (!complete) expected = REVIEW_FEATURES;
        else if ((roles & mask) != roles) expected = REVIEW_ROLE;
        else if (published != 3u && requested != published) expected = REVIEW_DIRECTION;
        else expected = REVIEW_PREVIEW_ONLY;
        ++cases;
        struct review_result result = review_provider_preview(&binding, &r);
        CHECK(result.status == expected);
        CHECK(result.native_called == (expected == REVIEW_PREVIEW_ONLY));
        CHECK(result.value == (expected == REVIEW_PREVIEW_ONLY ? 16u : 0u));
        if (result.native_called) CHECK(result.native_status == ZARC_OK);
        CHECK(memcmp(&before, &binding, sizeof(binding)) == 0);
    }
}

int main(void)
{
    lifecycle_campaign();
    unsigned lifecycle = cases;
    provider_campaign();
    printf("lifecycle=%u provider=%u total=%u PASS\n", lifecycle, cases-lifecycle, cases);
    return 0;
}
