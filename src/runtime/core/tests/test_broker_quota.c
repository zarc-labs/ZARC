/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/broker_quota.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void seal(struct zarc_broker_accounting *accounting)
{
    memset(accounting, 0, sizeof(*accounting));
    /* Ten units of service 1 and four of service 2, three reserved in each. */
    CHECK(zarc_broker_reserve(accounting, 1u, 10u, 3u) == ZARC_OK);
    CHECK(zarc_broker_reserve(accounting, 2u, 4u, 1u) == ZARC_OK);
    CHECK(zarc_broker_delegate(accounting, 100u, 1u, 7u) == ZARC_OK);
    CHECK(zarc_broker_delegate(accounting, 200u, 2u, 3u) == ZARC_OK);
    CHECK(zarc_broker_seal(accounting) == ZARC_OK);
}

static void test_declaration(void)
{
    struct zarc_broker_accounting accounting;
    memset(&accounting, 0, sizeof(accounting));
    CHECK(zarc_broker_reserve(NULL, 1u, 10u, 1u) == ZARC_INVALID);
    CHECK(zarc_broker_reserve(&accounting, 0u, 10u, 1u) == ZARC_INVALID);
    CHECK(zarc_broker_reserve(&accounting, 1u, 0u, 0u) == ZARC_INVALID);
    /* All capacity reserved leaves nothing to broker. */
    CHECK(zarc_broker_reserve(&accounting, 1u, 10u, 10u) == ZARC_INVALID);
    CHECK(zarc_broker_reserve(&accounting, 1u, 10u, 3u) == ZARC_OK);
    CHECK(zarc_broker_reserve(&accounting, 1u, 10u, 3u) == ZARC_CONFLICT);
    CHECK(accounting.conflicts == 1u);
    CHECK(zarc_broker_reserve(&accounting, 2u, 5u, 1u) == ZARC_OK);
    CHECK(zarc_broker_reserve(&accounting, 3u, 5u, 1u) == ZARC_OK);
    CHECK(zarc_broker_reserve(&accounting, 4u, 5u, 1u) == ZARC_OK);
    CHECK(zarc_broker_reserve(&accounting, 5u, 5u, 1u) == ZARC_FULL);

    CHECK(zarc_broker_delegate(NULL, 1u, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_broker_delegate(&accounting, 0u, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_broker_delegate(&accounting, 1u, 0u, 1u) == ZARC_INVALID);
    CHECK(zarc_broker_delegate(&accounting, 1u, 1u, 0u) == ZARC_INVALID);
    /* Delegating to a service the broker does not carry is unknown. */
    CHECK(zarc_broker_delegate(&accounting, 100u, 9u, 1u) == ZARC_UNKNOWN);
    CHECK(accounting.refusals == 1u);
    CHECK(zarc_broker_delegate(&accounting, 100u, 1u, 2u) == ZARC_OK);
    CHECK(zarc_broker_delegate(&accounting, 100u, 1u, 2u) == ZARC_CONFLICT);
}

static void test_seal(void)
{
    struct zarc_broker_accounting accounting;
    memset(&accounting, 0, sizeof(accounting));
    CHECK(zarc_broker_seal(NULL) == ZARC_INVALID);
    CHECK(zarc_broker_seal(&accounting) == ZARC_INVALID);
    CHECK(zarc_broker_reserve(&accounting, 1u, 5u, 5u) == ZARC_INVALID);

    /* Grants for service 1 total 5 while the client share is only 2. Each grant
     * is reviewed on its own; the aggregate is enforced at admission. */
    CHECK(zarc_broker_reserve(&accounting, 1u, 5u, 3u) == ZARC_OK);
    CHECK(zarc_broker_delegate(&accounting, 100u, 1u, 2u) == ZARC_OK);
    CHECK(zarc_broker_delegate(&accounting, 200u, 1u, 3u) == ZARC_OK);
    CHECK(zarc_broker_seal(&accounting) == ZARC_OK);

    /* Once sealed, the accounting is fixed. */
    seal(&accounting);
    CHECK(zarc_broker_seal(&accounting) == ZARC_CONFLICT);
    CHECK(zarc_broker_reserve(&accounting, 3u, 1u, 0u) == ZARC_CONFLICT);
    CHECK(zarc_broker_delegate(&accounting, 300u, 1u, 1u) == ZARC_CONFLICT);
}

static void test_reserved_capacity(void)
{
    struct zarc_broker_accounting accounting;
    seal(&accounting);
    /* Benign client load fills the whole client share. */
    CHECK(zarc_broker_admit(&accounting, 100u, 1u, 7u) == ZARC_OK);
    /* The principal's own grant is what runs out first. */
    CHECK(zarc_broker_admit(&accounting, 100u, 1u, 1u) == ZARC_DENIED);
    CHECK(accounting.denials == 1u);
    /* Core admission still succeeds out of the reserved share. */
    CHECK(zarc_broker_core_admit(&accounting, 1u, 3u) == ZARC_OK);
    CHECK(zarc_broker_core_admit(&accounting, 1u, 1u) == ZARC_FULL);
    /* Client load did not consume any of it. */
    CHECK(accounting.services[0].committed == 7u);
    CHECK(accounting.services[0].core == 3u);
    CHECK(accounting.services[0].reserved == 3u);
    /* Releasing client load reopens client capacity only. */
    CHECK(zarc_broker_reclaim(&accounting, 100u, 1u, 2u) == ZARC_OK);
    CHECK(accounting.services[0].committed == 5u);
    CHECK(zarc_broker_core_admit(&accounting, 1u, 1u) == ZARC_FULL);
    CHECK(zarc_broker_admit(&accounting, 100u, 1u, 2u) == ZARC_OK);
}

static void test_aggregate_capacity(void)
{
    struct zarc_broker_accounting accounting;
    memset(&accounting, 0, sizeof(accounting));
    /* Two reviewed grants of two units share a client capacity of two. */
    CHECK(zarc_broker_reserve(&accounting, 1u, 5u, 3u) == ZARC_OK);
    CHECK(zarc_broker_delegate(&accounting, 100u, 1u, 2u) == ZARC_OK);
    CHECK(zarc_broker_delegate(&accounting, 200u, 1u, 2u) == ZARC_OK);
    CHECK(zarc_broker_seal(&accounting) == ZARC_OK);

    /* Each principal is inside its own grant; the shared share still bounds
     * the aggregate, so the second principal is refused and counted. */
    CHECK(zarc_broker_admit(&accounting, 100u, 1u, 2u) == ZARC_OK);
    CHECK(zarc_broker_admit(&accounting, 200u, 1u, 1u) == ZARC_FULL);
    CHECK(accounting.refusals == 1u);
    CHECK(accounting.grants[1].used == 0u);
    /* Reserved capacity is untouched by either principal. */
    CHECK(zarc_broker_core_admit(&accounting, 1u, 3u) == ZARC_OK);
}

static void test_quota_and_delegation(void)
{
    struct zarc_broker_accounting accounting;
    seal(&accounting);
    CHECK(zarc_broker_admit(NULL, 100u, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_broker_admit(&accounting, 100u, 1u, 0u) == ZARC_INVALID);
    /* A principal with no delegation has no authority. */
    CHECK(zarc_broker_admit(&accounting, 300u, 1u, 1u) == ZARC_DENIED);
    /* A delegated principal is still scoped to its own service. */
    CHECK(zarc_broker_admit(&accounting, 100u, 2u, 1u) == ZARC_DENIED);
    CHECK(accounting.denials == 2u);

    /* Three units on service 2 is the whole grant. */
    CHECK(zarc_broker_admit(&accounting, 200u, 2u, 3u) == ZARC_OK);
    CHECK(zarc_broker_admit(&accounting, 200u, 2u, 1u) == ZARC_DENIED);
    CHECK(accounting.denials == 3u);
    /* Releasing more than was admitted invents nothing. */
    CHECK(zarc_broker_reclaim(&accounting, 200u, 2u, 4u) == ZARC_INVALID);
    CHECK(zarc_broker_reclaim(&accounting, 300u, 2u, 1u) == ZARC_UNKNOWN);
    CHECK(zarc_broker_core_admit(&accounting, 9u, 1u) == ZARC_UNKNOWN);
}

static void test_scope(void)
{
    struct zarc_broker_accounting accounting;
    memset(&accounting, 0, sizeof(accounting));
    CHECK(zarc_broker_scope(NULL, 100u) == 0u);
    CHECK(zarc_broker_scope(&accounting, 0u) == 0u);
    CHECK(zarc_broker_reserve(&accounting, 1u, 10u, 1u) == ZARC_OK);
    CHECK(zarc_broker_reserve(&accounting, 2u, 10u, 1u) == ZARC_OK);
    CHECK(zarc_broker_reserve(&accounting, 3u, 10u, 1u) == ZARC_OK);
    CHECK(zarc_broker_delegate(&accounting, 100u, 3u, 2u) == ZARC_OK);
    CHECK(zarc_broker_delegate(&accounting, 100u, 1u, 2u) == ZARC_OK);
    CHECK(zarc_broker_delegate(&accounting, 200u, 2u, 2u) == ZARC_OK);

    /* The scope is exactly the delegated services, indexed by service order. */
    CHECK(zarc_broker_scope(&accounting, 100u) == 0x5u);
    CHECK(zarc_broker_scope(&accounting, 200u) == 0x2u);
    CHECK(zarc_broker_scope(&accounting, 300u) == 0u);
}

static void test_unsealed(void)
{
    struct zarc_broker_accounting accounting;
    memset(&accounting, 0, sizeof(accounting));
    CHECK(zarc_broker_reserve(&accounting, 1u, 10u, 1u) == ZARC_OK);
    CHECK(zarc_broker_delegate(&accounting, 100u, 1u, 2u) == ZARC_OK);
    /* Nothing is admitted before the accounting is sealed. */
    CHECK(zarc_broker_admit(&accounting, 100u, 1u, 1u) == ZARC_UNAVAILABLE);
    CHECK(zarc_broker_reclaim(&accounting, 100u, 1u, 1u) == ZARC_UNAVAILABLE);
    CHECK(zarc_broker_core_admit(&accounting, 1u, 1u) == ZARC_UNAVAILABLE);
}

int main(void)
{
    test_declaration();
    test_seal();
    test_aggregate_capacity();
    test_reserved_capacity();
    test_quota_and_delegation();
    test_scope();
    test_unsealed();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-BROKER-QUOTA PASS\n");
    return 0;
}
