/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/update_plan.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_update_version version(uint16_t major, uint16_t minor, uint16_t patch)
{
    struct zarc_update_version v;
    v.major = major; v.minor = minor; v.patch = patch;
    return v;
}

static void test_declaration_refusals(void)
{
    struct zarc_plan plan;
    CHECK(zarc_plan_init(&plan, version(2, 0, 0), version(1, 0, 0)) == ZARC_INVALID);
    CHECK(zarc_plan_init(&plan, version(1, 0, 0), version(2, 0, 0)) == ZARC_OK);

    CHECK(zarc_plan_add(&plan, "gateway", 1u, 0u, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_OK);
    /* Duplicate identity. */
    CHECK(zarc_plan_add(&plan, "gateway", 2u, 0u, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_CONFLICT);
    /* Target outside the compatibility window. */
    CHECK(zarc_plan_add(&plan, "brake", 2u, 1u, true, version(1, 0, 0),
        version(3, 0, 0)) == ZARC_INCOMPATIBLE);
    /* Order that does not follow its dependency. */
    CHECK(zarc_plan_add(&plan, "brake", 1u, 1u, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_INVALID);
    /* Forward dependency reference. */
    CHECK(zarc_plan_add(&plan, "brake", 2u, 1u << 5, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_INVALID);
    CHECK(zarc_plan_add(&plan, "brake", 2u, 1u, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_OK);
    CHECK(zarc_plan_begin(&plan) == ZARC_OK);
    CHECK(zarc_plan_begin(&plan) == ZARC_CONFLICT);
    CHECK(zarc_plan_add(&plan, "cabin", 3u, 0u, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_CONFLICT);

    struct zarc_plan empty;
    CHECK(zarc_plan_init(&empty, version(1, 0, 0), version(2, 0, 0)) == ZARC_OK);
    CHECK(zarc_plan_begin(&empty) == ZARC_INVALID);
}

static void test_offline_and_dependency_disposition(void)
{
    struct zarc_plan plan;
    size_t index = 99u;
    CHECK(zarc_plan_init(&plan, version(1, 0, 0), version(2, 0, 0)) == ZARC_OK);
    CHECK(zarc_plan_add(&plan, "gateway", 1u, 0u, false, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_OK);
    CHECK(zarc_plan_add(&plan, "brake", 2u, 1u << 0, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_OK);
    CHECK(zarc_plan_add(&plan, "cabin", 1u, 0u, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_OK);
    CHECK(zarc_plan_begin(&plan) == ZARC_OK);

    CHECK(zarc_plan_next(&plan, &index) == ZARC_OK);
    CHECK(index == 2u);
    CHECK(plan.nodes[0].state == ZARC_PLAN_SKIPPED);
    CHECK(strcmp(plan.nodes[0].disposition, "offline") == 0);
    /* A dependent of an offline node is failed, never activated blind. */
    CHECK(plan.nodes[1].state == ZARC_PLAN_FAILED);
    CHECK(strcmp(plan.nodes[1].disposition, "dependency-unavailable") == 0);
    CHECK(plan.skips == 1u && plan.failures == 1u);

    CHECK(zarc_plan_complete(&plan, index, true, NULL) == ZARC_OK);
    CHECK(plan.nodes[2].state == ZARC_PLAN_ACTIVE);
    CHECK(zarc_plan_next(&plan, &index) == ZARC_UNAVAILABLE);
    CHECK(zarc_plan_remaining(&plan) == 0u);
    CHECK(plan.activations == 1u);
}

static void test_dependency_order_and_failure(void)
{
    struct zarc_plan plan;
    size_t index = 99u;
    CHECK(zarc_plan_init(&plan, version(1, 0, 0), version(2, 0, 0)) == ZARC_OK);
    CHECK(zarc_plan_add(&plan, "gateway", 1u, 0u, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_OK);
    CHECK(zarc_plan_add(&plan, "brake", 2u, 1u << 0, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_OK);
    CHECK(zarc_plan_add(&plan, "cabin", 3u, 1u << 1, true, version(1, 0, 0),
        version(1, 4, 0)) == ZARC_OK);
    CHECK(zarc_plan_begin(&plan) == ZARC_OK);

    CHECK(zarc_plan_next(&plan, &index) == ZARC_OK);
    CHECK(index == 0u);
    CHECK(zarc_plan_complete(&plan, index, true, NULL) == ZARC_OK);

    CHECK(zarc_plan_next(&plan, &index) == ZARC_OK);
    CHECK(index == 1u);
    /* A failed health check requires a reason and fails the dependent. */
    CHECK(zarc_plan_complete(&plan, index, false, NULL) == ZARC_INVALID);
    CHECK(zarc_plan_complete(&plan, index, false, "flash-error") == ZARC_UNAVAILABLE);
    CHECK(plan.nodes[1].state == ZARC_PLAN_FAILED);

    CHECK(zarc_plan_next(&plan, &index) == ZARC_UNAVAILABLE);
    CHECK(plan.nodes[2].state == ZARC_PLAN_FAILED);
    CHECK(strcmp(plan.nodes[2].disposition, "dependency-unavailable") == 0);
    CHECK(zarc_plan_remaining(&plan) == 0u);
    CHECK(plan.activations == 1u && plan.failures == 2u);

    /* Completing a node twice is refused. */
    CHECK(zarc_plan_complete(&plan, 0u, true, NULL) == ZARC_CONFLICT);
}

int main(void)
{
    test_declaration_refusals();
    test_offline_and_dependency_disposition();
    test_dependency_order_and_failure();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-UPDATE-PLAN PASS\n");
    return 0;
}
