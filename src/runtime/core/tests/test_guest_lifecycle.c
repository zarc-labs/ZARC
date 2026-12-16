/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/guest_lifecycle.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

#define HOST_ID 1u
#define GUEST_ID 2u

static void declare(struct zarc_guest_set *set)
{
    memset(set, 0, sizeof(*set));
    CHECK(zarc_guest_window(set, 100u) == ZARC_OK);
    CHECK(zarc_guest_declare(set, HOST_ID, 1u,
        ZARC_AVAIL_STARTUP | ZARC_AVAIL_RESET | ZARC_AVAIL_MAINTENANCE, true) ==
        ZARC_OK);
    CHECK(zarc_guest_declare(set, GUEST_ID, 2u, ZARC_AVAIL_COMMUNICATION, false) ==
        ZARC_OK);
}

static void test_declaration(void)
{
    struct zarc_guest_set set;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_guest_window(NULL, 10u) == ZARC_INVALID);
    CHECK(zarc_guest_window(&set, 0u) == ZARC_INVALID);
    CHECK(zarc_guest_window(&set, 100u) == ZARC_OK);
    /* The bounded window cannot be widened later. */
    CHECK(zarc_guest_window(&set, 100u) == ZARC_OK);
    CHECK(zarc_guest_window(&set, 200u) == ZARC_CONFLICT);
    CHECK(set.conflicts == 1u);

    CHECK(zarc_guest_declare(NULL, 1u, 1u, ZARC_AVAIL_STARTUP, true) ==
        ZARC_INVALID);
    CHECK(zarc_guest_declare(&set, 0u, 1u, ZARC_AVAIL_STARTUP, true) ==
        ZARC_INVALID);
    CHECK(zarc_guest_declare(&set, 1u, 0u, ZARC_AVAIL_STARTUP, true) ==
        ZARC_INVALID);
    CHECK(zarc_guest_declare(&set, 1u, 1u, 0u, true) == ZARC_INVALID);
    CHECK(zarc_guest_declare(&set, 1u, 1u, 0x10u, true) == ZARC_INVALID);

    CHECK(zarc_guest_declare(&set, HOST_ID, 1u,
        ZARC_AVAIL_STARTUP | ZARC_AVAIL_MAINTENANCE, true) == ZARC_OK);
    /* One identifier, one node. */
    CHECK(zarc_guest_declare(&set, HOST_ID, 3u, ZARC_AVAIL_RESET, false) ==
        ZARC_CONFLICT);
    /* Ranks are unique because they are the approved recovery order. */
    CHECK(zarc_guest_declare(&set, 5u, 1u, ZARC_AVAIL_RESET, false) ==
        ZARC_CONFLICT);
    /* There is exactly one controller. */
    CHECK(zarc_guest_declare(&set, 6u, 2u, ZARC_AVAIL_RESET, true) ==
        ZARC_CONFLICT);
    CHECK(set.conflicts == 4u);
    CHECK(set.count == 1u);
}

static void test_start_and_session(void)
{
    struct zarc_guest_set set;
    declare(&set);
    CHECK(zarc_guest_start(NULL, HOST_ID, 1u) == ZARC_INVALID);
    /* The first generation is 1. */
    CHECK(zarc_guest_start(&set, HOST_ID, 2u) == ZARC_INVALID);
    CHECK(zarc_guest_start(&set, 9u, 1u) == ZARC_UNKNOWN);
    CHECK(set.refusals == 1u);
    CHECK(zarc_guest_start(&set, HOST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_start(&set, HOST_ID, 1u) == ZARC_CONFLICT);
    CHECK(set.nodes[0].started == true);
    CHECK(set.nodes[0].epoch == 1u);

    CHECK(zarc_guest_session(&set) == ZARC_OK);
    CHECK(set.session == true);
    CHECK(set.session_epoch == 1u);
    CHECK(set.sessions == 1u);
    CHECK(zarc_guest_session(&set) == ZARC_CONFLICT);
    CHECK(zarc_guest_snapshot(&set) == ZARC_OK);
    CHECK(set.snapshot == true);
    CHECK(set.snapshot_epoch == set.session_epoch);

    CHECK(zarc_guest_ready(&set, 9u) == ZARC_UNKNOWN);
    /* Readiness only comes from a running node. */
    CHECK(zarc_guest_ready(&set, GUEST_ID) == ZARC_UNAVAILABLE);
    CHECK(zarc_guest_start(&set, GUEST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_ready(&set, GUEST_ID) == ZARC_OK);
    CHECK(zarc_guest_ready(&set, GUEST_ID) == ZARC_CONFLICT);

    memset(&set, 0, sizeof(set));
    CHECK(zarc_guest_snapshot(&set) == ZARC_UNAVAILABLE);
    CHECK(zarc_guest_session(&set) == ZARC_UNAVAILABLE);
    CHECK(set.refusals == 2u);
}

static void test_restart_invalidates(void)
{
    struct zarc_guest_set set;
    declare(&set);
    CHECK(zarc_guest_start(&set, HOST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_start(&set, GUEST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_session(&set) == ZARC_OK);
    CHECK(zarc_guest_snapshot(&set) == ZARC_OK);
    CHECK(zarc_guest_ready(&set, GUEST_ID) == ZARC_OK);

    CHECK(zarc_guest_restart(&set, 9u, 2u) == ZARC_UNKNOWN);
    CHECK(zarc_guest_restart(&set, HOST_ID, 0u) == ZARC_INVALID);
    /* The same generation is not a restart. */
    CHECK(zarc_guest_restart(&set, HOST_ID, 1u) == ZARC_CONFLICT);
    CHECK(set.refusals == 1u);

    /* A guest restart does not advance the controller generation, but it does
     * invalidate the controller session and the snapshot. */
    CHECK(zarc_guest_restart(&set, GUEST_ID, 2u) == ZARC_OK);
    CHECK(set.nodes[1].epoch == 2u);
    CHECK(set.nodes[0].epoch == 1u);
    CHECK(set.restarts == 1u);
    CHECK(set.session == false);
    CHECK(set.snapshot == false);
    CHECK(set.session_epoch == 0u);
    CHECK(set.snapshot_epoch == 0u);
    CHECK(set.nodes[1].shutdown_ready == false);

    /* A new session and a fresh snapshot are required. */
    CHECK(zarc_guest_snapshot(&set) == ZARC_UNAVAILABLE);
    CHECK(zarc_guest_session(&set) == ZARC_OK);
    CHECK(set.session_epoch == 1u);
    CHECK(zarc_guest_snapshot(&set) == ZARC_OK);

    /* A generation cannot be walked backwards. */
    CHECK(zarc_guest_restart(&set, GUEST_ID, 2u) == ZARC_CONFLICT);
    CHECK(set.conflicts == 2u);

    /* Restarting the controller advances its own generation. */
    CHECK(zarc_guest_restart(&set, HOST_ID, 2u) == ZARC_OK);
    CHECK(set.nodes[0].epoch == 2u);
    CHECK(set.session == false);
    CHECK(zarc_guest_session(&set) == ZARC_OK);
    CHECK(set.session_epoch == 2u);
}

static void test_aggregate(void)
{
    struct zarc_guest_set set;
    declare(&set);
    CHECK(zarc_guest_start(&set, HOST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_start(&set, GUEST_ID, 1u) == ZARC_OK);

    CHECK(zarc_guest_aggregate(&set, 0u) == ZARC_INVALID);
    /* Coordination happens under the controller session. */
    CHECK(zarc_guest_aggregate(&set, 500u) == ZARC_UNAVAILABLE);
    CHECK(set.refusals == 1u);
    CHECK(zarc_guest_session(&set) == ZARC_OK);

    /* The first request arms the bounded window. */
    CHECK(zarc_guest_aggregate(&set, 500u) == ZARC_UNAVAILABLE);
    CHECK(set.coordinator_ms == 500u);
    CHECK(zarc_guest_ready(&set, HOST_ID) == ZARC_OK);
    /* Inside the window the aggregate is still incomplete. */
    CHECK(zarc_guest_aggregate(&set, 600u) == ZARC_UNAVAILABLE);
    CHECK(set.shutdown_complete == false);
    /* Clock regression is refused, not treated as an expiry. */
    CHECK(zarc_guest_aggregate(&set, 400u) == ZARC_INVALID);
    /* Past the window the missing guest takes the approved fallback status. */
    CHECK(zarc_guest_aggregate(&set, 601u) == ZARC_OK);
    CHECK(set.shutdown_complete == true);
    CHECK(set.fallbacks == 1u);
    CHECK(set.nodes[1].fallback == true);
    CHECK(set.nodes[1].shutdown_ready == false);
    CHECK(set.nodes[0].fallback == false);

    /* A complete round reports no fallback. */
    declare(&set);
    CHECK(zarc_guest_start(&set, HOST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_start(&set, GUEST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_session(&set) == ZARC_OK);
    CHECK(zarc_guest_ready(&set, HOST_ID) == ZARC_OK);
    CHECK(zarc_guest_ready(&set, GUEST_ID) == ZARC_OK);
    CHECK(zarc_guest_aggregate(&set, 900u) == ZARC_OK);
    CHECK(set.shutdown_complete == true);
    CHECK(set.fallbacks == 0u);
    CHECK(set.coordinator_ms == 0u);

    /* No window configured at all is a configuration error, not an open wait. */
    memset(&set, 0, sizeof(set));
    CHECK(zarc_guest_declare(&set, HOST_ID, 1u, ZARC_AVAIL_STARTUP, true) ==
        ZARC_OK);
    CHECK(zarc_guest_start(&set, HOST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_session(&set) == ZARC_OK);
    CHECK(zarc_guest_aggregate(&set, 10u) == ZARC_INVALID);
}

static void test_availability(void)
{
    struct zarc_guest_set set;
    declare(&set);
    /* Nothing is served before the controller runs. */
    CHECK(zarc_guest_available(&set) == 0u);
    CHECK(zarc_guest_start(&set, HOST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_available(&set) ==
        (ZARC_AVAIL_STARTUP | ZARC_AVAIL_RESET | ZARC_AVAIL_MAINTENANCE));
    /* Maintenance survives a guest outage; communication does not. */
    CHECK((zarc_guest_available(&set) & ZARC_AVAIL_COMMUNICATION) == 0u);
    CHECK(zarc_guest_start(&set, GUEST_ID, 1u) == ZARC_OK);
    CHECK((zarc_guest_available(&set) & ZARC_AVAIL_COMMUNICATION) != 0u);
    CHECK((zarc_guest_available(&set) & ZARC_AVAIL_MAINTENANCE) != 0u);
    CHECK(zarc_guest_available(NULL) == 0u);
}

static void test_recovery_order(void)
{
    struct zarc_guest_set set;
    uint32_t id = 0u;
    declare(&set);
    CHECK(zarc_guest_recovery_next(NULL, &id) == ZARC_INVALID);
    CHECK(zarc_guest_recovery_next(&set, NULL) == ZARC_INVALID);
    /* The approved order is the declared rank, not declaration order. */
    CHECK(zarc_guest_recovery_next(&set, &id) == ZARC_OK);
    CHECK(id == HOST_ID);
    CHECK(zarc_guest_start(&set, HOST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_recovery_next(&set, &id) == ZARC_OK);
    CHECK(id == GUEST_ID);
    CHECK(zarc_guest_start(&set, GUEST_ID, 1u) == ZARC_OK);
    CHECK(zarc_guest_recovery_next(&set, &id) == ZARC_UNAVAILABLE);
}

int main(void)
{
    test_declaration();
    test_start_and_session();
    test_restart_invalidates();
    test_aggregate();
    test_availability();
    test_recovery_order();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-GUEST-LIFECYCLE PASS\n");
    return 0;
}
