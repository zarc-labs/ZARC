/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_DOIP_H
#define ZARC_DOIP_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate ISO 13400-2 diagnostic transport for the admitted DoIP profile
 * (ZARC-CON-020). Vehicle identification, routing activation, alive check and
 * diagnostic messages are handled with a fixed number of connections; the
 * caller owns the TCP/UDP driver and maps its connections onto handles
 * 1..max_connections. No heap, no blocking, no listener.
 *
 * Diagnostic authority is an external decision: a configuration without an
 * admit callback is refused. Routing activation is bounded by
 * activation_timeout_ms and an activated connection is closed after
 * inactivity_timeout_ms, so a peer cannot hold a slot indefinitely.
 *
 * Refusals may still write a response (for example a negative routing
 * activation response or a diagnostic acknowledgement); the caller must send
 * any non-zero response_length even when the result is not ZARC_OK. A
 * transport connection that cannot be mapped onto a handle in
 * 1..max_connections is refused before allocation, which is the hard
 * connection bound. */
#define ZARC_DOIP_CONNECTIONS 4u
#define ZARC_DOIP_HEADER 8u
#define ZARC_DOIP_VERSION 0x03u
#define ZARC_DOIP_PAYLOAD_MAX 4093u
#define ZARC_DOIP_VIN_LENGTH 17u

/* Payload types the candidate accepts on read; not the ISO 13400 table. Generic
 * header negative acknowledgement (0x0000) and diagnostic message NACK (0x8003)
 * are outside it, so a peer sending either is rejected as invalid framing. */
enum zarc_doip_type {
    ZARC_DOIP_VEHICLE_ID_REQUEST = 0x0001,
    ZARC_DOIP_VEHICLE_ID_RESPONSE = 0x0004,
    ZARC_DOIP_ROUTING_ACTIVATION_REQUEST = 0x0005,
    ZARC_DOIP_ROUTING_ACTIVATION_RESPONSE = 0x0006,
    ZARC_DOIP_ALIVE_CHECK_REQUEST = 0x0007,
    ZARC_DOIP_ALIVE_CHECK_RESPONSE = 0x0008,
    ZARC_DOIP_DIAGNOSTIC_MESSAGE = 0x8001,
    ZARC_DOIP_DIAGNOSTIC_ACK = 0x8002
};

enum zarc_doip_routing {
    ZARC_DOIP_ROUTING_FREE = 0,
    ZARC_DOIP_ROUTING_PENDING,
    ZARC_DOIP_ROUTING_ACTIVATED
};

/* Routing activation response codes (selected subset). */
#define ZARC_DOIP_ROUTING_SUCCESS 0x10u
#define ZARC_DOIP_ROUTING_UNKNOWN_SOURCE 0x00u
#define ZARC_DOIP_ROUTING_REJECTED 0x05u
#define ZARC_DOIP_ROUTING_UNSUPPORTED_TYPE 0x06u

/* Diagnostic acknowledgement codes (selected subset). TOO_LARGE is declared for the
 * ISO 13400 table and never emitted: an oversized frame returns ZARC_INVALID before
 * any negative acknowledgement is formed. */
#define ZARC_DOIP_ACK_OK 0x00u
#define ZARC_DOIP_ACK_INVALID_SOURCE 0x01u
#define ZARC_DOIP_ACK_UNREACHABLE 0x02u
#define ZARC_DOIP_ACK_TOO_LARGE 0x03u

typedef bool (*zarc_doip_admit)(void *context, uint16_t tester_address);

struct zarc_doip_config {
    uint16_t entity_address;
    uint16_t vehicle_address;
    uint8_t max_connections;
    bool require_activation;
    bool allow_default_activation;
    bool allow_central_activation;
    uint32_t activation_timeout_ms;
    uint32_t inactivity_timeout_ms;
    zarc_doip_admit admit;
    void *context;
    char vin[ZARC_DOIP_VIN_LENGTH];
};

struct zarc_doip_connection {
    uint16_t tester;
    uint32_t last_ms;
    uint32_t opened_ms;
    uint32_t rx_diagnostic;
    uint32_t tx_diagnostic;
    enum zarc_doip_routing routing;
    bool occupied;
};

struct zarc_doip {
    struct zarc_doip_config config;
    struct zarc_doip_connection connections[ZARC_DOIP_CONNECTIONS];
    uint32_t accepted, refused, closed, malformed, activations;
    bool configured;
};

enum zarc_result zarc_doip_init(struct zarc_doip *node,
    const struct zarc_doip_config *config);
/* Wire helpers: validate the protocol version, inverse version, the bounded
 * payload length and the declared payload-type set. A type value outside
 * enum zarc_doip_type is rejected as invalid; *type is written only on
 * success. The payload view points into the frame. */
enum zarc_result zarc_doip_frame_write(enum zarc_doip_type type,
    const uint8_t *payload, size_t length, uint8_t *frame, size_t capacity,
    size_t *frame_length);
enum zarc_result zarc_doip_frame_read(const uint8_t *frame, size_t length,
    enum zarc_doip_type *type, const uint8_t **payload, size_t *payload_length);
/* Consumes one received frame on a transport handle. */
enum zarc_result zarc_doip_receive(struct zarc_doip *node, uint32_t handle,
    const uint8_t *frame, size_t length, uint32_t now_ms, uint8_t *response,
    size_t capacity, size_t *response_length);
/* Emits one diagnostic message addressed to the connected tester. */
enum zarc_result zarc_doip_send_diagnostic(struct zarc_doip *node,
    uint32_t handle, const uint8_t *payload, size_t length, uint32_t now_ms,
    uint8_t *frame, size_t capacity, size_t *frame_length);
/* Closes pending or inactive connections; returns the number closed. */
uint32_t zarc_doip_poll(struct zarc_doip *node, uint32_t now_ms);
enum zarc_doip_routing zarc_doip_routing(const struct zarc_doip *node,
    uint32_t handle);
#ifdef __cplusplus
}
#endif
#endif
