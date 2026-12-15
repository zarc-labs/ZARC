/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/zonal_traffic.h"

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

static struct zarc_zonal_interface *find_interface(struct zarc_zonal_domain *domain,
    const char *interface_name)
{
    size_t i;
    for (i = 0; i < domain->count && i < ZARC_ZONAL_INTERFACES; i++)
        if (strcmp(domain->interfaces[i].interface_name, interface_name) == 0)
            return &domain->interfaces[i];
    return NULL;
}

enum zarc_result zarc_zonal_interface_add(struct zarc_zonal_domain *domain,
    const char *interface_name, const char *application, const char *profile,
    uint32_t bandwidth_bps)
{
    struct zarc_zonal_interface *slot;
    if (domain == NULL) return ZARC_INVALID;
    if (!named(interface_name) || strlen(interface_name) >= ZARC_ZONAL_NAME_MAX)
        return ZARC_INVALID;
    if (!named(application) || strlen(application) >= ZARC_ZONAL_NAME_MAX)
        return ZARC_INVALID;
    if (!named(profile) || strlen(profile) >= ZARC_ZONAL_NAME_MAX) return ZARC_INVALID;
    if (bandwidth_bps == 0u) return ZARC_INVALID;
    if (find_interface(domain, interface_name) != NULL) return ZARC_CONFLICT;
    if (domain->count >= ZARC_ZONAL_INTERFACES) return ZARC_FULL;
    slot = &domain->interfaces[domain->count];
    memset(slot, 0, sizeof(*slot));
    copy_text(slot->interface_name, ZARC_ZONAL_NAME_MAX, interface_name);
    copy_text(slot->application, ZARC_ZONAL_NAME_MAX, application);
    copy_text(slot->profile, ZARC_ZONAL_NAME_MAX, profile);
    slot->bandwidth_bps = bandwidth_bps;
    slot->registered = true;
    domain->count++;
    return ZARC_OK;
}

enum zarc_result zarc_zonal_allocate(struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class,
    uint32_t bandwidth_bps, uint32_t queue_depth, uint32_t latency_budget_us,
    enum zarc_congestion_disposition congestion)
{
    struct zarc_zonal_interface *endpoint;
    struct zarc_traffic_allocation *slot;
    if (domain == NULL || !named(interface_name)) return ZARC_INVALID;
    if ((unsigned)traffic_class >= ZARC_TRAFFIC_CLASSES) return ZARC_INVALID;
    if (bandwidth_bps == 0u || queue_depth == 0u || latency_budget_us == 0u)
        return ZARC_INVALID;
    if ((unsigned)congestion > (unsigned)ZARC_CONGESTION_REPORT_ONLY) return ZARC_INVALID;
    endpoint = find_interface(domain, interface_name);
    if (endpoint == NULL || endpoint->lost) return ZARC_UNAVAILABLE;
    slot = &endpoint->traffic[(unsigned)traffic_class];
    if (slot->allocated) return ZARC_CONFLICT;
    if (endpoint->allocated_bps + bandwidth_bps > endpoint->bandwidth_bps) {
        domain->refusals++;
        return ZARC_DENIED;
    }
    memset(slot, 0, sizeof(*slot));
    slot->bandwidth_bps = bandwidth_bps;
    slot->queue_depth = queue_depth;
    slot->latency_budget_us = latency_budget_us;
    slot->congestion = congestion;
    slot->allocated = true;
    endpoint->allocated_bps += bandwidth_bps;
    return ZARC_OK;
}

enum zarc_result zarc_zonal_release(struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class)
{
    struct zarc_zonal_interface *endpoint;
    struct zarc_traffic_allocation *slot;
    if (domain == NULL || !named(interface_name)) return ZARC_INVALID;
    if ((unsigned)traffic_class >= ZARC_TRAFFIC_CLASSES) return ZARC_INVALID;
    endpoint = find_interface(domain, interface_name);
    if (endpoint == NULL) return ZARC_UNAVAILABLE;
    slot = &endpoint->traffic[(unsigned)traffic_class];
    if (!slot->allocated) return ZARC_CONFLICT;
    endpoint->allocated_bps -= slot->bandwidth_bps;
    memset(slot, 0, sizeof(*slot));
    return ZARC_OK;
}

enum zarc_result zarc_zonal_submit(struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class, uint32_t bytes)
{
    struct zarc_zonal_interface *endpoint;
    struct zarc_traffic_allocation *slot;
    if (domain == NULL || !named(interface_name)) return ZARC_INVALID;
    if ((unsigned)traffic_class >= ZARC_TRAFFIC_CLASSES) return ZARC_INVALID;
    if (bytes == 0u) return ZARC_INVALID;
    endpoint = find_interface(domain, interface_name);
    if (endpoint == NULL || endpoint->lost) return ZARC_UNAVAILABLE;
    slot = &endpoint->traffic[(unsigned)traffic_class];
    if (!slot->allocated) return ZARC_UNAVAILABLE;
    if (slot->pending_bytes + bytes > slot->queue_depth) {
        /* Congestion is accounted, not silently absorbed. */
        slot->dropped_bytes += bytes;
        slot->dropped_frames++;
        domain->queue_overflows++;
        return ZARC_FULL;
    }
    slot->pending_bytes += bytes;
    if (slot->pending_bytes > slot->high_water_bytes)
        slot->high_water_bytes = slot->pending_bytes;
    return ZARC_OK;
}

enum zarc_result zarc_zonal_drain(struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class, uint32_t bytes)
{
    struct zarc_zonal_interface *endpoint;
    struct zarc_traffic_allocation *slot;
    if (domain == NULL || !named(interface_name) || bytes == 0u) return ZARC_INVALID;
    if ((unsigned)traffic_class >= ZARC_TRAFFIC_CLASSES) return ZARC_INVALID;
    endpoint = find_interface(domain, interface_name);
    if (endpoint == NULL) return ZARC_UNAVAILABLE;
    slot = &endpoint->traffic[(unsigned)traffic_class];
    if (!slot->allocated) return ZARC_UNAVAILABLE;
    if (bytes > slot->pending_bytes) return ZARC_CONFLICT;
    slot->pending_bytes -= bytes;
    return ZARC_OK;
}

enum zarc_result zarc_zonal_measure(struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class,
    uint32_t elapsed_us, bool *met)
{
    struct zarc_zonal_interface *endpoint;
    struct zarc_traffic_allocation *slot;
    if (domain == NULL || !named(interface_name) || met == NULL) return ZARC_INVALID;
    if ((unsigned)traffic_class >= ZARC_TRAFFIC_CLASSES) return ZARC_INVALID;
    endpoint = find_interface(domain, interface_name);
    if (endpoint == NULL) return ZARC_UNAVAILABLE;
    slot = &endpoint->traffic[(unsigned)traffic_class];
    if (!slot->allocated) return ZARC_UNAVAILABLE;
    *met = elapsed_us <= slot->latency_budget_us;
    if (!*met) slot->misses++;
    return ZARC_OK;
}

enum zarc_result zarc_zonal_occupancy(const struct zarc_zonal_domain *domain,
    const char *interface_name, enum zarc_traffic_class traffic_class,
    uint32_t *pending_bytes)
{
    size_t i;
    if (domain == NULL || !named(interface_name) || pending_bytes == NULL)
        return ZARC_INVALID;
    if ((unsigned)traffic_class >= ZARC_TRAFFIC_CLASSES) return ZARC_INVALID;
    for (i = 0; i < domain->count && i < ZARC_ZONAL_INTERFACES; i++) {
        const struct zarc_zonal_interface *endpoint = &domain->interfaces[i];
        if (!endpoint->registered || strcmp(endpoint->interface_name, interface_name) != 0)
            continue;
        if (!endpoint->traffic[(unsigned)traffic_class].allocated) return ZARC_UNAVAILABLE;
        *pending_bytes = endpoint->traffic[(unsigned)traffic_class].pending_bytes;
        return ZARC_OK;
    }
    return ZARC_UNAVAILABLE;
}

enum zarc_result zarc_zonal_endpoint_loss(struct zarc_zonal_domain *domain,
    const char *interface_name)
{
    size_t i;
    struct zarc_zonal_interface *endpoint;
    if (domain == NULL || !named(interface_name)) return ZARC_INVALID;
    endpoint = find_interface(domain, interface_name);
    if (endpoint == NULL) return ZARC_UNAVAILABLE;
    if (endpoint->lost) return ZARC_CONFLICT;
    /* Only this endpoint's allocations are released; nothing else is touched. */
    for (i = 0; i < ZARC_TRAFFIC_CLASSES; i++)
        memset(&endpoint->traffic[i], 0, sizeof(endpoint->traffic[i]));
    endpoint->allocated_bps = 0u;
    endpoint->lost = true;
    domain->endpoint_losses++;
    return ZARC_OK;
}
