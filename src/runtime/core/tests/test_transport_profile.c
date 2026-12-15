/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/transport_profile.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_transport_provider ordered_provider(void)
{
    struct zarc_transport_provider provider;
    memset(&provider, 0, sizeof(provider));
    strcpy(provider.name, "someip-tcp");
    strcpy(provider.media, "ethernet");
    provider.max_payload = 1400u;
    provider.max_queue = 32u;
    provider.latency_budget_us = 5000u;
    provider.ordering = ZARC_ORDER_ORDERED;
    provider.delivery = ZARC_DELIVERY_RELIABLE;
    provider.backpressure = ZARC_BACKPRESSURE_BLOCK;
    strcpy(provider.failure_map[0], "retry");
    strcpy(provider.failure_map[1], "disconnect-reported");
    provider.failure_count = 2u;
    return provider;
}

static void test_publication(void)
{
    struct zarc_transport_registry registry;
    struct zarc_transport_provider provider = ordered_provider();
    const struct zarc_transport_provider *found = NULL;
    memset(&registry, 0, sizeof(registry));

    provider.name[0] = '\0';
    CHECK(zarc_transport_publish(&registry, &provider) == ZARC_INVALID);
    provider = ordered_provider();
    provider.media[0] = '\0';
    CHECK(zarc_transport_publish(&registry, &provider) == ZARC_INVALID);
    provider = ordered_provider();
    provider.max_payload = 0u;
    CHECK(zarc_transport_publish(&registry, &provider) == ZARC_INVALID);
    provider = ordered_provider();
    provider.failure_count = 0u;
    CHECK(zarc_transport_publish(&registry, &provider) == ZARC_INVALID);
    provider = ordered_provider();
    provider.failure_map[1][0] = '\0';
    CHECK(zarc_transport_publish(&registry, &provider) == ZARC_INVALID);
    CHECK(registry.refusals == 5u);

    provider = ordered_provider();
    CHECK(zarc_transport_publish(&registry, &provider) == ZARC_OK);
    CHECK(zarc_transport_publish(&registry, &provider) == ZARC_CONFLICT);
    CHECK(zarc_transport_find(&registry, "someip-tcp", &found) == ZARC_OK);
    CHECK(found != NULL);
    CHECK(found->max_payload == 1400u);
    CHECK(zarc_transport_find(&registry, "missing", &found) == ZARC_UNAVAILABLE);
}

static void test_conformance(void)
{
    struct zarc_transport_provider provider = ordered_provider();
    struct zarc_transport_requirement requirement;
    enum zarc_transport_gap gap = ZARC_TRANSPORT_COMPLETE;
    memset(&requirement, 0, sizeof(requirement));

    requirement.min_payload = 64u;
    requirement.min_queue = 8u;
    requirement.max_latency_us = 10000u;
    requirement.require_ordering = true;
    requirement.require_reliable = true;
    requirement.require_backpressure = true;
    CHECK(zarc_transport_conform(&provider, &requirement, &gap) == ZARC_OK);
    CHECK(gap == ZARC_TRANSPORT_COMPLETE);

    provider.ordering = ZARC_ORDER_UNORDERED;
    CHECK(zarc_transport_conform(&provider, &requirement, &gap) == ZARC_INCOMPATIBLE);
    CHECK(gap == ZARC_TRANSPORT_ORDERING_GAP);
    provider = ordered_provider();

    provider.delivery = ZARC_DELIVERY_BEST_EFFORT;
    CHECK(zarc_transport_conform(&provider, &requirement, &gap) == ZARC_INCOMPATIBLE);
    CHECK(gap == ZARC_TRANSPORT_DELIVERY_GAP);
    provider = ordered_provider();

    requirement.min_payload = 2048u;
    CHECK(zarc_transport_conform(&provider, &requirement, &gap) == ZARC_INCOMPATIBLE);
    CHECK(gap == ZARC_TRANSPORT_SIZING_GAP);
    requirement.min_payload = 64u;

    provider.backpressure = ZARC_BACKPRESSURE_NONE;
    CHECK(zarc_transport_conform(&provider, &requirement, &gap) == ZARC_INCOMPATIBLE);
    CHECK(gap == ZARC_TRANSPORT_BACKPRESSURE_GAP);
    provider = ordered_provider();

    requirement.min_queue = 64u;
    CHECK(zarc_transport_conform(&provider, &requirement, &gap) == ZARC_INCOMPATIBLE);
    CHECK(gap == ZARC_TRANSPORT_QUEUE_GAP);
    requirement.min_queue = 8u;

    requirement.max_latency_us = 1000u;
    CHECK(zarc_transport_conform(&provider, &requirement, &gap) == ZARC_INCOMPATIBLE);
    CHECK(gap == ZARC_TRANSPORT_LATENCY_GAP);

    provider.failure_count = 0u;
    CHECK(zarc_transport_conform(&provider, &requirement, &gap) == ZARC_INCOMPATIBLE);
    CHECK(gap == ZARC_TRANSPORT_FAILURE_MAP_GAP);
}

static struct zarc_network_contract contract(enum zarc_network_protocol protocol)
{
    struct zarc_network_contract value;
    memset(&value, 0, sizeof(value));
    value.protocol = protocol;
    value.payload_bytes = 8u;
    value.bitrate_kbps = 500u;
    value.cycle_us = 0u;
    value.semantic_versioned = true;
    return value;
}

static void test_network_constraints(void)
{
    struct zarc_network_contract value;
    enum zarc_network_violation violation = ZARC_NETWORK_PERMITTED;

    value = contract(ZARC_NET_CAN_CLASSIC);
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_OK);

    value = contract(ZARC_NET_CAN_CLASSIC);
    value.payload_bytes = 64u;
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_INCOMPATIBLE);
    CHECK(violation == ZARC_NETWORK_PAYLOAD_EXCEEDED);

    value = contract(ZARC_NET_CAN_FD);
    value.payload_bytes = 64u;
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_OK);

    value = contract(ZARC_NET_CAN_XL);
    value.payload_bytes = 2048u;
    value.bitrate_kbps = 20000u;
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_OK);
    value.payload_bytes = 2049u;
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_INCOMPATIBLE);
    CHECK(violation == ZARC_NETWORK_PAYLOAD_EXCEEDED);

    value = contract(ZARC_NET_CAN_XL);
    value.bitrate_kbps = 20001u;
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_INCOMPATIBLE);
    CHECK(violation == ZARC_NETWORK_BITRATE_EXCEEDED);

    /* FlexRay is cyclic: an event-driven contract is not a FlexRay contract. */
    value = contract(ZARC_NET_FLEXRAY);
    value.payload_bytes = 32u;
    value.cycle_us = 0u;
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_INCOMPATIBLE);
    CHECK(violation == ZARC_NETWORK_CYCLE_INCOMPATIBLE);
    value.cycle_us = 5000u;
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_OK);

    value = contract(ZARC_NET_CAN_CLASSIC);
    value.cycle_us = 500u;
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_INCOMPATIBLE);
    CHECK(violation == ZARC_NETWORK_CYCLE_INCOMPATIBLE);

    value = contract(ZARC_NET_CAN_CLASSIC);
    value.semantic_versioned = false;
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_INCOMPATIBLE);
    CHECK(violation == ZARC_NETWORK_SEMANTIC_UNVERSIONED);

    value = contract((enum zarc_network_protocol)9);
    CHECK(zarc_network_contract_check(&value, &violation) == ZARC_INCOMPATIBLE);
    CHECK(violation == ZARC_NETWORK_UNSUPPORTED_PROTOCOL);
}

int main(void)
{
    test_publication();
    test_conformance();
    test_network_constraints();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-TRANSPORT-PROFILE PASS\n");
    return 0;
}
