/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_TRANSPORT_PROFILE_H
#define ZARC_TRANSPORT_PROFILE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate transport publication and network-constraint contract
 * (ZARC-CON-018, ZARC-NET-005).
 *
 * A transport provider must publish its ordering, delivery, sizing,
 * backpressure and failure mapping before a binding may rely on it, and a
 * network contract is refused when it exceeds the physical limits of the
 * selected protocol or carries no versioned semantic contract. No I/O. */

#define ZARC_TRANSPORT_NAME_MAX 24u
#define ZARC_TRANSPORT_FAILURES 4u

enum zarc_transport_ordering { ZARC_ORDER_UNORDERED = 0, ZARC_ORDER_ORDERED = 1 };
enum zarc_transport_delivery { ZARC_DELIVERY_BEST_EFFORT = 0, ZARC_DELIVERY_RELIABLE = 1 };
enum zarc_transport_backpressure {
    ZARC_BACKPRESSURE_NONE = 0,
    ZARC_BACKPRESSURE_DROP_OLDEST = 1,
    ZARC_BACKPRESSURE_BLOCK = 2,
    ZARC_BACKPRESSURE_REPORT = 3
};

struct zarc_transport_provider {
    char name[ZARC_TRANSPORT_NAME_MAX];
    char media[ZARC_TRANSPORT_NAME_MAX];
    uint32_t max_payload;
    uint32_t max_queue;
    uint32_t latency_budget_us;
    enum zarc_transport_ordering ordering;
    enum zarc_transport_delivery delivery;
    enum zarc_transport_backpressure backpressure;
    char failure_map[ZARC_TRANSPORT_FAILURES][ZARC_TRANSPORT_NAME_MAX];
    uint8_t failure_count;
};

struct zarc_transport_requirement {
    bool require_ordering;
    bool require_reliable;
    bool require_backpressure;
    uint32_t min_payload;
    uint32_t min_queue;
    uint32_t max_latency_us;
};

enum zarc_transport_gap {
    ZARC_TRANSPORT_COMPLETE = 0,
    ZARC_TRANSPORT_IDENTITY_GAP,
    ZARC_TRANSPORT_ORDERING_GAP,
    ZARC_TRANSPORT_DELIVERY_GAP,
    ZARC_TRANSPORT_SIZING_GAP,
    ZARC_TRANSPORT_BACKPRESSURE_GAP,
    ZARC_TRANSPORT_QUEUE_GAP,
    ZARC_TRANSPORT_LATENCY_GAP,
    ZARC_TRANSPORT_FAILURE_MAP_GAP
};

struct zarc_transport_registry {
    struct zarc_transport_provider providers[4];
    uint8_t count;
    uint32_t refusals;
};

/* A provider that does not publish a failure mapping is not publishable. */
enum zarc_result zarc_transport_publish(struct zarc_transport_registry *registry,
    const struct zarc_transport_provider *provider);
enum zarc_result zarc_transport_find(const struct zarc_transport_registry *registry,
    const char *name, const struct zarc_transport_provider **provider);
/* Reports the first unsatisfied capability so the binding gap is actionable. */
enum zarc_result zarc_transport_conform(const struct zarc_transport_provider *provider,
    const struct zarc_transport_requirement *requirement,
    enum zarc_transport_gap *gap);

enum zarc_network_protocol {
    ZARC_NET_CAN_CLASSIC = 0,
    ZARC_NET_CAN_FD = 1,
    ZARC_NET_CAN_XL = 2,
    ZARC_NET_FLEXRAY = 3
};

struct zarc_network_contract {
    enum zarc_network_protocol protocol;
    uint32_t payload_bytes;
    uint32_t bitrate_kbps;
    uint32_t cycle_us;          /* 0 = event driven */
    bool semantic_versioned;
};

enum zarc_network_violation {
    ZARC_NETWORK_PERMITTED = 0,
    ZARC_NETWORK_UNSUPPORTED_PROTOCOL,
    ZARC_NETWORK_PAYLOAD_EXCEEDED,
    ZARC_NETWORK_BITRATE_EXCEEDED,
    ZARC_NETWORK_CYCLE_INCOMPATIBLE,
    ZARC_NETWORK_SEMANTIC_UNVERSIONED
};

enum zarc_result zarc_network_contract_check(const struct zarc_network_contract *contract,
    enum zarc_network_violation *violation);
#ifdef __cplusplus
}
#endif
#endif
