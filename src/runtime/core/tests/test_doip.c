/* SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <string.h>
#include "zarc/doip.h"

#define CHECK(x) do { if (!(x)) { printf("ZARC-DOIP FAIL line %d\n",__LINE__); return 1; } } while (0)

static bool admit_tester(void *context, uint16_t tester)
{
    (void)context;
    return tester != 0x0F01u;
}

static void activation_payload(uint8_t *payload, uint16_t tester, uint8_t kind)
{
    payload[0] = (uint8_t)(tester >> 8);
    payload[1] = (uint8_t)tester;
    payload[2] = kind;
    payload[3] = 0;
    payload[4] = 0;
    payload[5] = 0;
    payload[6] = 0;
}

/* MD-D1-09 review note, pinned rather than changed. With routing activation
 * optional (config.require_activation == false) a single inbound diagnostic
 * message evaluates the policy admit callback twice: once as the gate that
 * decides whether an unoccupied connection may be created at all, and once again
 * as the per-frame ownership/authority re-check. ISO 13400-2 requires the
 * per-frame authorization decision, so the second evaluation is the one that must
 * stay; the first is what keeps a refused tester from occupying a connection slot.
 * The consequence an integrator must know about is that a stateful policy -- a
 * token bucket, a per-tester rate counter, an audit log -- is charged twice per
 * accepted frame, while a frame refused by the pre-gate is charged once.
 * With activation required, the pre-gate is skipped and an activated connection
 * is charged exactly one evaluation per frame.
 * All four counts below are assertions about the current design. */
static unsigned admit_calls;
static uint16_t admit_last;

static bool counting_admit(void *context, uint16_t tester_address)
{
    (void)context;
    ++admit_calls;
    admit_last = tester_address;
    return tester_address != 0x0F01u;
}

static struct zarc_doip_config counting_config(bool require_activation)
{
    struct zarc_doip_config config = {0};
    config.entity_address = 0x0E00u;
    config.vehicle_address = 0x0E80u;
    config.max_connections = 2;
    config.require_activation = require_activation;
    config.allow_default_activation = true;
    config.allow_central_activation = false;
    config.activation_timeout_ms = 1000;
    config.inactivity_timeout_ms = 5000;
    config.admit = counting_admit;
    config.context = NULL;
    memcpy(config.vin, "ZARC0000000000001", ZARC_DOIP_VIN_LENGTH);
    return config;
}

static int test_admit_reevaluation(void)
{
    uint8_t request[64];
    uint8_t response[64];
    uint8_t activation[7];
    size_t length = 0;
    size_t response_length = 0;
    /* source 0x0E80, target 0x0E00, TesterPresent. */
    const uint8_t diagnostic[6] = {0x0E, 0x80, 0x0E, 0x00, 0x3E, 0x00};
    const uint8_t refused_source[6] = {0x0F, 0x01, 0x0E, 0x00, 0x3E, 0x00};

    /* Activation optional: two evaluations per accepted frame, one per refused. */
    struct zarc_doip optional = {0};
    struct zarc_doip_config config = counting_config(false);
    CHECK(zarc_doip_init(&optional, &config) == ZARC_OK);
    admit_calls = 0;
    CHECK(zarc_doip_frame_write(ZARC_DOIP_DIAGNOSTIC_MESSAGE, diagnostic,
        sizeof diagnostic, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&optional, 1, request, length, 100, response,
        sizeof response, &response_length) == ZARC_OK);
    CHECK(admit_calls == 2u);
    CHECK(admit_last == 0x0E80u);
    /* The count is per frame, not per connection: a second frame is charged the
     * same two evaluations. */
    CHECK(zarc_doip_receive(&optional, 1, request, length, 110, response,
        sizeof response, &response_length) == ZARC_OK);
    CHECK(admit_calls == 4u);
    /* A tester refused by the pre-gate is charged once, occupies no connection and
     * is not counted as accepted. */
    CHECK(zarc_doip_frame_write(ZARC_DOIP_DIAGNOSTIC_MESSAGE, refused_source,
        sizeof refused_source, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&optional, 2, request, length, 120, response,
        sizeof response, &response_length) == ZARC_DENIED);
    CHECK(admit_calls == 5u);
    CHECK(optional.accepted == 2u);
    CHECK(optional.refused == 1u);
    CHECK(zarc_doip_routing(&optional, 2) == ZARC_DOIP_ROUTING_FREE);

    /* Activation required: the pre-gate is skipped, so the routing request is one
     * evaluation and every frame on the activated connection is exactly one. */
    struct zarc_doip gated = {0};
    config = counting_config(true);
    CHECK(zarc_doip_init(&gated, &config) == ZARC_OK);
    admit_calls = 0;
    activation_payload(activation, 0x0E80u, 0x00u);
    CHECK(zarc_doip_frame_write(ZARC_DOIP_ROUTING_ACTIVATION_REQUEST, activation,
        sizeof activation, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&gated, 1, request, length, 100, response,
        sizeof response, &response_length) == ZARC_OK);
    CHECK(admit_calls == 1u);
    CHECK(gated.activations == 1u);
    CHECK(zarc_doip_frame_write(ZARC_DOIP_DIAGNOSTIC_MESSAGE, diagnostic,
        sizeof diagnostic, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&gated, 1, request, length, 110, response,
        sizeof response, &response_length) == ZARC_OK);
    CHECK(admit_calls == 2u);
    CHECK(zarc_doip_receive(&gated, 1, request, length, 120, response,
        sizeof response, &response_length) == ZARC_OK);
    CHECK(admit_calls == 3u);
    return 0;
}

/* MD-D1-F1: the payload type field arrives from the wire. frame_read must
 * reject every value that is not a declared zarc_doip_type instead of casting
 * it into the enum, and zarc_doip_receive must count such a frame as
 * malformed, not as a refused but well-formed message. */
static int test_declared_type_bounds(void)
{
    static const uint16_t undeclared[] = {0x0000u, 0x0003u, 0x0009u, 0x7FFFu,
        0x8000u, 0x8003u, 0xFFFEu, 0xFFFFu};
    uint8_t frame[ZARC_DOIP_HEADER];
    uint8_t response[ZARC_DOIP_HEADER + 8];
    enum zarc_doip_type sentinel = ZARC_DOIP_VEHICLE_ID_REQUEST;
    const uint8_t *payload = NULL;
    size_t payload_length = 0;
    size_t response_length = 0;
    struct zarc_doip node = {0};
    struct zarc_doip_config config = {0};
    config.entity_address = 0x0E00u;
    config.vehicle_address = 0x0E80u;
    config.max_connections = 2;
    config.require_activation = true;
    config.allow_default_activation = true;
    config.activation_timeout_ms = 1000;
    config.inactivity_timeout_ms = 5000;
    config.admit = admit_tester;
    memcpy(config.vin, "ZARC0000000000001", ZARC_DOIP_VIN_LENGTH);
    CHECK(zarc_doip_init(&node, &config) == ZARC_OK);
    for (size_t index = 0; index < sizeof undeclared / sizeof undeclared[0];
         ++index) {
        frame[0] = ZARC_DOIP_VERSION;
        frame[1] = (uint8_t)~ZARC_DOIP_VERSION;
        frame[2] = (uint8_t)(undeclared[index] >> 8);
        frame[3] = (uint8_t)undeclared[index];
        frame[4] = 0;
        frame[5] = 0;
        frame[6] = 0;
        frame[7] = 0;
        sentinel = ZARC_DOIP_VEHICLE_ID_REQUEST;
        payload = NULL;
        payload_length = 0;
        CHECK(zarc_doip_frame_read(frame, sizeof frame, &sentinel, &payload,
            &payload_length) == ZARC_INVALID);
        /* Outputs stay untouched on refusal. */
        CHECK(sentinel == ZARC_DOIP_VEHICLE_ID_REQUEST);
        CHECK(payload == NULL);
        CHECK(payload_length == 0);
        /* The node sees the same frame as malformed, never as accepted. */
        response_length = 0;
        CHECK(zarc_doip_receive(&node, 1, frame, sizeof frame, 100, response,
            sizeof response, &response_length) == ZARC_INVALID);
        CHECK(response_length == 0);
    }
    CHECK(node.malformed == (uint32_t)(sizeof undeclared / sizeof undeclared[0]));
    CHECK(node.accepted == 0);
    CHECK(node.refused == 0);
    /* Every declared value still reads back successfully. */
    static const enum zarc_doip_type declared[] = {
        ZARC_DOIP_VEHICLE_ID_REQUEST, ZARC_DOIP_VEHICLE_ID_RESPONSE,
        ZARC_DOIP_ROUTING_ACTIVATION_REQUEST, ZARC_DOIP_ROUTING_ACTIVATION_RESPONSE,
        ZARC_DOIP_ALIVE_CHECK_REQUEST, ZARC_DOIP_ALIVE_CHECK_RESPONSE,
        ZARC_DOIP_DIAGNOSTIC_MESSAGE, ZARC_DOIP_DIAGNOSTIC_ACK};
    for (size_t index = 0; index < sizeof declared / sizeof declared[0];
         ++index) {
        uint8_t roundtrip[16];
        size_t length = 0;
        sentinel = ZARC_DOIP_VEHICLE_ID_REQUEST;
        CHECK(zarc_doip_frame_write(declared[index], NULL, 0, roundtrip,
            sizeof roundtrip, &length) == ZARC_OK);
        CHECK(zarc_doip_frame_read(roundtrip, length, &sentinel, &payload,
            &payload_length) == ZARC_OK);
        CHECK(sentinel == declared[index]);
    }
    return 0;
}

int main(void)
{
    struct zarc_doip_config config = {0};
    config.entity_address = 0x0E00u;
    config.vehicle_address = 0x0E80u;
    config.max_connections = 2;
    config.require_activation = true;
    config.allow_default_activation = true;
    config.allow_central_activation = false;
    config.activation_timeout_ms = 1000;
    config.inactivity_timeout_ms = 5000;
    config.admit = admit_tester;
    memcpy(config.vin, "ZARC0000000000001", ZARC_DOIP_VIN_LENGTH);

    struct zarc_doip node = {0};
    CHECK(zarc_doip_init(&node, &config) == ZARC_OK);
    CHECK(zarc_doip_init(&node, &config) == ZARC_CONFLICT);

    struct zarc_doip spare = {0};
    struct zarc_doip_config bad = config;
    bad.entity_address = 0;
    CHECK(zarc_doip_init(&spare, &bad) == ZARC_INVALID);
    bad = config;
    bad.admit = NULL;
    CHECK(zarc_doip_init(&spare, &bad) == ZARC_INVALID);
    bad = config;
    bad.max_connections = 0;
    CHECK(zarc_doip_init(&spare, &bad) == ZARC_INVALID);
    bad = config;
    bad.activation_timeout_ms = 0;
    CHECK(zarc_doip_init(&spare, &bad) == ZARC_INVALID);

    uint8_t request[64];
    uint8_t response[64];
    uint8_t out[64];
    uint8_t activation[7];
    size_t length = 0;
    size_t response_length = 0;
    enum zarc_doip_type type = ZARC_DOIP_VEHICLE_ID_REQUEST;
    const uint8_t *payload = NULL;
    size_t payload_length = 0;

    CHECK(zarc_doip_frame_write(ZARC_DOIP_VEHICLE_ID_REQUEST, NULL, 0, request,
        sizeof request, &length) == ZARC_OK);
    CHECK(length == ZARC_DOIP_HEADER);
    CHECK(zarc_doip_receive(&node, 1, request, length, 100, response,
        sizeof response, &response_length) == ZARC_OK);
    CHECK(zarc_doip_frame_read(response, response_length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(type == ZARC_DOIP_VEHICLE_ID_RESPONSE);
    CHECK(payload_length == 23);
    CHECK(memcmp(payload, config.vin, ZARC_DOIP_VIN_LENGTH) == 0);
    CHECK(payload[17] == 0x0E && payload[18] == 0x00);
    CHECK(payload[19] == 0x0E && payload[20] == 0x80);
    CHECK(zarc_doip_routing(&node, 1) == ZARC_DOIP_ROUTING_FREE);

    uint8_t broken[ZARC_DOIP_HEADER];
    memcpy(broken, request, sizeof broken);
    broken[1] = 0x00;
    response_length = 0;
    CHECK(zarc_doip_receive(&node, 1, broken, sizeof broken, 110, response,
        sizeof response, &response_length) == ZARC_INVALID);
    CHECK(response_length == 0);
    CHECK(node.malformed == 1);

    activation_payload(activation, 0x0F02u, 0x11u);
    CHECK(zarc_doip_frame_write(ZARC_DOIP_ROUTING_ACTIVATION_REQUEST, activation,
        sizeof activation, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&node, 1, request, length, 1000, response,
        sizeof response, &response_length) == ZARC_DENIED);
    CHECK(zarc_doip_frame_read(response, response_length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(type == ZARC_DOIP_ROUTING_ACTIVATION_RESPONSE);
    CHECK(payload_length == 13);
    CHECK(payload[4] == ZARC_DOIP_ROUTING_UNSUPPORTED_TYPE);
    CHECK(zarc_doip_routing(&node, 1) == ZARC_DOIP_ROUTING_PENDING);
    CHECK(node.refused == 1);

    CHECK(zarc_doip_poll(&node, 1999) == 0);
    CHECK(zarc_doip_poll(&node, 2000) == 1);
    CHECK(zarc_doip_routing(&node, 1) == ZARC_DOIP_ROUTING_FREE);

    activation_payload(activation, 0x0F01u, 0x00u);
    CHECK(zarc_doip_frame_write(ZARC_DOIP_ROUTING_ACTIVATION_REQUEST, activation,
        sizeof activation, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&node, 1, request, length, 2100, response,
        sizeof response, &response_length) == ZARC_DENIED);
    CHECK(zarc_doip_frame_read(response, response_length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(payload[4] == ZARC_DOIP_ROUTING_REJECTED);
    CHECK(zarc_doip_routing(&node, 1) == ZARC_DOIP_ROUTING_PENDING);
    CHECK(node.refused == 2);

    CHECK(zarc_doip_poll(&node, 3100) == 1);
    CHECK(zarc_doip_routing(&node, 1) == ZARC_DOIP_ROUTING_FREE);

    activation_payload(activation, 0x0F02u, 0x00u);
    CHECK(zarc_doip_frame_write(ZARC_DOIP_ROUTING_ACTIVATION_REQUEST, activation,
        sizeof activation, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&node, 1, request, length, 3200, response,
        sizeof response, &response_length) == ZARC_OK);
    CHECK(zarc_doip_frame_read(response, response_length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(payload[4] == ZARC_DOIP_ROUTING_SUCCESS);
    CHECK(zarc_doip_routing(&node, 1) == ZARC_DOIP_ROUTING_ACTIVATED);
    CHECK(node.activations == 1);

    uint8_t diagnostic[7] = {0x0F, 0x02, 0x0E, 0x00, 0x22, 0xF1, 0x90};
    CHECK(zarc_doip_frame_write(ZARC_DOIP_DIAGNOSTIC_MESSAGE, diagnostic,
        sizeof diagnostic, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&node, 2, request, length, 3300, response,
        sizeof response, &response_length) == ZARC_DENIED);
    CHECK(response_length == 0);
    CHECK(zarc_doip_routing(&node, 2) == ZARC_DOIP_ROUTING_PENDING);
    CHECK(node.refused == 3);

    activation_payload(activation, 0x0F02u, 0xE0u);
    CHECK(zarc_doip_frame_write(ZARC_DOIP_ROUTING_ACTIVATION_REQUEST, activation,
        sizeof activation, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&node, 2, request, length, 3350, response,
        sizeof response, &response_length) == ZARC_DENIED);
    CHECK(zarc_doip_frame_read(response, response_length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(payload[4] == ZARC_DOIP_ROUTING_REJECTED);
    CHECK(node.refused == 4);

    activation_payload(activation, 0x0F02u, 0x00u);
    CHECK(zarc_doip_frame_write(ZARC_DOIP_ROUTING_ACTIVATION_REQUEST, activation,
        sizeof activation, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&node, 2, request, length, 3400, response,
        sizeof response, &response_length) == ZARC_OK);
    CHECK(zarc_doip_frame_read(response, response_length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(payload[4] == ZARC_DOIP_ROUTING_SUCCESS);
    CHECK(zarc_doip_routing(&node, 2) == ZARC_DOIP_ROUTING_ACTIVATED);
    CHECK(node.activations == 2);

    CHECK(zarc_doip_frame_write(ZARC_DOIP_DIAGNOSTIC_MESSAGE, diagnostic,
        sizeof diagnostic, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&node, 2, request, length, 3500, response,
        sizeof response, &response_length) == ZARC_OK);
    CHECK(zarc_doip_frame_read(response, response_length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(type == ZARC_DOIP_DIAGNOSTIC_ACK);
    CHECK(payload_length == 8);
    CHECK(payload[4] == ZARC_DOIP_ACK_OK);
    CHECK(payload[5] == 0x0F && payload[6] == 0x02 && payload[7] == 0x22);
    CHECK(node.accepted == 1);
    CHECK(node.connections[1].rx_diagnostic == 1);

    uint8_t wrong_target[7] = {0x0F, 0x02, 0x0E, 0x01, 0x22, 0x00, 0x00};
    CHECK(zarc_doip_frame_write(ZARC_DOIP_DIAGNOSTIC_MESSAGE, wrong_target,
        sizeof wrong_target, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&node, 2, request, length, 3600, response,
        sizeof response, &response_length) == ZARC_DENIED);
    CHECK(zarc_doip_frame_read(response, response_length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(payload[4] == ZARC_DOIP_ACK_UNREACHABLE);
    CHECK(node.refused == 5);

    uint8_t foreign[7] = {0x0F, 0x04, 0x0E, 0x00, 0x22, 0x00, 0x00};
    CHECK(zarc_doip_frame_write(ZARC_DOIP_DIAGNOSTIC_MESSAGE, foreign,
        sizeof foreign, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&node, 2, request, length, 3700, response,
        sizeof response, &response_length) == ZARC_DENIED);
    CHECK(zarc_doip_frame_read(response, response_length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(payload[4] == ZARC_DOIP_ACK_INVALID_SOURCE);
    CHECK(node.refused == 6);

    response_length = 0;
    CHECK(zarc_doip_receive(&node, 3, request, length, 3710, response,
        sizeof response, &response_length) == ZARC_DENIED);
    CHECK(response_length == 0);

    uint8_t body[2] = {0x62, 0xF1};
    CHECK(zarc_doip_send_diagnostic(&node, 1, body, sizeof body, 3800, out,
        sizeof out, &length) == ZARC_OK);
    CHECK(zarc_doip_frame_read(out, length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(type == ZARC_DOIP_DIAGNOSTIC_MESSAGE);
    CHECK(payload_length == 6);
    CHECK(payload[0] == 0x0E && payload[1] == 0x00);
    CHECK(payload[2] == 0x0F && payload[3] == 0x02);
    CHECK(payload[4] == 0x62 && payload[5] == 0xF1);
    CHECK(zarc_doip_send_diagnostic(&node, 1, body, 0, 3810, out, sizeof out,
        &length) == ZARC_INVALID);
    CHECK(zarc_doip_send_diagnostic(&node, 1, body, sizeof body, 3810, out, 10,
        &length) == ZARC_INVALID);

    uint8_t alive[2] = {0x0F, 0x02};
    CHECK(zarc_doip_frame_write(ZARC_DOIP_ALIVE_CHECK_REQUEST, alive,
        sizeof alive, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&node, 1, request, length, 3900, response,
        sizeof response, &response_length) == ZARC_OK);
    CHECK(zarc_doip_frame_read(response, response_length, &type, &payload,
        &payload_length) == ZARC_OK);
    CHECK(type == ZARC_DOIP_ALIVE_CHECK_RESPONSE);
    CHECK(payload_length == 2 && payload[0] == 0x0E && payload[1] == 0x00);

    CHECK(zarc_doip_poll(&node, 8900) == 2);
    CHECK(zarc_doip_routing(&node, 1) == ZARC_DOIP_ROUTING_FREE);
    CHECK(zarc_doip_routing(&node, 2) == ZARC_DOIP_ROUTING_FREE);
    /* A rejected admission remains rejected when routing activation is optional. */
    struct zarc_doip optional = {0};
    config.require_activation = false;
    CHECK(zarc_doip_init(&optional, &config) == ZARC_OK);
    uint8_t denied_sample[5] = {0x0F, 0x01, 0x0E, 0x00, 0};
    CHECK(zarc_doip_frame_write(ZARC_DOIP_DIAGNOSTIC_MESSAGE, denied_sample,
        sizeof denied_sample, request, sizeof request, &length) == ZARC_OK);
    CHECK(zarc_doip_receive(&optional, 1, request, length, 9000, response,
        sizeof response, &response_length) == ZARC_DENIED);
    CHECK(optional.accepted == 0);
    CHECK(zarc_doip_routing(&optional, 1) == ZARC_DOIP_ROUTING_FREE);
    CHECK(zarc_doip_send_diagnostic(&node, 1, body, ZARC_DOIP_PAYLOAD_MAX - 3u,
        9000, out, sizeof out, &length) == ZARC_INVALID);
    if (test_declared_type_bounds()) return 1;
    if (test_admit_reevaluation()) return 1;
    printf("ZARC-DOIP PASS\n");
    return 0;
}
