/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/zonal_traffic.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void test_allocation(void)
{
    struct zarc_zonal_domain domain;
    memset(&domain, 0, sizeof(domain));

    CHECK(zarc_zonal_interface_add(&domain, "", "nav", "default", 1000u) == ZARC_INVALID);
    CHECK(zarc_zonal_interface_add(&domain, "eth0", "", "default", 1000u) == ZARC_INVALID);
    CHECK(zarc_zonal_interface_add(&domain, "eth0", "nav", "default", 0u) == ZARC_INVALID);
    CHECK(zarc_zonal_interface_add(&domain, "eth0", "nav", "default", 1000u) == ZARC_OK);
    CHECK(zarc_zonal_interface_add(&domain, "eth0", "nav", "default", 1000u) == ZARC_CONFLICT);
    CHECK(zarc_zonal_interface_add(&domain, "eth1", "body", "default", 500u) == ZARC_OK);

    CHECK(zarc_zonal_allocate(&domain, "missing", ZARC_TRAFFIC_REALTIME, 100u, 64u, 500u,
        ZARC_CONGESTION_DROP_LOWEST) == ZARC_UNAVAILABLE);
    CHECK(zarc_zonal_allocate(&domain, "eth0", (enum zarc_traffic_class)9, 100u, 64u,
        500u, ZARC_CONGESTION_DROP_LOWEST) == ZARC_INVALID);
    CHECK(zarc_zonal_allocate(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 0u, 64u, 500u,
        ZARC_CONGESTION_DROP_LOWEST) == ZARC_INVALID);
    CHECK(zarc_zonal_allocate(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 600u, 64u, 500u,
        ZARC_CONGESTION_DROP_LOWEST) == ZARC_OK);
    CHECK(zarc_zonal_allocate(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 100u, 64u, 500u,
        ZARC_CONGESTION_DROP_LOWEST) == ZARC_CONFLICT);
    /* 600 + 500 exceeds the 1000 bps interface budget. */
    CHECK(zarc_zonal_allocate(&domain, "eth0", ZARC_TRAFFIC_BULK, 500u, 64u, 500u,
        ZARC_CONGESTION_DROP_LOWEST) == ZARC_DENIED);
    CHECK(domain.refusals == 1u);
    CHECK(zarc_zonal_allocate(&domain, "eth0", ZARC_TRAFFIC_BULK, 400u, 64u, 500u,
        ZARC_CONGESTION_REPORT_ONLY) == ZARC_OK);
    CHECK(zarc_zonal_release(&domain, "eth0", ZARC_TRAFFIC_BULK) == ZARC_OK);
    CHECK(zarc_zonal_release(&domain, "eth0", ZARC_TRAFFIC_BULK) == ZARC_CONFLICT);
    CHECK(domain.interfaces[0].allocated_bps == 600u);
}

static void test_queues_and_drops(void)
{
    struct zarc_zonal_domain domain;
    uint32_t pending = 0u;
    bool met = false;
    memset(&domain, 0, sizeof(domain));
    CHECK(zarc_zonal_interface_add(&domain, "eth0", "nav", "default", 1000u) == ZARC_OK);
    CHECK(zarc_zonal_allocate(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 600u, 100u, 500u,
        ZARC_CONGESTION_DROP_LOWEST) == ZARC_OK);
    CHECK(zarc_zonal_allocate(&domain, "eth0", ZARC_TRAFFIC_BULK, 200u, 100u, 5000u,
        ZARC_CONGESTION_REPORT_ONLY) == ZARC_OK);

    CHECK(zarc_zonal_submit(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 60u) == ZARC_OK);
    CHECK(zarc_zonal_submit(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 60u) == ZARC_FULL);
    CHECK(domain.queue_overflows == 1u);
    CHECK(domain.interfaces[0].traffic[ZARC_TRAFFIC_REALTIME].dropped_bytes == 60u);
    CHECK(domain.interfaces[0].traffic[ZARC_TRAFFIC_REALTIME].dropped_frames == 1u);
    CHECK(zarc_zonal_occupancy(&domain, "eth0", ZARC_TRAFFIC_REALTIME, &pending) == ZARC_OK);
    CHECK(pending == 60u);
    CHECK(zarc_zonal_occupancy(&domain, "eth0", ZARC_TRAFFIC_CONTROL, &pending)
        == ZARC_UNAVAILABLE);

    CHECK(zarc_zonal_drain(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 61u) == ZARC_CONFLICT);
    CHECK(zarc_zonal_drain(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 60u) == ZARC_OK);
    CHECK(zarc_zonal_submit(&domain, "eth0", ZARC_TRAFFIC_CONTROL, 10u) == ZARC_UNAVAILABLE);

    /* Allocated real-time class meets its budget; a miss is recorded. */
    CHECK(zarc_zonal_measure(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 400u, &met) == ZARC_OK);
    CHECK(met);
    CHECK(zarc_zonal_measure(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 900u, &met) == ZARC_OK);
    CHECK(!met);
    CHECK(domain.interfaces[0].traffic[ZARC_TRAFFIC_REALTIME].misses == 1u);
}

static void test_endpoint_loss_containment(void)
{
    struct zarc_zonal_domain domain;
    uint32_t pending = 0u;
    memset(&domain, 0, sizeof(domain));
    CHECK(zarc_zonal_interface_add(&domain, "eth0", "nav", "default", 1000u) == ZARC_OK);
    CHECK(zarc_zonal_interface_add(&domain, "eth1", "body", "default", 1000u) == ZARC_OK);
    CHECK(zarc_zonal_allocate(&domain, "eth0", ZARC_TRAFFIC_REALTIME, 600u, 100u, 500u,
        ZARC_CONGESTION_DROP_LOWEST) == ZARC_OK);
    CHECK(zarc_zonal_allocate(&domain, "eth1", ZARC_TRAFFIC_REALTIME, 600u, 100u, 500u,
        ZARC_CONGESTION_DROP_LOWEST) == ZARC_OK);
    CHECK(zarc_zonal_submit(&domain, "eth1", ZARC_TRAFFIC_REALTIME, 50u) == ZARC_OK);

    CHECK(zarc_zonal_endpoint_loss(&domain, "missing") == ZARC_UNAVAILABLE);
    CHECK(zarc_zonal_endpoint_loss(&domain, "eth0") == ZARC_OK);
    CHECK(zarc_zonal_endpoint_loss(&domain, "eth0") == ZARC_CONFLICT);
    CHECK(domain.endpoint_losses == 1u);

    /* The surviving endpoint keeps its allocation, occupancy and budget. */
    CHECK(domain.interfaces[1].allocated_bps == 600u);
    CHECK(zarc_zonal_occupancy(&domain, "eth1", ZARC_TRAFFIC_REALTIME, &pending) == ZARC_OK);
    CHECK(pending == 50u);
    CHECK(zarc_zonal_submit(&domain, "eth1", ZARC_TRAFFIC_REALTIME, 10u) == ZARC_OK);

    /* The lost endpoint refuses further allocation. */
    CHECK(zarc_zonal_allocate(&domain, "eth0", ZARC_TRAFFIC_BULK, 10u, 10u, 10u,
        ZARC_CONGESTION_DROP_LOWEST) == ZARC_UNAVAILABLE);
    CHECK(domain.interfaces[0].allocated_bps == 0u);
}

int main(void)
{
    test_allocation();
    test_queues_and_drops();
    test_endpoint_loss_containment();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-ZONAL-TRAFFIC PASS\n");
    return 0;
}
