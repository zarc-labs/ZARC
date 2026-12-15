/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/transport_profile.h"

#include <string.h>

static bool named(const char *text) { return text != NULL && text[0] != '\0'; }

enum zarc_result zarc_transport_publish(struct zarc_transport_registry *registry,
    const struct zarc_transport_provider *provider)
{
    size_t i;
    struct zarc_transport_provider *slot;
    if (registry == NULL || provider == NULL) return ZARC_INVALID;
    if (!named(provider->name) || strlen(provider->name) >= ZARC_TRANSPORT_NAME_MAX) {
        registry->refusals++;
        return ZARC_INVALID;
    }
    if (!named(provider->media) || strlen(provider->media) >= ZARC_TRANSPORT_NAME_MAX) {
        registry->refusals++;
        return ZARC_INVALID;
    }
    if (provider->max_payload == 0u || provider->max_queue == 0u ||
        provider->latency_budget_us == 0u) {
        registry->refusals++;
        return ZARC_INVALID;
    }
    if ((unsigned)provider->ordering > (unsigned)ZARC_ORDER_ORDERED ||
        (unsigned)provider->delivery > (unsigned)ZARC_DELIVERY_RELIABLE ||
        (unsigned)provider->backpressure > (unsigned)ZARC_BACKPRESSURE_REPORT) {
        registry->refusals++;
        return ZARC_INVALID;
    }
    /* The failure mapping is part of the published contract, not optional. */
    if (provider->failure_count == 0u || provider->failure_count > ZARC_TRANSPORT_FAILURES) {
        registry->refusals++;
        return ZARC_INVALID;
    }
    for (i = 0; i < provider->failure_count; i++) {
        if (!named(provider->failure_map[i]) ||
            strlen(provider->failure_map[i]) >= ZARC_TRANSPORT_NAME_MAX) {
            registry->refusals++;
            return ZARC_INVALID;
        }
    }
    for (i = 0; i < registry->count; i++) {
        if (strcmp(registry->providers[i].name, provider->name) == 0) {
            registry->refusals++;
            return ZARC_CONFLICT;
        }
    }
    if (registry->count >= (uint8_t)(sizeof(registry->providers) /
        sizeof(registry->providers[0]))) return ZARC_FULL;
    slot = &registry->providers[registry->count];
    *slot = *provider;
    registry->count++;
    return ZARC_OK;
}

enum zarc_result zarc_transport_find(const struct zarc_transport_registry *registry,
    const char *name, const struct zarc_transport_provider **provider)
{
    size_t i;
    if (registry == NULL || provider == NULL || !named(name)) return ZARC_INVALID;
    for (i = 0; i < registry->count; i++) {
        if (strcmp(registry->providers[i].name, name) == 0) {
            *provider = &registry->providers[i];
            return ZARC_OK;
        }
    }
    return ZARC_UNAVAILABLE;
}

enum zarc_result zarc_transport_conform(const struct zarc_transport_provider *provider,
    const struct zarc_transport_requirement *requirement,
    enum zarc_transport_gap *gap)
{
    size_t i;
    if (provider == NULL || requirement == NULL || gap == NULL) return ZARC_INVALID;
    *gap = ZARC_TRANSPORT_COMPLETE;
    if (!named(provider->name) || !named(provider->media)) {
        *gap = ZARC_TRANSPORT_IDENTITY_GAP;
        return ZARC_INCOMPATIBLE;
    }
    if (provider->failure_count == 0u) {
        *gap = ZARC_TRANSPORT_FAILURE_MAP_GAP;
        return ZARC_INCOMPATIBLE;
    }
    for (i = 0; i < provider->failure_count; i++) {
        if (!named(provider->failure_map[i])) {
            *gap = ZARC_TRANSPORT_FAILURE_MAP_GAP;
            return ZARC_INCOMPATIBLE;
        }
    }
    if (requirement->require_ordering && provider->ordering != ZARC_ORDER_ORDERED) {
        *gap = ZARC_TRANSPORT_ORDERING_GAP;
        return ZARC_INCOMPATIBLE;
    }
    if (requirement->require_reliable && provider->delivery != ZARC_DELIVERY_RELIABLE) {
        *gap = ZARC_TRANSPORT_DELIVERY_GAP;
        return ZARC_INCOMPATIBLE;
    }
    if (provider->max_payload < requirement->min_payload) {
        *gap = ZARC_TRANSPORT_SIZING_GAP;
        return ZARC_INCOMPATIBLE;
    }
    if (requirement->require_backpressure &&
        provider->backpressure == ZARC_BACKPRESSURE_NONE) {
        *gap = ZARC_TRANSPORT_BACKPRESSURE_GAP;
        return ZARC_INCOMPATIBLE;
    }
    if (provider->max_queue < requirement->min_queue) {
        *gap = ZARC_TRANSPORT_QUEUE_GAP;
        return ZARC_INCOMPATIBLE;
    }
    if (requirement->max_latency_us != 0u &&
        provider->latency_budget_us > requirement->max_latency_us) {
        *gap = ZARC_TRANSPORT_LATENCY_GAP;
        return ZARC_INCOMPATIBLE;
    }
    return ZARC_OK;
}

struct zarc_protocol_limits {
    uint32_t payload_bytes;
    uint32_t bitrate_kbps;
    bool cyclic_required;
};

static bool protocol_limits(enum zarc_network_protocol protocol,
    struct zarc_protocol_limits *limits)
{
    switch (protocol) {
    case ZARC_NET_CAN_CLASSIC:
        limits->payload_bytes = 8u;
        limits->bitrate_kbps = 1000u;
        limits->cyclic_required = false;
        return true;
    case ZARC_NET_CAN_FD:
        limits->payload_bytes = 64u;
        limits->bitrate_kbps = 8000u;
        limits->cyclic_required = false;
        return true;
    case ZARC_NET_CAN_XL:
        limits->payload_bytes = 2048u;
        limits->bitrate_kbps = 20000u;
        limits->cyclic_required = false;
        return true;
    case ZARC_NET_FLEXRAY:
        limits->payload_bytes = 254u;
        limits->bitrate_kbps = 10000u;
        limits->cyclic_required = true;
        return true;
    }
    return false;
}

enum zarc_result zarc_network_contract_check(const struct zarc_network_contract *contract,
    enum zarc_network_violation *violation)
{
    struct zarc_protocol_limits limits;
    if (contract == NULL || violation == NULL) return ZARC_INVALID;
    *violation = ZARC_NETWORK_PERMITTED;
    if ((unsigned)contract->protocol > (unsigned)ZARC_NET_FLEXRAY) {
        *violation = ZARC_NETWORK_UNSUPPORTED_PROTOCOL;
        return ZARC_INCOMPATIBLE;
    }
    if (!protocol_limits(contract->protocol, &limits)) {
        *violation = ZARC_NETWORK_UNSUPPORTED_PROTOCOL;
        return ZARC_INCOMPATIBLE;
    }
    if (contract->payload_bytes == 0u || contract->payload_bytes > limits.payload_bytes) {
        *violation = ZARC_NETWORK_PAYLOAD_EXCEEDED;
        return ZARC_INCOMPATIBLE;
    }
    if (contract->bitrate_kbps == 0u || contract->bitrate_kbps > limits.bitrate_kbps) {
        *violation = ZARC_NETWORK_BITRATE_EXCEEDED;
        return ZARC_INCOMPATIBLE;
    }
    if (limits.cyclic_required) {
        if (contract->cycle_us < 1000u || contract->cycle_us > 16000u) {
            *violation = ZARC_NETWORK_CYCLE_INCOMPATIBLE;
            return ZARC_INCOMPATIBLE;
        }
    } else if (contract->cycle_us != 0u && contract->cycle_us < 1000u) {
        *violation = ZARC_NETWORK_CYCLE_INCOMPATIBLE;
        return ZARC_INCOMPATIBLE;
    }
    if (!contract->semantic_versioned) {
        *violation = ZARC_NETWORK_SEMANTIC_UNVERSIONED;
        return ZARC_INCOMPATIBLE;
    }
    return ZARC_OK;
}
