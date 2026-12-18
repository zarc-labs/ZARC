/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/host_adapter.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void test_session_restart(void)
{
    struct zarc_host_session session;
    memset(&session, 0, sizeof(session));

    CHECK(zarc_host_snapshot(&session) == ZARC_INVALID);
    CHECK(zarc_host_open(&session, 100u) == ZARC_OK);
    CHECK(session.epoch == 1u);
    /* No snapshot yet, so nothing may be assumed. */
    CHECK(zarc_host_assume(&session, "range") == ZARC_UNAVAILABLE);
    CHECK(!zarc_host_value_valid(&session, "range"));

    CHECK(zarc_host_snapshot(&session) == ZARC_OK);
    CHECK(zarc_host_assume(&session, "range") == ZARC_OK);
    CHECK(zarc_host_assume(&session, "range") == ZARC_CONFLICT);
    CHECK(zarc_host_assume(&session, "") == ZARC_INVALID);
    CHECK(zarc_host_assume(&session, "abcdefghijklmnopqrstuvwxyz") == ZARC_INVALID);
    CHECK(zarc_host_value_valid(&session, "range"));
    CHECK(!zarc_host_value_valid(&session, "unrecorded"));

    /* A restart invalidates the snapshot and every outstanding assumption. */
    CHECK(zarc_host_restart(&session, 200u) == ZARC_OK);
    CHECK(session.epoch == 2u);
    CHECK(session.restarts == 1u);
    CHECK(session.invalidations == 1u);
    CHECK(!session.snapshot_current);
    CHECK(!zarc_host_value_valid(&session, "range"));
    CHECK(zarc_host_assume(&session, "range") == ZARC_UNAVAILABLE);

    /* A fresh snapshot re-establishes the value under the new epoch only. */
    CHECK(zarc_host_snapshot(&session) == ZARC_OK);
    CHECK(zarc_host_assume(&session, "range") == ZARC_OK);
    CHECK(zarc_host_value_valid(&session, "range"));
    CHECK(session.assumptions[0].epoch == 2u);
}

static void test_assumption_bounds(void)
{
    struct zarc_host_session session;
    size_t i;
    memset(&session, 0, sizeof(session));
    CHECK(zarc_host_open(&session, 0u) == ZARC_OK);
    CHECK(zarc_host_snapshot(&session) == ZARC_OK);
    for (i = 0; i < ZARC_HOST_ASSUMPTIONS; i++) {
        char key[ZARC_HOST_NAME_MAX];
        snprintf(key, sizeof(key), "k%u", (unsigned)i);
        CHECK(zarc_host_assume(&session, key) == ZARC_OK);
    }
    CHECK(zarc_host_assume(&session, "overflow") == ZARC_FULL);
    CHECK(zarc_host_restart(&session, 10u) == ZARC_OK);
    CHECK(session.invalidations == ZARC_HOST_ASSUMPTIONS);
    CHECK(session.assumption_count == 0u);
}

static void test_shutdown_coordination(void)
{
    struct zarc_shutdown_coordination coord;
    char status[ZARC_HOST_NAME_MAX];
    memset(&coord, 0, sizeof(coord));

    CHECK(zarc_shutdown_register(&coord, "", 500u) == ZARC_INVALID);
    CHECK(zarc_shutdown_register(&coord, "media", 0u) == ZARC_INVALID);
    CHECK(zarc_shutdown_register(&coord, "media", 500u) == ZARC_OK);
    CHECK(zarc_shutdown_register(&coord, "media", 500u) == ZARC_CONFLICT);
    CHECK(zarc_shutdown_register(&coord, "cluster", 500u) == ZARC_OK);

    CHECK(zarc_shutdown_report(&coord, "nav", ZARC_GUEST_READY, 1000u)
        == ZARC_UNAVAILABLE);
    CHECK(zarc_shutdown_report(&coord, "media", ZARC_GUEST_UNKNOWN, 1000u)
        == ZARC_INVALID);
    CHECK(zarc_shutdown_poll(&coord, 1000u, status, sizeof(status)) == ZARC_INVALID);

    CHECK(zarc_shutdown_begin(&coord, 1000u) == ZARC_OK);
    CHECK(zarc_shutdown_begin(&coord, 1000u) == ZARC_CONFLICT);
    CHECK(zarc_shutdown_poll(&coord, 1000u, status, sizeof(status)) == ZARC_UNAVAILABLE);
    CHECK(strcmp(status, "pending") == 0);

    CHECK(zarc_shutdown_report(&coord, "media", ZARC_GUEST_READY, 1000u) == ZARC_OK);
    CHECK(zarc_shutdown_poll(&coord, 1010u, status, sizeof(status)) == ZARC_UNAVAILABLE);
    CHECK(zarc_shutdown_report(&coord, "cluster", ZARC_GUEST_READY, 1010u) == ZARC_OK);
    CHECK(zarc_shutdown_poll(&coord, 1020u, status, sizeof(status)) == ZARC_OK);
    CHECK(strcmp(status, "ready") == 0);

    /* A guest that refuses readiness cannot be waited out indefinitely. */
    CHECK(zarc_shutdown_begin(&coord, 2000u) == ZARC_OK);
    CHECK(zarc_shutdown_report(&coord, "media", ZARC_GUEST_NOT_READY, 2000u) == ZARC_OK);
    CHECK(zarc_shutdown_report(&coord, "cluster", ZARC_GUEST_READY, 2000u) == ZARC_OK);
    CHECK(zarc_shutdown_poll(&coord, 2400u, status, sizeof(status)) == ZARC_UNAVAILABLE);
    CHECK(zarc_shutdown_poll(&coord, 2600u, status, sizeof(status)) == ZARC_EXPIRED);
    CHECK(strcmp(status, "fallback:unready") == 0);
    CHECK(coord.fallbacks == 1u);

    /* A readiness report older than the window is not evidence of readiness. */
    CHECK(zarc_shutdown_begin(&coord, 3000u) == ZARC_OK);
    CHECK(zarc_shutdown_report(&coord, "media", ZARC_GUEST_READY, 3000u) == ZARC_OK);
    CHECK(zarc_shutdown_report(&coord, "cluster", ZARC_GUEST_READY, 3000u) == ZARC_OK);
    CHECK(zarc_shutdown_poll(&coord, 3600u, status, sizeof(status)) == ZARC_EXPIRED);
    CHECK(strcmp(status, "fallback:unready") == 0);
    CHECK(coord.fallbacks == 2u);
}

static void test_topology_availability(void)
{
    struct zarc_host_topology topology;
    char names[ZARC_HOST_NODES][ZARC_HOST_NAME_MAX];
    size_t count = 0;
    memset(&topology, 0, sizeof(topology));

    CHECK(zarc_host_node_add(&topology, "", 1u) == ZARC_INVALID);
    CHECK(zarc_host_node_add(&topology, "ctrl", 0u) == ZARC_INVALID);
    CHECK(zarc_host_node_add(&topology, "ctrl", 1u) == ZARC_OK);
    CHECK(zarc_host_node_add(&topology, "ctrl", 2u) == ZARC_CONFLICT);
    CHECK(zarc_host_node_add(&topology, "guest", 1u) == ZARC_INVALID);
    CHECK(zarc_host_node_add(&topology, "guest", 2u) == ZARC_OK);

    CHECK(zarc_host_node_available(&topology, "missing", ZARC_HOST_PHASE_STARTUP, true)
        == ZARC_UNAVAILABLE);
    CHECK(zarc_host_node_available(&topology, "ctrl", (enum zarc_host_phase)9, true)
        == ZARC_INVALID);

    CHECK(!zarc_host_phase_available(&topology, ZARC_HOST_PHASE_STARTUP));
    CHECK(zarc_host_node_available(&topology, "ctrl", ZARC_HOST_PHASE_STARTUP, true) == ZARC_OK);
    /* Availability is independent: the guest did not become available. */
    CHECK(!zarc_host_phase_available(&topology, ZARC_HOST_PHASE_STARTUP));
    CHECK(zarc_host_node_available(&topology, "ctrl", ZARC_HOST_PHASE_STARTUP, false) == ZARC_OK);
    CHECK(zarc_host_node_available(&topology, "guest", ZARC_HOST_PHASE_COMMUNICATION, true) == ZARC_OK);
    /* A phase nobody reported is not available. */
    CHECK(!zarc_host_phase_available(&topology, ZARC_HOST_PHASE_STARTUP));
    CHECK(!zarc_host_phase_available(&topology, ZARC_HOST_PHASE_MAINTENANCE));

    CHECK(zarc_host_recovery_order(&topology, names, 1u, &count) == ZARC_FULL);
    CHECK(zarc_host_recovery_order(&topology, names, ZARC_HOST_NODES, &count) == ZARC_OK);
    CHECK(count == 2u);
    CHECK(strcmp(names[0], "ctrl") == 0);
    CHECK(strcmp(names[1], "guest") == 0);
}

static void test_recovery_order_gap(void)
{
    struct zarc_host_topology topology;
    char names[ZARC_HOST_NODES][ZARC_HOST_NAME_MAX];
    size_t count = 0;
    memset(&topology, 0, sizeof(topology));
    CHECK(zarc_host_recovery_order(&topology, names, ZARC_HOST_NODES, &count)
        == ZARC_UNAVAILABLE);
    CHECK(zarc_host_node_add(&topology, "ctrl", 1u) == ZARC_OK);
    CHECK(zarc_host_node_add(&topology, "guest", 3u) == ZARC_OK);
    /* An approved order with a missing position is not an approved order. */
    CHECK(zarc_host_recovery_order(&topology, names, ZARC_HOST_NODES, &count)
        == ZARC_INCOMPATIBLE);
}

int main(void)
{
    test_session_restart();
    test_assumption_bounds();
    test_shutdown_coordination();
    test_topology_availability();
    test_recovery_order_gap();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-HOST-ADAPTER PASS\n");
    return 0;
}
