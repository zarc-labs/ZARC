/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/doip.h"
#include <string.h>

#define ZARC_DOIP_TIME_MAX 0x7FFFFFFFu

static uint16_t be16(const uint8_t *data)
{
    return (uint16_t)(((uint16_t)data[0] << 8) | data[1]);
}

static uint32_t be32(const uint8_t *data)
{
    return ((uint32_t)data[0] << 24) | ((uint32_t)data[1] << 16) |
        ((uint32_t)data[2] << 8) | data[3];
}

static void put16(uint8_t *data, uint16_t value)
{
    data[0] = (uint8_t)(value >> 8);
    data[1] = (uint8_t)value;
}

static void put32(uint8_t *data, uint32_t value)
{
    data[0] = (uint8_t)(value >> 24);
    data[1] = (uint8_t)(value >> 16);
    data[2] = (uint8_t)(value >> 8);
    data[3] = (uint8_t)value;
}

static bool elapsed(uint32_t now_ms, uint32_t since_ms, uint32_t limit_ms)
{
    return (int32_t)(now_ms - since_ms) >= (int32_t)limit_ms;
}

/* The wire type field is caller-supplied bytes: only the declared
 * zarc_doip_type values are protocol payload here. Everything else is a
 * malformed frame, never an enum value produced by a cast (MD-D1-F1). */
static bool doip_type_declared(uint16_t value)
{
    switch (value) {
    case ZARC_DOIP_VEHICLE_ID_REQUEST:
    case ZARC_DOIP_VEHICLE_ID_RESPONSE:
    case ZARC_DOIP_ROUTING_ACTIVATION_REQUEST:
    case ZARC_DOIP_ROUTING_ACTIVATION_RESPONSE:
    case ZARC_DOIP_ALIVE_CHECK_REQUEST:
    case ZARC_DOIP_ALIVE_CHECK_RESPONSE:
    case ZARC_DOIP_DIAGNOSTIC_MESSAGE:
    case ZARC_DOIP_DIAGNOSTIC_ACK:
        return true;
    default:
        return false;
    }
}

enum zarc_result zarc_doip_frame_write(enum zarc_doip_type type,
    const uint8_t *payload, size_t length, uint8_t *frame, size_t capacity,
    size_t *frame_length)
{
    if (!frame || !frame_length) return ZARC_INVALID;
    *frame_length = 0;
    if (length > ZARC_DOIP_PAYLOAD_MAX || (!payload && length)) return ZARC_INVALID;
    if (capacity < ZARC_DOIP_HEADER + length) return ZARC_INVALID;
    frame[0] = ZARC_DOIP_VERSION;
    frame[1] = (uint8_t)~ZARC_DOIP_VERSION;
    put16(frame + 2, (uint16_t)type);
    put32(frame + 4, (uint32_t)length);
    if (length) memcpy(frame + ZARC_DOIP_HEADER, payload, length);
    *frame_length = ZARC_DOIP_HEADER + length;
    return ZARC_OK;
}

enum zarc_result zarc_doip_frame_read(const uint8_t *frame, size_t length,
    enum zarc_doip_type *type, const uint8_t **payload, size_t *payload_length)
{
    if (!frame || !type || !payload || !payload_length) return ZARC_INVALID;
    *payload = NULL;
    *payload_length = 0;
    if (length < ZARC_DOIP_HEADER) return ZARC_INVALID;
    if (frame[0] != ZARC_DOIP_VERSION ||
        frame[1] != (uint8_t)~ZARC_DOIP_VERSION)
        return ZARC_INVALID;
    const uint32_t declared = be32(frame + 4);
    if (declared > ZARC_DOIP_PAYLOAD_MAX ||
        (size_t)declared != length - ZARC_DOIP_HEADER)
        return ZARC_INVALID;
    const uint16_t wire_type = be16(frame + 2);
    if (!doip_type_declared(wire_type)) return ZARC_INVALID;
    *type = (enum zarc_doip_type)wire_type;
    *payload = frame + ZARC_DOIP_HEADER;
    *payload_length = declared;
    return ZARC_OK;
}

enum zarc_result zarc_doip_init(struct zarc_doip *node,
    const struct zarc_doip_config *config)
{
    if (!node || !config) return ZARC_INVALID;
    if (!config->entity_address || !config->vehicle_address) return ZARC_INVALID;
    if (!config->max_connections ||
        config->max_connections > ZARC_DOIP_CONNECTIONS)
        return ZARC_INVALID;
    if (!config->activation_timeout_ms || !config->inactivity_timeout_ms ||
        config->activation_timeout_ms > ZARC_DOIP_TIME_MAX ||
        config->inactivity_timeout_ms > ZARC_DOIP_TIME_MAX)
        return ZARC_INVALID;
    /* Approved diagnostic authority must be an explicit external decision. */
    if (!config->admit) return ZARC_INVALID;
    for (size_t index = 0; index < ZARC_DOIP_VIN_LENGTH; ++index)
        if (!config->vin[index]) return ZARC_INVALID;
    if (node->configured) return ZARC_CONFLICT;
    struct zarc_doip next = {0};
    next.config = *config;
    next.configured = true;
    *node = next;
    return ZARC_OK;
}

static struct zarc_doip_connection *connection_at(struct zarc_doip *node,
    uint32_t handle)
{
    if (!handle || handle > (uint32_t)node->config.max_connections) return NULL;
    return &node->connections[handle - 1u];
}

static void release(struct zarc_doip *node, struct zarc_doip_connection *entry)
{
    memset(entry, 0, sizeof *entry);
    ++node->closed;
}

static enum zarc_result activation_response(const struct zarc_doip *node,
    uint16_t tester, uint8_t code, uint8_t *out, size_t capacity, size_t *length)
{
    uint8_t body[13] = {0};
    put16(body, tester);
    put16(body + 2, node->config.entity_address);
    body[4] = code;
    return zarc_doip_frame_write(ZARC_DOIP_ROUTING_ACTIVATION_RESPONSE, body,
        sizeof body, out, capacity, length);
}

static enum zarc_result diagnostic_ack(const struct zarc_doip *node,
    uint16_t tester, uint8_t code, const uint8_t *original,
    size_t original_length, uint8_t *out, size_t capacity, size_t *length)
{
    uint8_t body[8] = {0};
    put16(body, node->config.entity_address);
    put16(body + 2, tester);
    body[4] = code;
    if (original && original_length >= 2) {
        body[5] = original[0];
        body[6] = original[1];
    }
    if (original && original_length > 4) body[7] = original[4];
    return zarc_doip_frame_write(ZARC_DOIP_DIAGNOSTIC_ACK, body, sizeof body,
        out, capacity, length);
}

static enum zarc_result receive_activation(struct zarc_doip *node,
    struct zarc_doip_connection *connection, const uint8_t *payload,
    size_t length, uint32_t now_ms, uint8_t *response, size_t capacity,
    size_t *response_length)
{
    if (length < 7u) {
        ++node->malformed;
        return ZARC_INVALID;
    }
    const uint16_t tester = be16(payload);
    const uint8_t kind = payload[2];
    if (!tester) {
        ++node->malformed;
        return ZARC_INVALID;
    }
    if (connection->occupied && connection->tester != tester) {
        ++node->refused;
        (void)activation_response(node, tester, ZARC_DOIP_ROUTING_REJECTED,
            response, capacity, response_length);
        return ZARC_DENIED;
    }
    if (!connection->occupied) {
        connection->occupied = true;
        connection->tester = tester;
        connection->opened_ms = now_ms;
        connection->last_ms = now_ms;
        connection->routing = ZARC_DOIP_ROUTING_PENDING;
    }
    uint8_t code = ZARC_DOIP_ROUTING_REJECTED;
    if (kind == 0x00u) {
        if (!node->config.allow_default_activation)
            code = ZARC_DOIP_ROUTING_REJECTED;
        else if (!node->config.admit(node->config.context, tester))
            code = ZARC_DOIP_ROUTING_REJECTED;
        else
            code = ZARC_DOIP_ROUTING_SUCCESS;
    } else if (kind == 0xE0u) {
        if (!node->config.allow_central_activation)
            code = ZARC_DOIP_ROUTING_REJECTED;
        else if (!node->config.admit(node->config.context, tester))
            code = ZARC_DOIP_ROUTING_REJECTED;
        else
            code = ZARC_DOIP_ROUTING_SUCCESS;
    } else {
        code = ZARC_DOIP_ROUTING_UNSUPPORTED_TYPE;
    }
    connection->last_ms = now_ms;
    if (code != ZARC_DOIP_ROUTING_SUCCESS) {
        ++node->refused;
        (void)activation_response(node, tester, code, response, capacity,
            response_length);
        return ZARC_DENIED;
    }
    connection->routing = ZARC_DOIP_ROUTING_ACTIVATED;
    ++node->activations;
    (void)activation_response(node, tester, code, response, capacity,
        response_length);
    return ZARC_OK;
}

static enum zarc_result receive_diagnostic(struct zarc_doip *node,
    struct zarc_doip_connection *connection, const uint8_t *payload,
    size_t length, uint32_t now_ms, uint8_t *response, size_t capacity,
    size_t *response_length)
{
    if (length < 4u) {
        ++node->malformed;
        return ZARC_INVALID;
    }
    const uint16_t source = be16(payload);
    const uint16_t target = be16(payload + 2);
    if (!source) {
        ++node->malformed;
        return ZARC_INVALID;
    }
    /* Gate for creating a connection when routing activation is optional: a
     * tester the policy refuses must not occupy a connection slot. With
     * activation required this gate is skipped, because the routing activation
     * request already evaluated the policy for this tester.
     *
     * Note the deliberate duplication: when this branch runs, the same frame is
     * authorized a second time below, at the per-frame ownership check. The
     * per-message authorization decision of ISO 13400-2 is
     * mandatory, so the later evaluation cannot be dropped; the pre-gate exists
     * only to keep an unauthorized tester from allocating state. A stateful
     * policy is therefore charged twice per accepted frame and once per
     * pre-refused frame - see test_admit_reevaluation, which pins the counts
     * (MD-D1-09). */
    if (!node->config.require_activation && !node->config.admit(node->config.context, source)) {
        ++node->refused;
        return ZARC_DENIED;
    }
    if (!connection->occupied) {
        connection->occupied = true;
        connection->tester = source;
        connection->opened_ms = now_ms;
        connection->last_ms = now_ms;
        connection->routing = node->config.require_activation
            ? ZARC_DOIP_ROUTING_PENDING : ZARC_DOIP_ROUTING_ACTIVATED;
    }
    if (node->config.require_activation &&
        connection->routing != ZARC_DOIP_ROUTING_ACTIVATED) {
        ++node->refused;
        return ZARC_DENIED;
    }
    /* The mandatory per-message authorization re-check (see the pre-gate above):
     * it also binds the frame to the tester that owns the connection, so a second
     * tester cannot inject into an occupied one, and a policy that revoked the
     * tester between frames is honoured on the next frame. */
    if (source != connection->tester || !node->config.admit(node->config.context, source)) {
        ++node->refused;
        (void)diagnostic_ack(node, source, ZARC_DOIP_ACK_INVALID_SOURCE, payload,
            length, response, capacity, response_length);
        return ZARC_DENIED;
    }
    if (target != node->config.entity_address &&
        target != node->config.vehicle_address) {
        ++node->refused;
        (void)diagnostic_ack(node, source, ZARC_DOIP_ACK_UNREACHABLE, payload,
            length, response, capacity, response_length);
        return ZARC_DENIED;
    }
    connection->last_ms = now_ms;
    ++connection->rx_diagnostic;
    ++node->accepted;
    (void)diagnostic_ack(node, source, ZARC_DOIP_ACK_OK, payload, length,
        response, capacity, response_length);
    return ZARC_OK;
}

enum zarc_result zarc_doip_receive(struct zarc_doip *node, uint32_t handle,
    const uint8_t *frame, size_t length, uint32_t now_ms, uint8_t *response,
    size_t capacity, size_t *response_length)
{
    if (!node || !node->configured || !frame || !response || !response_length)
        return ZARC_INVALID;
    *response_length = 0;
    enum zarc_doip_type type = ZARC_DOIP_DIAGNOSTIC_MESSAGE;
    const uint8_t *payload = NULL;
    size_t payload_length = 0;
    if (zarc_doip_frame_read(frame, length, &type, &payload, &payload_length) !=
        ZARC_OK) {
        ++node->malformed;
        return ZARC_INVALID;
    }
    struct zarc_doip_connection *connection = connection_at(node, handle);
    if (!connection) return ZARC_DENIED;
    switch (type) {
    case ZARC_DOIP_VEHICLE_ID_REQUEST: {
        if (payload_length) {
            ++node->malformed;
            return ZARC_INVALID;
        }
        uint8_t body[23] = {0};
        memcpy(body, node->config.vin, ZARC_DOIP_VIN_LENGTH);
        put16(body + 17, node->config.entity_address);
        put16(body + 19, node->config.vehicle_address);
        return zarc_doip_frame_write(ZARC_DOIP_VEHICLE_ID_RESPONSE, body,
            sizeof body, response, capacity, response_length);
    }
    case ZARC_DOIP_ALIVE_CHECK_REQUEST: {
        if (payload_length != 2u) {
            ++node->malformed;
            return ZARC_INVALID;
        }
        uint8_t body[2];
        put16(body, node->config.entity_address);
        connection->last_ms = now_ms;
        return zarc_doip_frame_write(ZARC_DOIP_ALIVE_CHECK_RESPONSE, body,
            sizeof body, response, capacity, response_length);
    }
    case ZARC_DOIP_ALIVE_CHECK_RESPONSE:
        connection->last_ms = now_ms;
        return ZARC_OK;
    case ZARC_DOIP_ROUTING_ACTIVATION_REQUEST:
        return receive_activation(node, connection, payload, payload_length,
            now_ms, response, capacity, response_length);
    case ZARC_DOIP_DIAGNOSTIC_MESSAGE:
        return receive_diagnostic(node, connection, payload, payload_length,
            now_ms, response, capacity, response_length);
    default:
        ++node->refused;
        return ZARC_DENIED;
    }
}

enum zarc_result zarc_doip_send_diagnostic(struct zarc_doip *node,
    uint32_t handle, const uint8_t *payload, size_t length, uint32_t now_ms,
    uint8_t *frame, size_t capacity, size_t *frame_length)
{
    if (!node || !node->configured || !payload || !frame || !frame_length)
        return ZARC_INVALID;
    *frame_length = 0;
    if (!length || length > ZARC_DOIP_PAYLOAD_MAX - 4u) return ZARC_INVALID;
    struct zarc_doip_connection *connection = connection_at(node, handle);
    if (!connection || !connection->occupied ||
        !node->config.admit(node->config.context, connection->tester)) return ZARC_DENIED;
    if (node->config.require_activation &&
        connection->routing != ZARC_DOIP_ROUTING_ACTIVATED)
        return ZARC_DENIED;
    if (capacity < ZARC_DOIP_HEADER + 4u + length) return ZARC_INVALID;
    frame[0] = ZARC_DOIP_VERSION;
    frame[1] = (uint8_t)~ZARC_DOIP_VERSION;
    put16(frame + 2, (uint16_t)ZARC_DOIP_DIAGNOSTIC_MESSAGE);
    put32(frame + 4, (uint32_t)(4u + length));
    put16(frame + ZARC_DOIP_HEADER, node->config.entity_address);
    put16(frame + ZARC_DOIP_HEADER + 2, connection->tester);
    memcpy(frame + ZARC_DOIP_HEADER + 4, payload, length);
    *frame_length = ZARC_DOIP_HEADER + 4u + length;
    connection->last_ms = now_ms;
    ++connection->tx_diagnostic;
    return ZARC_OK;
}

uint32_t zarc_doip_poll(struct zarc_doip *node, uint32_t now_ms)
{
    if (!node || !node->configured) return 0;
    uint32_t closed = 0;
    for (uint32_t index = 0; index < (uint32_t)node->config.max_connections;
         ++index) {
        struct zarc_doip_connection *connection = &node->connections[index];
        if (!connection->occupied) continue;
        const uint32_t limit =
            connection->routing == ZARC_DOIP_ROUTING_ACTIVATED
            ? node->config.inactivity_timeout_ms
            : node->config.activation_timeout_ms;
        const uint32_t since = connection->routing == ZARC_DOIP_ROUTING_ACTIVATED
            ? connection->last_ms : connection->opened_ms;
        if (elapsed(now_ms, since, limit)) {
            release(node, connection);
            ++closed;
        }
    }
    return closed;
}

enum zarc_doip_routing zarc_doip_routing(const struct zarc_doip *node,
    uint32_t handle)
{
    if (!node || !node->configured) return ZARC_DOIP_ROUTING_FREE;
    if (!handle || handle > (uint32_t)node->config.max_connections)
        return ZARC_DOIP_ROUTING_FREE;
    const struct zarc_doip_connection *connection =
        &node->connections[handle - 1u];
    if (!connection->occupied) return ZARC_DOIP_ROUTING_FREE;
    return connection->routing;
}
