/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ROUTING_MAP_H
#define ZARC_ROUTING_MAP_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate signal and service routing contract (ZARC-CON-022).
 *
 * A routing map is generated and versioned. Each route declares its conversion,
 * freshness, authority and dropping policy, so a mismatch, an unavailable
 * signal or an overload has a defined disposition instead of an inferred one.
 * State is per network: restarting one endpoint clears only that network's
 * cached values. No I/O. */

#define ZARC_ROUTE_NAME_MAX 24u
#define ZARC_ROUTES 6u

enum zarc_route_conversion {
    ZARC_CONV_IDENTITY = 0,
    ZARC_CONV_SCALE_OFFSET = 1,
    ZARC_CONV_ENUM = 2
};

enum zarc_route_drop {
    ZARC_DROP_REFUSE = 0,
    ZARC_DROP_LAST_KNOWN = 1,
    ZARC_DROP_ZERO = 2
};

enum zarc_route_disposition {
    ZARC_ROUTE_CONVERTED = 0,
    ZARC_ROUTE_LAST_KNOWN,
    ZARC_ROUTE_DROPPED_STALE,
    ZARC_ROUTE_UNMAPPED
};

struct zarc_route_mapping {
    uint32_t id;
    uint32_t version;
    uint16_t source_network;
    uint16_t source_signal;
    uint16_t target_network;
    uint16_t target_signal;
    enum zarc_route_conversion conversion;
    int32_t numerator;
    int32_t denominator;
    int32_t offset;
    uint32_t freshness_ms;
    enum zarc_route_drop drop;
    bool authority_declared;
};

struct zarc_routing_map {
    char name[ZARC_ROUTE_NAME_MAX];
    uint32_t version;
    struct zarc_route_mapping routes[ZARC_ROUTES];
    uint8_t route_count;
    int32_t last_known[ZARC_ROUTES];
    bool last_valid[ZARC_ROUTES];
    uint32_t refusals;
    bool declared;
};

/* A generated map carries a name and a non-zero version. */
enum zarc_result zarc_routing_declare(struct zarc_routing_map *map,
    const char *name, uint32_t version);
/* Authority and drop policy must be explicit; a route version must match the
 * map version, otherwise the mapping is a mismatch, not a route. */
enum zarc_result zarc_routing_add(struct zarc_routing_map *map,
    const struct zarc_route_mapping *route);
enum zarc_result zarc_routing_resolve(const struct zarc_routing_map *map,
    uint16_t source_network, uint16_t source_signal,
    const struct zarc_route_mapping **route);
enum zarc_result zarc_routing_translate(struct zarc_routing_map *map,
    uint16_t source_network, uint16_t source_signal, int32_t value,
    uint32_t observed_ms, uint32_t now_ms, int32_t *out,
    enum zarc_route_disposition *disposition);
/* Clears cached values for one network only; other networks are untouched. */
enum zarc_result zarc_routing_endpoint_restart(struct zarc_routing_map *map,
    uint16_t network);
#ifdef __cplusplus
}
#endif
#endif
