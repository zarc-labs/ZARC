/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/routing_map.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0u) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static bool named(const char *text) { return text != NULL && text[0] != '\0'; }

enum zarc_result zarc_routing_declare(struct zarc_routing_map *map,
    const char *name, uint32_t version)
{
    if (map == NULL) return ZARC_INVALID;
    if (!named(name) || strlen(name) >= ZARC_ROUTE_NAME_MAX) return ZARC_INVALID;
    if (version == 0u) return ZARC_INVALID;
    memset(map, 0, sizeof(*map));
    copy_text(map->name, ZARC_ROUTE_NAME_MAX, name);
    map->version = version;
    map->declared = true;
    return ZARC_OK;
}

enum zarc_result zarc_routing_add(struct zarc_routing_map *map,
    const struct zarc_route_mapping *route)
{
    size_t i;
    if (map == NULL || route == NULL || !map->declared) return ZARC_INVALID;
    if (route->id == 0u) return ZARC_INVALID;
    if (route->source_signal == 0u || route->target_signal == 0u) return ZARC_INVALID;
    if ((unsigned)route->conversion > (unsigned)ZARC_CONV_ENUM) return ZARC_INVALID;
    if ((unsigned)route->drop > (unsigned)ZARC_DROP_ZERO) return ZARC_INVALID;
    if (route->freshness_ms == 0u) return ZARC_INVALID;
    if (route->conversion == ZARC_CONV_SCALE_OFFSET && route->denominator == 0)
        return ZARC_INVALID;
    /* A route whose policy or authority is undeclared is not generated input. */
    if (!route->authority_declared) {
        map->refusals++;
        return ZARC_DENIED;
    }
    if (route->version != map->version) {
        map->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    for (i = 0; i < map->route_count && i < ZARC_ROUTES; i++)
        if (map->routes[i].id == route->id) return ZARC_CONFLICT;
    if (map->route_count >= ZARC_ROUTES) return ZARC_FULL;
    map->routes[map->route_count] = *route;
    map->route_count++;
    return ZARC_OK;
}

enum zarc_result zarc_routing_resolve(const struct zarc_routing_map *map,
    uint16_t source_network, uint16_t source_signal,
    const struct zarc_route_mapping **route)
{
    size_t i;
    if (map == NULL || route == NULL) return ZARC_INVALID;
    if (!map->declared) return ZARC_INVALID;
    for (i = 0; i < map->route_count && i < ZARC_ROUTES; i++) {
        const struct zarc_route_mapping *candidate = &map->routes[i];
        if (candidate->source_network != source_network) continue;
        if (candidate->source_signal != source_signal) continue;
        *route = candidate;
        return ZARC_OK;
    }
    return ZARC_UNAVAILABLE;
}

static size_t route_index(const struct zarc_routing_map *map,
    const struct zarc_route_mapping *route)
{
    size_t i;
    for (i = 0; i < map->route_count && i < ZARC_ROUTES; i++)
        if (&map->routes[i] == route) return i;
    return ZARC_ROUTES;
}

/* Scale arithmetic saturates at the representable int32 range; it never wraps
 * and never silently publishes a wrapped value. The saturation is reported
 * through *clamped so the caller-side disposition counter records it (MD-D1-02).
 * The product of two int32 operands cannot overflow int64, and the zero
 * denominator is refused at declaration, so the division itself is total. */
static int32_t convert(const struct zarc_route_mapping *route, int32_t value,
    bool *clamped)
{
    int64_t scaled;
    *clamped = false;
    switch (route->conversion) {
    case ZARC_CONV_SCALE_OFFSET:
        scaled = ((int64_t)value * (int64_t)route->numerator) /
            (int64_t)route->denominator;
        scaled += (int64_t)route->offset;
        if (scaled > (int64_t)INT32_MAX) {
            scaled = (int64_t)INT32_MAX;
            *clamped = true;
        } else if (scaled < (int64_t)INT32_MIN) {
            scaled = (int64_t)INT32_MIN;
            *clamped = true;
        }
        return (int32_t)scaled;
    case ZARC_CONV_ENUM:
    case ZARC_CONV_IDENTITY:
    default:
        return value;
    }
}

enum zarc_result zarc_routing_translate(struct zarc_routing_map *map,
    uint16_t source_network, uint16_t source_signal, int32_t value,
    uint32_t observed_ms, uint32_t now_ms, int32_t *out,
    enum zarc_route_disposition *disposition)
{
    const struct zarc_route_mapping *route = NULL;
    size_t index;
    if (map == NULL || out == NULL || disposition == NULL) return ZARC_INVALID;
    if (zarc_routing_resolve(map, source_network, source_signal, &route) != ZARC_OK) {
        *disposition = ZARC_ROUTE_UNMAPPED;
        map->refusals++;
        return ZARC_UNAVAILABLE;
    }
    index = route_index(map, route);
    if (now_ms - observed_ms > route->freshness_ms) {
        /* Every stale-drop disposition writes a defined output. A dropped
         * sample publishes the neutral zero, never the caller's previous
         * contents, so an ignored return value cannot forward an
         * indeterminate reading (MD-D1-02). The disposition and the route's
         * declared drop policy remain the authority on why. */
        switch (route->drop) {
        case ZARC_DROP_LAST_KNOWN:
            if (index < ZARC_ROUTES && map->last_valid[index]) {
                *out = map->last_known[index];
                *disposition = ZARC_ROUTE_LAST_KNOWN;
                map->refusals++;
                return ZARC_EXPIRED;
            }
            *out = 0;
            *disposition = ZARC_ROUTE_DROPPED_STALE;
            break;
        case ZARC_DROP_ZERO:
            *out = 0;
            *disposition = ZARC_ROUTE_DROPPED_STALE;
            break;
        case ZARC_DROP_REFUSE:
        default:
            *out = 0;
            *disposition = ZARC_ROUTE_DROPPED_STALE;
            break;
        }
        map->refusals++;
        return ZARC_EXPIRED;
    }
    bool clamped = false;
    *out = convert(route, value, &clamped);
    if (clamped) map->conversions_clamped++;
    *disposition = ZARC_ROUTE_CONVERTED;
    if (index < ZARC_ROUTES) {
        map->last_known[index] = *out;
        map->last_valid[index] = true;
    }
    return ZARC_OK;
}

enum zarc_result zarc_routing_endpoint_restart(struct zarc_routing_map *map,
    uint16_t network)
{
    size_t i;
    bool touched = false;
    if (map == NULL || !map->declared) return ZARC_INVALID;
    for (i = 0; i < map->route_count && i < ZARC_ROUTES; i++) {
        if (map->routes[i].source_network != network) continue;
        map->last_valid[i] = false;
        map->last_known[i] = 0;
        touched = true;
    }
    return touched ? ZARC_OK : ZARC_UNAVAILABLE;
}
