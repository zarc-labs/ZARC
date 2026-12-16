/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZONAL_TRAFFIC_H
#define ZARC_ZONAL_TRAFFIC_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate zonal traffic contract (ZARC-NET-004, ZARC-NET-007).
 *
 * Traffic classes are allocated per interface, application and profile inside
 * an explicit bandwidth and latency budget, with bounded queues and drop
 * accounting. Each interface is an independent endpoint: losing one releases
 * only that endpoint's allocations and leaves every other endpoint inside its
 * own allocated limits. No I/O. */

#define ZARC_ZONAL_NAME_MAX 24u
#define ZARC_TRAFFIC_CLASSES 3u
#define ZARC_ZONAL_INTERFACES 4u

enum zarc_traffic_class {
    ZARC_TRAFFIC_REALTIME = 0,
    ZARC_TRAFFIC_CONTROL = 1,
    ZARC_TRAFFIC_BULK = 2
};

enum zarc_congestion_disposition {
    ZARC_CONGESTION_DROP_LOWEST = 0,
    ZARC_CONGESTION_REPORT_ONLY = 1
};

struct zarc_traffic_allocation {
    uint32_t bandwidth_bps;
    uint32_t queue_depth;
    uint32_t latency_budget_us;
    uint32_t pending_bytes;
    uint32_t dropped_bytes;
    uint32_t dropped_frames;
    uint32_t high_water_bytes;
    uint32_t misses;
    enum zarc_congestion_disposition congestion;
    bool allocated;
};

struct zarc_zonal_interface {
    char interface_name[ZARC_ZONAL_NAME_MAX];
    char application[ZARC_ZONAL_NAME_MAX];
    char profile[ZARC_ZONAL_NAME_MAX];
    uint32_t bandwidth_bps;
    uint32_t allocated_bps;
    struct zarc_traffic_allocation traffic[ZARC_TRAFFIC_CLASSES];
    bool registered;
    bool lost;
};

struct zarc_zonal_domain {
    struct zarc_zonal_interface interfaces[ZARC_ZONAL_INTERFACES];
    uint8_t count;
    uint32_t refusals;
    uint32_t queue_overflows;
    uint32_t endpoint_losses;
};

enum zarc_result zarc_zonal_interface_add(struct zarc_zonal_domain *domain,
    const char *interface_name, const char *application, const char *profile,
    uint32_t bandwidth_bps);
enum zarc_result zarc_zonal_allocate(struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class,
    uint32_t bandwidth_bps, uint32_t queue_depth, uint32_t latency_budget_us,
    enum zarc_congestion_disposition congestion);
enum zarc_result zarc_zonal_release(struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class);
enum zarc_result zarc_zonal_submit(struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class, uint32_t bytes);
enum zarc_result zarc_zonal_drain(struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class, uint32_t bytes);
/* Records whether the class met its allocated latency for one exchange. */
enum zarc_result zarc_zonal_measure(struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class,
    uint32_t elapsed_us, bool *met);
enum zarc_result zarc_zonal_occupancy(const struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class,
    uint32_t *pending_bytes);
/* Contains an endpoint loss to that endpoint's allocated domain. */
enum zarc_result zarc_zonal_endpoint_loss(struct zarc_zonal_domain *domain,
    const char *interface_name);
#ifdef __cplusplus
}
#endif
#endif
