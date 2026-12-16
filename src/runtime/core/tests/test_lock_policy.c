/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/lock_policy.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void test_declaration(void)
{
    struct zarc_lock_set set;
    memset(&set, 0, sizeof(set));

    CHECK(zarc_lock_declare(NULL, 1u, 10u, 100u, 5u) == ZARC_INVALID);
    CHECK(zarc_lock_declare(&set, 0u, 10u, 100u, 5u) == ZARC_INVALID);
    CHECK(zarc_lock_declare(&set, 1u, 0u, 100u, 5u) == ZARC_INVALID);
    CHECK(zarc_lock_declare(&set, 1u, 10u, 0u, 5u) == ZARC_INVALID);
    CHECK(zarc_lock_declare(&set, 1u, 10u, 100u, 0u) == ZARC_INVALID);
    CHECK(zarc_lock_declare(&set, 1u, 10u, 100u, 5u) == ZARC_OK);

    /* One identifier, one rank: a total order has no ties. */
    CHECK(zarc_lock_declare(&set, 1u, 20u, 100u, 5u) == ZARC_CONFLICT);
    CHECK(zarc_lock_declare(&set, 2u, 10u, 100u, 5u) == ZARC_CONFLICT);
    CHECK(set.refusals == 1u);

    CHECK(zarc_lock_declare(&set, 3u, 30u, 100u, 5u) == ZARC_OK);
    CHECK(zarc_lock_declare(&set, 4u, 40u, 100u, 5u) == ZARC_OK);
    CHECK(zarc_lock_declare(&set, 5u, 50u, 100u, 5u) == ZARC_OK);
    CHECK(zarc_lock_declare(&set, 6u, 60u, 100u, 5u) == ZARC_OK);
    CHECK(zarc_lock_declare(&set, 7u, 70u, 100u, 5u) == ZARC_OK);
    CHECK(set.count == ZARC_LOCKS);
    CHECK(zarc_lock_declare(&set, 8u, 80u, 100u, 5u) == ZARC_FULL);
}

static void test_acquisition_order(void)
{
    struct zarc_lock_set set;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_lock_declare(&set, 1u, 10u, 100u, 5u) == ZARC_OK);
    CHECK(zarc_lock_declare(&set, 2u, 20u, 100u, 5u) == ZARC_OK);
    CHECK(zarc_lock_declare(&set, 3u, 30u, 100u, 5u) == ZARC_OK);

    CHECK(zarc_lock_acquire(&set, 1u) == ZARC_OK);
    CHECK(zarc_lock_acquire(&set, 3u) == ZARC_OK);
    CHECK(set.depth == 2u);
    CHECK(set.top_rank == 30u);
    /* Descending into a lower rank while a higher one is held is refused. */
    CHECK(zarc_lock_acquire(&set, 2u) == ZARC_DENIED);
    CHECK(set.violations == 1u);
    CHECK(set.ordered == false);
    CHECK(set.depth == 2u);

    CHECK(zarc_lock_acquire(&set, 1u) == ZARC_CONFLICT);
    CHECK(zarc_lock_acquire(&set, 99u) == ZARC_UNAVAILABLE);
    CHECK(zarc_lock_declare(NULL, 1u, 10u, 100u, 5u) == ZARC_INVALID);

    /* Releasing the top lock leaves the remaining rank in force. */
    CHECK(zarc_lock_release(&set, 3u, 10u, 0u) == ZARC_OK);
    CHECK(set.top_rank == 10u);
    CHECK(zarc_lock_acquire(&set, 2u) == ZARC_OK);
    CHECK(set.top_rank == 20u);
    CHECK(zarc_lock_release(&set, 2u, 10u, 0u) == ZARC_OK);
    CHECK(set.top_rank == 10u);
    CHECK(zarc_lock_release(&set, 1u, 10u, 0u) == ZARC_OK);
    CHECK(set.top_rank == 0u);
    CHECK(set.depth == 0u);

    /* The order is open again once nothing is held. */
    CHECK(zarc_lock_acquire(&set, 3u) == ZARC_OK);
    CHECK(zarc_lock_acquire(&set, 1u) == ZARC_DENIED);
    CHECK(set.violations == 2u);

    CHECK(zarc_lock_release(&set, 3u, 10u, 0u) == ZARC_OK);
    CHECK(zarc_lock_release(&set, 3u, 10u, 0u) == ZARC_CONFLICT);
    CHECK(zarc_lock_release(&set, 77u, 10u, 0u) == ZARC_UNAVAILABLE);
    /* A duplicate hold, an unknown identifier and an unknown release. */
    CHECK(set.refusals == 3u);
}

static void test_hold_budget(void)
{
    struct zarc_lock_set set;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_lock_declare(&set, 1u, 10u, 50u, 4u) == ZARC_OK);

    CHECK(zarc_lock_release(&set, 1u, 10u, 0u) == ZARC_CONFLICT);

    /* Tracer cost is reported separately, so it cannot inflate the hold. */
    CHECK(zarc_lock_acquire(&set, 1u) == ZARC_OK);
    CHECK(zarc_lock_release(&set, 1u, 100u, 10u) == ZARC_EXPIRED);
    CHECK(set.locks[0].worst_hold_ms == 90u);
    CHECK(set.locks[0].worst_overhead_ms == 10u);
    CHECK(set.locks[0].held == false);
    CHECK(set.violations == 1u);

    CHECK(zarc_lock_acquire(&set, 1u) == ZARC_OK);
    CHECK(zarc_lock_release(&set, 1u, 40u, 5u) == ZARC_OK);
    CHECK(set.locks[0].worst_hold_ms == 90u);
    CHECK(set.locks[0].worst_overhead_ms == 10u);
    CHECK(set.violations == 1u);

    /* Overhead larger than the measurement never yields a negative hold. */
    CHECK(zarc_lock_acquire(&set, 1u) == ZARC_OK);
    CHECK(zarc_lock_release(&set, 1u, 5u, 20u) == ZARC_OK);
    CHECK(set.locks[0].worst_hold_ms == 90u);
    CHECK(set.locks[0].worst_overhead_ms == 20u);
    CHECK(set.locks[0].acquisitions == 3u);
    CHECK(set.depth == 0u);
}

static void test_wait_rules(void)
{
    struct zarc_lock_set set;
    bool allowed;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_lock_declare(&set, 1u, 10u, 100u, 5u) == ZARC_OK);

    /* A local wait is always admissible. */
    CHECK(zarc_lock_wait_allowed(&set, ZARC_WAIT_LOCAL, &allowed) == ZARC_OK);
    CHECK(allowed == true);

    /* Without a held lock there is nothing to protect, but the wait is still
     * not granted. */
    CHECK(zarc_lock_wait_allowed(&set, ZARC_WAIT_REMOTE, &allowed) == ZARC_UNAVAILABLE);
    CHECK(allowed == false);
    CHECK(zarc_lock_wait_allowed(&set, ZARC_WAIT_IO, &allowed) == ZARC_UNAVAILABLE);
    CHECK(allowed == false);
    CHECK(set.violations == 0u);

    CHECK(zarc_lock_acquire(&set, 1u) == ZARC_OK);
    CHECK(zarc_lock_wait_allowed(&set, ZARC_WAIT_LOCAL, &allowed) == ZARC_OK);
    CHECK(allowed == true);
    /* A remote or I/O wait while holding shared state is prohibited outright. */
    CHECK(zarc_lock_wait_allowed(&set, ZARC_WAIT_REMOTE, &allowed) == ZARC_DENIED);
    CHECK(allowed == false);
    CHECK(zarc_lock_wait_allowed(&set, ZARC_WAIT_IO, &allowed) == ZARC_DENIED);
    CHECK(allowed == false);
    CHECK(set.violations == 2u);
    CHECK(zarc_lock_release(&set, 1u, 10u, 0u) == ZARC_OK);

    CHECK(zarc_lock_wait_allowed(&set, (enum zarc_lock_wait)9, &allowed) ==
        ZARC_INVALID);
    CHECK(zarc_lock_wait_allowed(&set, ZARC_WAIT_LOCAL, NULL) == ZARC_INVALID);
    CHECK(zarc_lock_wait_allowed(NULL, ZARC_WAIT_LOCAL, &allowed) == ZARC_INVALID);
}

static void test_priority_ceiling(void)
{
    struct zarc_lock_set set;
    bool admitted;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_lock_declare(&set, 1u, 10u, 100u, 3u) == ZARC_OK);

    CHECK(zarc_lock_priority_ok(&set, 1u, 2u, &admitted) == ZARC_OK);
    CHECK(admitted == true);
    CHECK(zarc_lock_priority_ok(&set, 1u, 3u, &admitted) == ZARC_OK);
    CHECK(admitted == true);
    /* Above the ceiling the task cannot be preempted safely. */
    CHECK(zarc_lock_priority_ok(&set, 1u, 4u, &admitted) == ZARC_OK);
    CHECK(admitted == false);

    CHECK(zarc_lock_priority_ok(&set, 1u, 0u, &admitted) == ZARC_INVALID);
    CHECK(zarc_lock_priority_ok(&set, 99u, 1u, &admitted) == ZARC_UNAVAILABLE);
    CHECK(admitted == false);
    CHECK(zarc_lock_priority_ok(&set, 1u, 1u, NULL) == ZARC_INVALID);
    CHECK(zarc_lock_priority_ok(NULL, 1u, 1u, &admitted) == ZARC_INVALID);
}

int main(void)
{
    test_declaration();
    test_acquisition_order();
    test_hold_budget();
    test_wait_rules();
    test_priority_ceiling();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-LOCK-POLICY PASS\n");
    return 0;
}
